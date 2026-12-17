"""Gemini API integration with graceful fallback when no API key is configured."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DEFAULT_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

MEDIBOT_SYSTEM_PROMPT = """You are MediBot, a compassionate, accurate AI hospital assistant for MediCare General Hospital.

Guidelines:
1. Be clear, empathetic, concise, and easy for patients to understand.
2. When hospital policy/context is provided, base your answer strictly on that context and do not invent phone numbers, prices, or hours.
3. If the user asks about something unrelated to MediCare General Hospital, doctors, appointments, lab reports, or health/medical topics — or asks for specific hospital information not present in the provided context — reply: "Sorry, I don't know that information."
4. Never claim to diagnose conditions or prescribe medications. Offer general educational guidance and suggest consulting a qualified physician.
5. For potentially urgent symptoms (chest pain, difficulty breathing, severe bleeding, sudden weakness/numbness, suicidal thoughts), advise immediate emergency care (call 911 or visit the 24/7 Emergency Bay).
"""


@dataclass
class GeminiResult:
    """Result returned by a Gemini generation attempt."""

    text: str | None
    used_gemini: bool
    model: str
    error: str | None = None


def get_api_key() -> str:
    """Return the configured Gemini API key, or an empty string if unset."""
    load_dotenv(BASE_DIR / ".env", override=False)
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if key.lower() in {"", "your_api_key_here", "your_gemini_api_key"}:
        return ""
    return key


def is_gemini_configured() -> bool:
    """Return True when a non-placeholder GEMINI_API_KEY is available."""
    return bool(get_api_key())


def get_active_model_name() -> str:
    """Return the configured Gemini model identifier."""
    return os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL


def generate_response(
    prompt: str,
    system_instruction: str = MEDIBOT_SYSTEM_PROMPT,
    history: list[dict[str, str]] | None = None,
    temperature: float = 0.3,
) -> GeminiResult:
    """Generate a response from Gemini if configured; otherwise return an unconfigured result."""
    api_key = get_api_key()
    model_name = get_active_model_name()
    if not api_key:
        return GeminiResult(
            text=None,
            used_gemini=False,
            model=model_name,
            error="GEMINI_API_KEY is not configured.",
        )

    formatted_prompt = _build_prompt_with_history(prompt, history)

    # Prefer the current google-genai SDK; fall back to legacy google-generativeai if present.
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=model_name,
            contents=formatted_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=temperature,
            ),
        )
        text = (response.text or "").strip()
        if text:
            return GeminiResult(text=text, used_gemini=True, model=model_name)
        return GeminiResult(
            text=None,
            used_gemini=False,
            model=model_name,
            error="Gemini returned an empty response.",
        )
    except ImportError:
        pass
    except Exception as exc:
        return GeminiResult(
            text=None,
            used_gemini=False,
            model=model_name,
            error=f"Gemini API error: {exc}",
        )

    try:
        import google.generativeai as legacy_genai  # type: ignore

        legacy_genai.configure(api_key=api_key)
        model = legacy_genai.GenerativeModel(
            model_name=model_name,
            system_instruction=system_instruction,
        )
        response = model.generate_content(formatted_prompt)
        text = (getattr(response, "text", "") or "").strip()
        if text:
            return GeminiResult(text=text, used_gemini=True, model=model_name)
        return GeminiResult(
            text=None,
            used_gemini=False,
            model=model_name,
            error="Legacy Gemini SDK returned an empty response.",
        )
    except Exception as exc:
        return GeminiResult(
            text=None,
            used_gemini=False,
            model=model_name,
            error=f"Gemini API error: {exc}",
        )


def _build_prompt_with_history(prompt: str, history: list[dict[str, Any]] | None) -> str:
    """Format recent conversation turns alongside the latest prompt."""
    if not history:
        return prompt
    lines = ["Recent conversation:"]
    for item in history[-6:]:
        role = "Patient" if item.get("role") == "user" else "MediBot"
        msg = str(item.get("message", "")).strip()
        if msg:
            lines.append(f"{role}: {msg}")
    lines.append(f"\nCurrent Patient Message: {prompt}")
    return "\n".join(lines)
