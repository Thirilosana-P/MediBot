"""Medical report parsing and patient-friendly explanation module."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from ai.gemini import generate_response

MEDICAL_DISCLAIMER = (
    "Note: This explanation is for educational purposes only and is not a medical diagnosis. "
    "Please review your full lab report with your physician."
)


@dataclass(frozen=True)
class LabRule:
    """Reference range definition for a common laboratory test."""

    name: str
    patterns: tuple[str, ...]
    low: float | None
    high: float | None
    unit: str
    plain_note: str


LAB_RULES: tuple[LabRule, ...] = (
    LabRule(
        name="Hemoglobin (Hb)",
        patterns=(r"hemoglobin", r"\bhgb\b", r"\bhb\b"),
        low=12.0,
        high=17.5,
        unit="g/dL",
        plain_note="Protein in red blood cells that carries oxygen throughout your body.",
    ),
    LabRule(
        name="White Blood Cells (WBC)",
        patterns=(r"white\s*blood\s*cell[s]?", r"\bwbc\b", r"leukocyte[s]?"),
        low=4.0,
        high=11.0,
        unit="K/uL",
        plain_note="Immune cells that help fight infections and inflammation.",
    ),
    LabRule(
        name="Platelets",
        patterns=(r"platelet[s]?", r"\bplt\b"),
        low=150.0,
        high=450.0,
        unit="K/uL",
        plain_note="Cell fragments that help your blood clot properly.",
    ),
    LabRule(
        name="Fasting Blood Glucose",
        patterns=(r"fasting\s*(?:blood\s*)?glucose", r"\bfbs\b", r"glucose(?:\s*fasting)?"),
        low=70.0,
        high=99.0,
        unit="mg/dL",
        plain_note="Amount of sugar in your blood after fasting; used to screen for prediabetes/diabetes.",
    ),
    LabRule(
        name="HbA1c",
        patterns=(r"hba1c", r"\ba1c\b", r"glycated\s*hemoglobin"),
        low=4.0,
        high=5.6,
        unit="%",
        plain_note="Reflects your average blood sugar level over the past 2-3 months.",
    ),
    LabRule(
        name="Total Cholesterol",
        patterns=(r"total\s*cholesterol", r"\bcholesterol\b"),
        low=None,
        high=200.0,
        unit="mg/dL",
        plain_note="Overall level of cholesterol in your blood.",
    ),
    LabRule(
        name="LDL Cholesterol",
        patterns=(r"\bldl\b(?:\s*cholesterol)?",),
        low=None,
        high=100.0,
        unit="mg/dL",
        plain_note="Often called 'bad' cholesterol because excess levels can build up in arteries.",
    ),
    LabRule(
        name="HDL Cholesterol",
        patterns=(r"\bhdl\b(?:\s*cholesterol)?",),
        low=40.0,
        high=None,
        unit="mg/dL",
        plain_note="Often called 'good' cholesterol because it helps clear other forms of cholesterol.",
    ),
    LabRule(
        name="Triglycerides",
        patterns=(r"triglyceride[s]?",),
        low=None,
        high=150.0,
        unit="mg/dL",
        plain_note="A type of blood fat stored from excess calories.",
    ),
    LabRule(
        name="TSH (Thyroid Stimulating Hormone)",
        patterns=(r"\btsh\b", r"thyroid\s*stimulating\s*hormone"),
        low=0.4,
        high=4.0,
        unit="mIU/L",
        plain_note="Hormone that regulates thyroid gland activity and metabolism.",
    ),
    LabRule(
        name="Creatinine",
        patterns=(r"serum\s*creatinine", r"creatinine"),
        low=0.6,
        high=1.3,
        unit="mg/dL",
        plain_note="Waste marker filtered by the kidneys; helps evaluate kidney function.",
    ),
    LabRule(
        name="ALT (SGPT)",
        patterns=(r"\balt\b", r"\bsgpt\b"),
        low=7.0,
        high=55.0,
        unit="U/L",
        plain_note="Liver enzyme that can rise when liver cells are stressed or inflamed.",
    ),
    LabRule(
        name="AST (SGOT)",
        patterns=(r"\bast\b", r"\bsgot\b"),
        low=8.0,
        high=48.0,
        unit="U/L",
        plain_note="Enzyme found in the liver and muscles.",
    ),
    LabRule(
        name="Vitamin D (25-OH)",
        patterns=(r"vitamin\s*d", r"25-oh\s*vitamin\s*d"),
        low=30.0,
        high=100.0,
        unit="ng/mL",
        plain_note="Supports bone strength, calcium absorption, and immune health.",
    ),
)


def extract_text_from_upload(filename: str, content_bytes: bytes) -> str:
    """Extract text from an uploaded PDF or plain-text medical report."""
    lower = (filename or "").lower()
    if lower.endswith(".pdf"):
        text = _extract_pdf_bytes(content_bytes)
        if text:
            return text
        raise ValueError("Could not extract readable text from the uploaded PDF.")

    for encoding in ("utf-8", "latin-1"):
        try:
            text = content_bytes.decode(encoding).strip()
            if text:
                return text
        except UnicodeDecodeError:
            continue
    raise ValueError("Unsupported file encoding. Please upload a PDF or UTF-8 text report.")


def _extract_pdf_bytes(content_bytes: bytes) -> str:
    try:
        import pymupdf

        with pymupdf.open(stream=content_bytes, filetype="pdf") as doc:
            pages = [page.get_text("text").strip() for page in doc]
        return "\n".join(p for p in pages if p).strip()
    except ImportError:
        pass

    try:
        from io import BytesIO
        from pypdf import PdfReader

        reader = PdfReader(BytesIO(content_bytes))
        pages = [(page.extract_text() or "").strip() for page in reader.pages]
        return "\n".join(p for p in pages if p).strip()
    except ImportError:
        return ""


def parse_lab_findings(report_text: str) -> list[dict[str, Any]]:
    """Extract recognized lab values from free-form report text and classify them."""
    findings: list[dict[str, Any]] = []
    seen_names: set[str] = set()

    for line in report_text.splitlines():
        cleaned = line.strip()
        if not cleaned:
            continue
        for rule in LAB_RULES:
            if rule.name in seen_names:
                continue
            for pat in rule.patterns:
                match = re.search(
                    rf"(?:{pat})\s*[:=\-\s]*([0-9]+(?:\.[0-9]+)?)",
                    cleaned,
                    flags=re.IGNORECASE,
                )
                if match:
                    val = float(match.group(1))
                    # Normalize WBC/Platelets if written in raw cell counts (e.g. 7500 -> 7.5, 220000 -> 220)
                    if rule.name == "White Blood Cells (WBC)" and val > 100:
                        val = round(val / 1000.0, 2)
                    elif rule.name == "Platelets" and val > 5000:
                        val = round(val / 1000.0, 1)

                    status = _classify_value(val, rule.low, rule.high)
                    findings.append(
                        {
                            "test": rule.name,
                            "value": val,
                            "unit": rule.unit,
                            "reference": _format_reference(rule.low, rule.high, rule.unit),
                            "status": status,
                            "meaning": rule.plain_note,
                        }
                    )
                    seen_names.add(rule.name)
                    break
    return findings


def _classify_value(value: float, low: float | None, high: float | None) -> str:
    if low is not None and value < low:
        return "Low"
    if high is not None and value > high:
        return "High"
    return "Normal"


def _format_reference(low: float | None, high: float | None, unit: str) -> str:
    if low is not None and high is not None:
        return f"{low:g} - {high:g} {unit}"
    if high is not None:
        return f"<= {high:g} {unit}"
    if low is not None:
        return f">= {low:g} {unit}"
    return unit


def explain_medical_report(report_text: str) -> dict[str, Any]:
    """Analyze a medical report and return structured biomarkers plus an AI/local explanation."""
    cleaned = (report_text or "").strip()
    if not cleaned:
        raise ValueError("Report text is empty. Please paste a report or upload a PDF/TXT file.")

    findings = parse_lab_findings(cleaned)
    prompt = _build_report_prompt(cleaned, findings)
    gemini_result = generate_response(
        prompt,
        system_instruction=(
            "You are a careful medical communication assistant. Explain lab reports in warm, "
            "plain English for patients. Highlight normal vs out-of-range markers clearly, "
            "avoid diagnosing, suggest 2-3 helpful questions for their doctor, and keep it well structured."
        ),
        temperature=0.25,
    )

    if gemini_result.used_gemini and gemini_result.text:
        explanation = gemini_result.text
        if "not a medical diagnosis" not in explanation.lower():
            explanation = f"{explanation}\n\n_{MEDICAL_DISCLAIMER}_"
        ai_powered = True
    else:
        explanation = _build_local_explanation(cleaned, findings)
        ai_powered = False

    flagged_count = sum(1 for f in findings if f["status"] != "Normal")
    return {
        "summary": explanation,
        "findings": findings,
        "flagged_count": flagged_count,
        "total_detected": len(findings),
        "ai_powered": ai_powered,
        "disclaimer": MEDICAL_DISCLAIMER,
    }


def _build_report_prompt(report_text: str, findings: list[dict[str, Any]]) -> str:
    parsed_block = "\n".join(
        f"- {f['test']}: {f['value']} {f['unit']} (Ref: {f['reference']}, Status: {f['status']})"
        for f in findings
    )
    return (
        "Please explain the following medical/lab report in simple, reassuring language for a patient.\n"
        "Include:\n"
        "1. Overall Summary\n"
        "2. Key Markers Explained (noting any High or Low values)\n"
        "3. Practical Next Steps & Questions to Ask Your Doctor\n\n"
        f"Parsed Markers:\n{parsed_block or 'None automatically parsed'}\n\n"
        f"Raw Report Text:\n{report_text[:4000]}"
    )


def _build_local_explanation(report_text: str, findings: list[dict[str, Any]]) -> str:
    if not findings:
        preview = report_text[:320].replace("\n", " ")
        return (
            "### Report Overview\n"
            "I received your report text, though standard numeric lab markers (such as Hemoglobin, "
            "Glucose, Cholesterol, TSH, or Creatinine) were not detected in a standard `Test: Value` format.\n\n"
            f"**Excerpt reviewed:** \"{preview}{'...' if len(report_text) > 320 else ''}\"\n\n"
            "### Helpful Next Steps\n"
            "- If this is a scanned image PDF or narrative radiology note, try pasting the numeric lab table directly.\n"
            "- Bring this report to a **General Medicine** consultation (Dr. Marcus Vance) for a personalized review.\n\n"
            f"_{MEDICAL_DISCLAIMER}_"
        )

    abnormal = [f for f in findings if f["status"] != "Normal"]
    normal = [f for f in findings if f["status"] == "Normal"]

    lines = ["### Overall Summary"]
    if abnormal:
        names = ", ".join(f"{f['test']} ({f['status']})" for f in abnormal)
        lines.append(
            f"Detected **{len(findings)}** lab markers: **{len(normal)} within typical reference ranges** "
            f"and **{len(abnormal)} outside typical range** ({names})."
        )
    else:
        lines.append(
            f"All **{len(findings)}** detected lab markers fall within standard adult reference ranges."
        )

    lines.append("\n### Marker-by-Marker Breakdown")
    for item in findings:
        badge = "✅ Normal" if item["status"] == "Normal" else f"⚠️ {item['status']}"
        lines.append(
            f"- **{item['test']}**: `{item['value']} {item['unit']}` "
            f"(Typical: {item['reference']}) — **{badge}**. {item['meaning']}"
        )

    lines.append("\n### Questions to Ask Your Doctor")
    if abnormal:
        lines.append("- Could lifestyle adjustments, hydration, or repeat testing help clarify the out-of-range markers?")
        lines.append("- Should I schedule a follow-up with a specialist based on these results?")
    else:
        lines.append("- Are these values optimal given my age, medical history, and current medications?")
        lines.append("- When should I schedule my next routine wellness screening?")

    lines.append(f"\n_{MEDICAL_DISCLAIMER}_")
    return "\n".join(lines)
