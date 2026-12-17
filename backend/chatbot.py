"""Conversational AI & workflow router for MediBot."""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

from ai.gemini import MEDIBOT_SYSTEM_PROMPT, generate_response, is_gemini_configured
from ai.rag import retrieve_hospital_context
from ai.report import explain_medical_report, parse_lab_findings
from backend.appointment import (
    book_appointment,
    cancel_appointment_by_code,
    find_appointments,
    normalize_time_slot,
)
from backend.doctor import (
    find_doctor,
    format_doctors_summary,
    get_all_doctors,
    get_doctor_availability,
    get_specialties,
    recommend_specialty,
)
from database.database import get_chat_history, save_chat_message

EMERGENCY_KEYWORDS = (
    "chest pain",
    "heart attack",
    "can't breathe",
    "cannot breathe",
    "difficulty breathing",
    "shortness of breath",
    "unconscious",
    "passed out",
    "heavy bleeding",
    "severe bleeding",
    "stroke",
    "slurred speech",
    "suicidal",
    "suicide",
    "overdose",
    "anaphylaxis",
    "choking",
)

HOSPITAL_INFO_KEYWORDS = (
    "hour",
    "timing",
    "visiting",
    "visit",
    "open",
    "location",
    "address",
    "parking",
    "pharmacy",
    "lab",
    "blood test",
    "fasting",
    "x-ray",
    "mri",
    "ct",
    "insurance",
    "billing",
    "cashless",
    "payment",
    "package",
    "checkup",
    "wifi",
    "wi-fi",
    "cafe",
    "cafeteria",
    "ambulance",
    "helpline",
    "phone",
    "contact",
    "department",
    "icu",
    "emergency",
    "cancel",
    "policy",
)

GREETING_KEYWORDS = {"hi", "hello", "hey", "good morning", "good afternoon", "good evening"}

MEDICAL_DOMAIN_KEYWORDS = (
    "hospital",
    "clinic",
    "medicare",
    "symptom",
    "pain",
    "ache",
    "medicine",
    "medication",
    "tablet",
    "prescription",
    "report",
    "test",
    "blood",
    "health",
    "sick",
    "ill",
    "nurse",
    "surgery",
    "vaccine",
    "vaccination",
    "immunization",
    "appointment",
    "ward",
    "opd",
    "diagnosis",
    "treatment",
    "wellness",
    "therapy",
    "rehab",
    "diet",
    "eat",
    "food",
    "meal",
    "nutrition",
    "patient",
    "patients",
)

CONDITION_GUIDANCE: tuple[dict[str, Any], ...] = (
    {
        "title": "Diabetes / High Blood Sugar",
        "keywords": ("diabetes", "diabetic", "sugar", "blood sugar", "glucose", "hba1c"),
        "specialty": "General Medicine",
        "eat": [
            "Non-starchy vegetables (spinach, broccoli, bitter gourd, cucumber, green beans)",
            "High-fiber whole grains in measured portions (oats, brown rice, quinoa, millets, whole-wheat roti)",
            "Lean proteins (eggs, fish, skinless chicken, lentils/dal, chickpeas, tofu, plain Greek yogurt)",
            "Low-glycemic fruits in moderation (berries, guava, apple, pear) and small portions of nuts/seeds",
        ],
        "limit": [
            "Sugary drinks, packaged fruit juices, sodas, sweets, pastries, and desserts",
            "Refined carbs (white bread, maida, large portions of white rice or fried potatoes)",
            "Deep-fried snacks and heavily processed foods",
        ],
        "tips": [
            "Eat smaller, balanced meals at regular times instead of skipping meals.",
            "Take a 20-30 minute walk after meals if cleared by your doctor, and monitor blood sugar as advised.",
        ],
    },
    {
        "title": "High Blood Pressure (Hypertension)",
        "keywords": ("blood pressure", "hypertension", "bp"),
        "specialty": "Cardiology",
        "eat": [
            "Potassium-rich vegetables and fruits (spinach, bananas, avocado, tomatoes, sweet potatoes)",
            "Whole grains (oats, brown rice), unsalted nuts/seeds, beans, and low-fat dairy",
            "Heart-healthy proteins (grilled/steamed fish, lentils, skinless poultry) seasoned with herbs/garlic instead of salt",
        ],
        "limit": [
            "High-sodium foods (pickles, papad, salted chips, canned soups, processed meats, fast food)",
            "Excess caffeine and alcohol",
        ],
        "tips": [
            "Aim to keep daily salt intake low and check food labels for sodium.",
            "Stay active and track home blood pressure readings for your doctor visit.",
        ],
    },
    {
        "title": "High Cholesterol / Heart Care",
        "keywords": ("cholesterol", "heart", "cardiac", "ldl", "triglyceride"),
        "specialty": "Cardiology",
        "eat": [
            "Soluble-fiber foods (oatmeal, barley, kidney beans, apples, flaxseeds, chia seeds)",
            "Healthy fats (olive oil, walnuts, almonds, fatty fish like salmon or mackerel)",
            "Plenty of colorful vegetables and leafy greens",
        ],
        "limit": [
            "Trans fats, deep-fried foods, bakery shortening, butter, ghee in excess, and fatty red meats",
            "Sugary beverages and refined snacks that raise triglycerides",
        ],
        "tips": [
            "Choose baking, steaming, or grilling over deep-frying.",
            "Routine lipid panel monitoring helps track progress.",
        ],
    },
    {
        "title": "Anemia / Low Hemoglobin",
        "keywords": ("anemia", "anaemia", "hemoglobin", "low hb", "iron"),
        "specialty": "General Medicine",
        "eat": [
            "Iron-rich foods (spinach, lentils, chickpeas, beetroot, pomegranate, dates, eggs, lean meat)",
            "Vitamin C foods alongside meals (lemon juice, oranges, amla, bell peppers) to boost iron absorption",
        ],
        "limit": [
            "Drinking tea or coffee right with or immediately after meals (tannins block iron absorption)",
        ],
        "tips": [
            "Ask your physician whether you need iron, folate, or Vitamin B12 testing before taking supplements.",
        ],
    },
    {
        "title": "Fever, Cold & Viral Recovery",
        "keywords": ("fever", "cold", "flu", "viral", "cough"),
        "specialty": "General Medicine",
        "eat": [
            "Warm hydrating fluids (water, clear vegetable or chicken soup, coconut water, ORS, ginger herbal tea)",
            "Light, easy-to-digest foods (khichdi, oatmeal, soft rice, boiled eggs, bananas, steamed vegetables)",
        ],
        "limit": [
            "Heavy oily, spicy, or fried foods and chilled sugary drinks",
        ],
        "tips": [
            "Prioritize rest and steady hydration; seek urgent care if fever stays high (>102 F / 38.9 C) or breathing feels difficult.",
        ],
    },
    {
        "title": "Thyroid Support",
        "keywords": ("thyroid", "tsh", "hypothyroid", "hyperthyroid"),
        "specialty": "General Medicine",
        "eat": [
            "Balanced home-cooked meals with protein (eggs, lentils, fish, nuts) and selenium/zinc sources",
            "Cooked vegetables, whole grains, and normal iodized salt in moderation",
        ],
        "limit": [
            "Ultra-processed packaged foods and excess soy or calcium/iron supplements near thyroid pill timing",
        ],
        "tips": [
            "If prescribed thyroid medication, take it on an empty stomach with water and wait 30-60 minutes before eating or drinking coffee.",
        ],
    },
    {
        "title": "Kidney Care / High Creatinine",
        "keywords": ("kidney", "renal", "creatinine"),
        "specialty": "General Medicine",
        "eat": [
            "Fresh, low-sodium home-cooked meals with portion-controlled protein as advised by your doctor",
            "Kidney-friendly produce (cauliflower, cabbage, bell peppers, apples, berries) tailored to your lab potassium/phosphorus levels",
        ],
        "limit": [
            "Excess salt, processed/canned foods, dark colas, high-protein gym supplements, and unprescribed painkillers (NSAIDs)",
        ],
        "tips": [
            "Kidney diets depend strongly on your exact blood creatinine and potassium labs — review your report with a doctor before major diet changes.",
        ],
    },
    {
        "title": "Acidity, Gastritis & Stomach Upset",
        "keywords": ("acidity", "gastritis", "acid reflux", "heartburn", "stomach", "ulcer", "indigestion"),
        "specialty": "General Medicine",
        "eat": [
            "Soothing, bland foods (plain yogurt/curd, bananas, oatmeal, boiled vegetables, coconut water)",
            "Smaller, frequent meals instead of large heavy plates",
        ],
        "limit": [
            "Spicy, deep-fried, very sour/citrus foods on an empty stomach, carbonated sodas, and excess coffee",
            "Lying down immediately after eating (wait 2-3 hours after dinner)",
        ],
        "tips": [
            "Keep dinner light and stay upright after meals to reduce reflux.",
        ],
    },
)

RAG_RELEVANCE_THRESHOLD = 0.25

FOOD_SUGGESTION_KEYWORDS = (
    "eat",
    "eating",
    "food",
    "foods",
    "diet",
    "meal",
    "meals",
    "avoid",
    "drink",
    "drinks",
    "nutrition",
    "breakfast",
    "lunch",
    "dinner",
    "snack",
    "snacks",
    "fruit",
    "fruits",
    "vegetable",
    "vegetables",
    "menu",
)

OUT_OF_SCOPE_REPLY = (
    "Sorry, I don't know that information. I can only help with MediCare General Hospital "
    "details, doctors, appointments, lab reports, and general health guidance."
)

# In-memory per-session booking state for multi-turn appointment scheduling.
_BOOKING_SESSIONS: dict[str, dict[str, Any]] = {}


def handle_chat_message(message: str, session_id: str = "default") -> dict[str, Any]:
    """Process a user chat message, update history, and return structured response payload."""
    user_text = (message or "").strip()
    if not user_text:
        raise ValueError("Message cannot be empty.")

    save_chat_message(session_id, "user", user_text, intent="user_input")

    # 1. Immediate emergency safety guard.
    if _is_emergency(user_text):
        reply = (
            "**URGENT MEDICAL ALERT**\n\n"
            "Your message mentions symptoms that may require immediate emergency care.\n"
            "- **Call 911** (or local emergency services) right away, OR\n"
            "- Call MediCare General Hospital **24/7 Emergency Helpline: +1 (800) 555-0911**\n"
            "- **Emergency Bay:** Gate 1 (open 24/7, ambulance dispatch available).\n\n"
            "Do not wait for an online appointment if you are experiencing chest pain, trouble breathing, "
            "sudden weakness, severe bleeding, or loss of consciousness."
        )
        return _finalize_reply(
            session_id=session_id,
            reply=reply,
            intent="emergency",
            emergency=True,
            suggestions=["Hospital location & Gate 1", "Call 24/7 Helpline info"],
        )

    lower = user_text.lower()

    # 2. Allow cancelling an active multi-turn booking flow.
    if session_id in _BOOKING_SESSIONS and any(w in lower for w in ("stop", "exit", "cancel booking", "nevermind")):
        _BOOKING_SESSIONS.pop(session_id, None)
        return _finalize_reply(
            session_id=session_id,
            reply="No problem — I cancelled the appointment booking flow. How else can I help you today?",
            intent="booking_aborted",
            suggestions=["Find a doctor", "Hospital visiting hours", "Explain a lab report"],
        )

    # 3. Booking code lookup or cancellation (e.g., MED-A1B2C3).
    code_match = re.search(r"\b(MED-[A-Z0-9]{4,8})\b", user_text.upper())
    if code_match:
        return _handle_booking_code_action(session_id, user_text, code_match.group(1))

    # 4. Continue active multi-turn booking session OR start one if requested.
    if session_id in _BOOKING_SESSIONS or _wants_to_book(lower):
        return _handle_booking_conversation(session_id, user_text)

    # 5. Greeting shortcut.
    if lower.strip("!.? ") in GREETING_KEYWORDS:
        reply = (
            "Hello! I'm **MediBot**, your AI assistant at **MediCare General Hospital**.\n\n"
            "I can help you with:\n"
            "- **Finding a specialist** and checking consultation fees or clinic days\n"
            "- **Booking or cancelling appointments** right here in chat\n"
            "- **Hospital info** (visiting hours, lab/pharmacy timings, insurance, parking)\n"
            "- **Explaining medical lab reports** in plain English\n\n"
            "How can I assist you today?"
        )
        return _finalize_reply(
            session_id=session_id,
            reply=reply,
            intent="greeting",
            suggestions=[
                "Book an appointment",
                "Show all doctors",
                "What are visiting hours?",
                "Accepted insurance plans",
            ],
        )

    # 6. Inline lab report detection if user pasted numeric markers into chat.
    if len(parse_lab_findings(user_text)) >= 2:
        analysis = explain_medical_report(user_text)
        return _finalize_reply(
            session_id=session_id,
            reply=analysis["summary"],
            intent="report_explanation",
            ai_powered=analysis["ai_powered"],
            suggestions=["Book a General Medicine follow-up", "Open Lab Report Explainer tab"],
        )

    # 7. Doctor directory / specialty search intent.
    if _asks_about_doctors(lower):
        return _handle_doctor_query(session_id, user_text)

    # 8. Retrieve RAG chunks + optionally call Gemini for grounded answer.
    return _handle_rag_and_general_query(session_id, user_text)


def _is_emergency(text: str) -> bool:
    lower = text.lower()
    return any(keyword in lower for keyword in EMERGENCY_KEYWORDS)


def _wants_to_book(lower: str) -> bool:
    booking_phrases = (
        "book an appointment",
        "book appointment",
        "schedule an appointment",
        "schedule appointment",
        "make an appointment",
        "reserve a slot",
        "book a visit",
        "book doctor",
        "see a doctor",
    )
    return any(phrase in lower for phrase in booking_phrases)


def _asks_about_doctors(lower: str) -> bool:
    doctor_terms = (
        "doctor",
        "specialist",
        "physician",
        "cardiologist",
        "pediatrician",
        "neurologist",
        "dermatologist",
        "orthopedic",
        "gynecologist",
        "ent",
        "dr.",
    )
    return any(re.search(rf"\b{re.escape(term)}", lower) for term in doctor_terms)


def _handle_booking_code_action(session_id: str, user_text: str, code: str) -> dict[str, Any]:
    lower = user_text.lower()
    if "cancel" in lower:
        try:
            cancelled = cancel_appointment_by_code(code)
            reply = (
                f"Appointment **{cancelled['booking_code']}** with **{cancelled['doctor_name']}** "
                f"on **{cancelled['appointment_date']} at {cancelled['appointment_time']}** has been **Cancelled**."
            )
        except ValueError as exc:
            reply = str(exc)
        return _finalize_reply(session_id, reply, intent="appointment_cancel")

    matches = find_appointments(booking_code=code)
    if not matches:
        reply = f"I could not find an appointment with booking code **{code}**. Please double-check the code or visit the **Appointments** tab."
    else:
        appt = matches[0]
        reply = (
            f"**Appointment Details ({appt['booking_code']})**\n"
            f"- **Patient:** {appt['patient_name']} ({appt['patient_phone']})\n"
            f"- **Doctor:** {appt['doctor_name']} ({appt['doctor_specialty']})\n"
            f"- **Date & Time:** {appt['appointment_date']} at {appt['appointment_time']}\n"
            f"- **Room:** {appt['room_number']} | **Status:** {appt['status']}"
        )
    return _finalize_reply(
        session_id,
        reply,
        intent="appointment_lookup",
        suggestions=[f"Cancel {code}", "Book another appointment"],
    )


def _handle_booking_conversation(session_id: str, user_text: str) -> dict[str, Any]:
    state = _BOOKING_SESSIONS.setdefault(
        session_id,
        {
            "doctor_id": None,
            "doctor_name": None,
            "date": None,
            "time": None,
            "patient_name": None,
            "patient_phone": None,
            "reason": "",
        },
    )

    _extract_booking_entities(user_text, state)

    # Step A: Need doctor selection.
    if not state["doctor_id"]:
        doctors = get_all_doctors()
        spec = recommend_specialty(user_text)
        if spec:
            filtered = get_all_doctors(specialty=spec)
            if len(filtered) == 1:
                doc = filtered[0]
                state["doctor_id"] = doc["id"]
                state["doctor_name"] = doc["name"]
            else:
                doctors = filtered

        if not state["doctor_id"]:
            doc_lines = format_doctors_summary(doctors)
            reply = (
                "I'd be happy to book an appointment for you! **Which doctor would you like to see?**\n\n"
                f"{doc_lines}\n\n"
                "Reply with a doctor's name or specialty (e.g., *Dr. Ananya Sharma* or *Cardiology*)."
            )
            return _finalize_reply(
                session_id,
                reply,
                intent="booking_collect_doctor",
                booking_state=state,
                suggestions=[d["name"] for d in doctors[:3]],
            )

    doctor = find_doctor(doctor_id=state["doctor_id"])
    assert doctor is not None

    # Step B: Need appointment date.
    if not state["date"]:
        days = ", ".join(doctor["available_days"])
        next_dates = _next_clinic_dates(doctor["available_days"], count=3)
        reply = (
            f"Great, you selected **{doctor['name']}** ({doctor['specialty']}, Room {doctor['room_number']}).\n"
            f"Clinic days: **{days}**.\n\n"
            f"Please enter your preferred **date** (`YYYY-MM-DD`, or *today* / *tomorrow*)."
        )
        return _finalize_reply(
            session_id,
            reply,
            intent="booking_collect_date",
            booking_state=state,
            suggestions=next_dates,
        )

    # Validate date works for this doctor.
    try:
        availability = get_doctor_availability(doctor["id"], state["date"])
    except ValueError as exc:
        state["date"] = None
        return _finalize_reply(session_id, str(exc), intent="booking_collect_date", booking_state=state)

    if not availability["works_on_date"] or not availability["open_slots"]:
        days = ", ".join(doctor["available_days"])
        bad_date = state["date"]
        state["date"] = None
        state["time"] = None
        next_dates = _next_clinic_dates(doctor["available_days"], count=3)
        reply = (
            f"**{doctor['name']}** has no available clinic slots on **{bad_date}** ({availability['weekday']}).\n"
            f"Clinic days are **{days}**. Please pick another date (for example: {', '.join(next_dates)})."
        )
        return _finalize_reply(
            session_id,
            reply,
            intent="booking_collect_date",
            booking_state=state,
            suggestions=next_dates,
        )

    # Step C: Need time slot.
    if not state["time"]:
        slots_str = ", ".join(availability["open_slots"])
        reply = (
            f"Open time slots for **{doctor['name']}** on **{state['date']}**:\n"
            f"**{slots_str}**\n\n"
            "Which time slot works best for you?"
        )
        return _finalize_reply(
            session_id,
            reply,
            intent="booking_collect_time",
            booking_state=state,
            suggestions=availability["open_slots"][:4],
        )

    matched_slot = normalize_time_slot(state["time"], availability["open_slots"])
    if not matched_slot:
        state["time"] = None
        slots_str = ", ".join(availability["open_slots"])
        reply = f"That time is unavailable. Please choose one of the open slots: **{slots_str}**."
        return _finalize_reply(
            session_id,
            reply,
            intent="booking_collect_time",
            booking_state=state,
            suggestions=availability["open_slots"][:4],
        )
    state["time"] = matched_slot

    # Step D: Need patient name & phone.
    if not state["patient_name"] or not state["patient_phone"]:
        missing = []
        if not state["patient_name"]:
            missing.append("**full name**")
        if not state["patient_phone"]:
            missing.append("**phone number**")
        reply = (
            f"Holding **{state['time']}** on **{state['date']}** with **{doctor['name']}**.\n"
            f"Please share your {' and '.join(missing)} to confirm (e.g., `John Doe, 555-234-5678`)."
        )
        return _finalize_reply(
            session_id,
            reply,
            intent="booking_collect_patient",
            booking_state=state,
        )

    # Step E: Confirm and persist appointment.
    try:
        appt = book_appointment(
            patient_name=state["patient_name"],
            patient_phone=state["patient_phone"],
            doctor_id=doctor["id"],
            appointment_date=state["date"],
            appointment_time=state["time"],
            reason=state.get("reason", "General consultation"),
        )
    except ValueError as exc:
        state["time"] = None
        return _finalize_reply(session_id, str(exc), intent="booking_error", booking_state=state)

    _BOOKING_SESSIONS.pop(session_id, None)
    reply = (
        f"**Appointment Confirmed!**\n\n"
        f"- **Booking Code:** `{appt['booking_code']}`\n"
        f"- **Doctor:** {appt['doctor_name']} ({appt['doctor_specialty']})\n"
        f"- **Date & Time:** {appt['appointment_date']} at {appt['appointment_time']}\n"
        f"- **Room:** {appt['room_number']} | **Fee:** ${appt['consultation_fee']}\n"
        f"- **Patient:** {appt['patient_name']} ({appt['patient_phone']})\n\n"
        "Please arrive 15 minutes early with a valid photo ID. Save your booking code if you need to check or cancel later."
    )
    return _finalize_reply(
        session_id,
        reply,
        intent="booking_confirmed",
        suggestions=[f"Check {appt['booking_code']}", "Hospital parking & check-in"],
    )


def _extract_booking_entities(text: str, state: dict[str, Any]) -> None:
    """Heuristically extract doctor, date, time, phone, and name from user input."""
    lower = text.lower()

    # Doctor match by name or specialty if not yet chosen.
    if not state["doctor_id"]:
        for doc in get_all_doctors():
            last_name = doc["name"].split()[-1].lower()
            spec_lower = doc["specialty"].lower()
            if (
                re.search(rf"\b{re.escape(doc['name'].lower())}\b", lower)
                or re.search(rf"\b{re.escape(last_name)}\b", lower)
                or re.search(rf"\b{re.escape(spec_lower)}\b", lower)
            ):
                state["doctor_id"] = doc["id"]
                state["doctor_name"] = doc["name"]
                break

    # Date match (YYYY-MM-DD, today, tomorrow).
    if not state["date"]:
        date_match = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text)
        if date_match:
            state["date"] = date_match.group(1)
        elif "tomorrow" in lower:
            state["date"] = (date.today() + timedelta(days=1)).isoformat()
        elif "today" in lower:
            state["date"] = date.today().isoformat()

    # Time match (e.g., 10:00 AM, 2:30 pm, 14:00, 9 AM).
    if not state["time"]:
        time_match = re.search(r"\b(\d{1,2}(?::\d{2})?\s*(?:am|pm))\b", lower)
        if time_match:
            state["time"] = time_match.group(1).upper()

    # Phone number match.
    if not state["patient_phone"]:
        phone_match = re.search(r"(\+?\d[\d\s\-()]{6,}\d)", text)
        if phone_match:
            candidate = phone_match.group(1).strip()
            if not re.fullmatch(r"20\d{2}-\d{2}-\d{2}", candidate):
                state["patient_phone"] = candidate

    # Patient name extraction when awaiting patient info.
    if state["doctor_id"] and state["date"] and state["time"] and not state["patient_name"]:
        # Remove phone number, booking phrases, and punctuation to isolate name.
        cleaned = re.sub(r"(\+?\d[\d\s\-()]{6,}\d)", "", text)
        cleaned = re.sub(r"\b(my name is|name is|name|i am|phone|is|call me)\b", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"[,:|/]+", " ", cleaned).strip(" .")
        words = [w for w in cleaned.split() if re.match(r"^[A-Za-z][A-Za-z'\-\.]*$", w)]
        if 1 <= len(words) <= 4:
            state["patient_name"] = " ".join(w.capitalize() for w in words)


def _next_clinic_dates(available_days: list[str], count: int = 3) -> list[str]:
    results: list[str] = []
    cursor = date.today()
    for _ in range(21):
        if cursor.strftime("%a") in available_days:
            results.append(cursor.isoformat())
            if len(results) >= count:
                break
        cursor += timedelta(days=1)
    return results


def _handle_doctor_query(session_id: str, user_text: str) -> dict[str, Any]:
    recommended = recommend_specialty(user_text)
    if recommended:
        doctors = get_all_doctors(specialty=recommended)
        header = f"For concerns related to **{recommended}**, here are our available specialists:\n\n"
    else:
        doctors = get_all_doctors()
        header = f"Here are our doctors across **{len(get_specialties())} specialties** at MediCare General Hospital:\n\n"

    reply = header + format_doctors_summary(doctors) + "\n\nWould you like me to book an appointment with any of these doctors?"
    return _finalize_reply(
        session_id,
        reply,
        intent="doctor_lookup",
        suggestions=[f"Book with {doctors[0]['name']}" if doctors else "Book an appointment", "Show all specialties"],
    )


def _normalize_query_text(text: str) -> str:
    """Collapse repeated letters (e.g. 'sugaar' -> 'sugar', 'patiennts' -> 'patients') for forgiving matching."""
    return re.sub(r"([a-z])\1+", r"\1", (text or "").lower())


def _asks_about_food(text: str) -> bool:
    """Return True only when the user explicitly asks about food, diet, or what to eat."""
    lower = (text or "").lower()
    collapsed = _normalize_query_text(text)
    return any(
        re.search(rf"\b{re.escape(kw)}\b", lower)
        or re.search(rf"\b{re.escape(_normalize_query_text(kw))}\b", collapsed)
        for kw in FOOD_SUGGESTION_KEYWORDS
    )


def _match_condition_guidance(user_text: str) -> dict[str, Any] | None:
    """Match a medical condition for diet/care suggestions, handling common typos."""
    lower = (user_text or "").lower()
    collapsed = _normalize_query_text(user_text)
    for item in CONDITION_GUIDANCE:
        for kw in item["keywords"]:
            kw_collapsed = _normalize_query_text(kw)
            if re.search(rf"\b{re.escape(kw)}", lower) or re.search(rf"\b{re.escape(kw_collapsed)}", collapsed):
                return item
    return None


def _format_condition_guidance(item: dict[str, Any], matched_docs: list[dict[str, Any]]) -> str:
    """Format structured diet and lifestyle guidance for a matched condition."""
    eat_lines = "\n".join(f"- {line}" for line in item["eat"])
    limit_lines = "\n".join(f"- {line}" for line in item["limit"])
    tip_lines = "\n".join(f"- {line}" for line in item["tips"])

    parts = [
        f"### {item['title']} — Food & Care Suggestions",
        f"**Foods to Include:**\n{eat_lines}",
        f"**Foods to Limit or Avoid:**\n{limit_lines}",
        f"**Helpful Daily Tips:**\n{tip_lines}",
    ]
    if matched_docs:
        parts.append(f"**Recommended MediCare Specialist ({item['specialty']}):**\n{format_doctors_summary(matched_docs)}")
    parts.append(
        "_Disclaimer: These are general nutrition and wellness tips, not a substitute for personalized medical advice. "
        "Please consult a doctor or dietitian for a plan tailored to your lab results and medications._"
    )
    return "\n\n".join(parts)


def _is_in_scope_query(
    user_text: str,
    chunks: list[dict[str, Any]],
    recommended_spec: str | None,
    condition_match: dict[str, Any] | None = None,
) -> bool:
    """Return True when the query relates to hospital info, doctors, or health."""
    if recommended_spec or condition_match:
        return True
    lower = user_text.lower()
    collapsed = _normalize_query_text(user_text)
    if any(re.search(rf"\b{re.escape(k)}", lower) for k in HOSPITAL_INFO_KEYWORDS):
        return True
    if any(
        re.search(rf"\b{re.escape(k)}", lower) or re.search(rf"\b{re.escape(_normalize_query_text(k))}", collapsed)
        for k in MEDICAL_DOMAIN_KEYWORDS
    ):
        return True
    if chunks and chunks[0]["score"] >= RAG_RELEVANCE_THRESHOLD:
        return True
    return False


def _handle_rag_and_general_query(session_id: str, user_text: str) -> dict[str, Any]:
    chunks = retrieve_hospital_context(user_text, top_k=3)
    matched_condition = _match_condition_guidance(user_text)
    wants_food_guidance = _asks_about_food(user_text)
    condition_match = matched_condition if wants_food_guidance else None
    recommended_spec = recommend_specialty(user_text) or (matched_condition["specialty"] if matched_condition else None)
    matched_docs = get_all_doctors(specialty=recommended_spec) if recommended_spec else []

    if not _is_in_scope_query(user_text, chunks, recommended_spec, matched_condition):
        return _finalize_reply(
            session_id,
            OUT_OF_SCOPE_REPLY,
            intent="out_of_scope",
            ai_powered=False,
            sources=[],
            suggestions=["Hospital visiting hours", "Show all doctors", "What should sugar patients eat?"],
        )

    if wants_food_guidance and not condition_match:
        reply = (
            "I can share food suggestions for a specific health condition. "
            "Which condition are you asking about — for example, **diabetes/sugar, high blood pressure, "
            "high cholesterol, anemia, fever, thyroid, kidney care, or acidity**?"
        )
        return _finalize_reply(
            session_id,
            reply,
            intent="food_clarification",
            ai_powered=False,
            sources=[],
            suggestions=[
                "What should sugar patients eat?",
                "What food should BP patients avoid?",
                "Food suggestions for fever",
            ],
        )

    history = get_chat_history(session_id, limit=8)
    relevant_chunks = [c for c in chunks if c["score"] >= RAG_RELEVANCE_THRESHOLD]

    context_blocks = []
    if relevant_chunks:
        rag_text = "\n\n".join(f"[Page {c['page']} - {c['heading']}]\n{c['text']}" for c in relevant_chunks)
        context_blocks.append(f"Hospital Document Context:\n{rag_text}")
    if condition_match:
        context_blocks.append(
            f"Condition Care Reference ({condition_match['title']}):\n"
            + _format_condition_guidance(condition_match, [])
        )
    if matched_docs:
        context_blocks.append(f"Relevant Hospital Doctors ({recommended_spec}):\n{format_doctors_summary(matched_docs)}")

    prompt = user_text
    if context_blocks:
        prompt = f"{'\n\n'.join(context_blocks)}\n\nPatient Question: {user_text}"
    if not wants_food_guidance:
        prompt += "\n\nInstruction: Do NOT provide food or diet suggestions unless the user explicitly asked about food or diet."

    gemini_result = generate_response(prompt, system_instruction=MEDIBOT_SYSTEM_PROMPT, history=history)
    sources = [{"page": c["page"], "heading": c["heading"], "score": c["score"]} for c in relevant_chunks]

    if gemini_result.used_gemini and gemini_result.text:
        return _finalize_reply(
            session_id,
            gemini_result.text,
            intent="condition_guidance" if condition_match else "ai_rag_answer",
            ai_powered=True,
            sources=sources,
            suggestions=["Book an appointment", "View Doctors Directory"],
        )

    # Smart local fallback when GEMINI_API_KEY is not configured.
    reply = _build_local_rag_reply(user_text, relevant_chunks, recommended_spec, matched_docs, condition_match)
    return _finalize_reply(
        session_id,
        reply,
        intent="condition_guidance" if condition_match else ("local_rag_answer" if reply != OUT_OF_SCOPE_REPLY else "out_of_scope"),
        ai_powered=False,
        sources=sources,
        suggestions=["Book an appointment", "Show all doctors", "Hospital visiting hours"],
    )


def _build_local_rag_reply(
    user_text: str,
    chunks: list[dict[str, Any]],
    recommended_spec: str | None,
    matched_docs: list[dict[str, Any]],
    condition_match: dict[str, Any] | None = None,
) -> str:
    if condition_match:
        return _format_condition_guidance(condition_match, matched_docs)

    parts: list[str] = []
    if recommended_spec and matched_docs:
        parts.append(
            f"Based on what you mentioned, our **{recommended_spec}** department can help. "
            f"Here are our available specialists:\n\n{format_doctors_summary(matched_docs)}"
        )

    if chunks:
        parts.append("**From MediCare General Hospital Guide:**")
        for chunk in chunks[:2]:
            parts.append(chunk["text"])

    if not parts:
        return OUT_OF_SCOPE_REPLY

    if recommended_spec:
        parts.append(
            "_Disclaimer: This is general guidance, not a medical diagnosis. "
            "Would you like to book an appointment with one of the specialists above?_"
        )

    return "\n\n".join(parts)


def _finalize_reply(
    session_id: str,
    reply: str,
    intent: str,
    emergency: bool = False,
    ai_powered: bool | None = None,
    sources: list[dict[str, Any]] | None = None,
    suggestions: list[str] | None = None,
    booking_state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    save_chat_message(session_id, "assistant", reply, intent=intent)
    return {
        "reply": reply,
        "intent": intent,
        "emergency": emergency,
        "ai_powered": is_gemini_configured() if ai_powered is None else ai_powered,
        "sources": sources or [],
        "suggestions": suggestions or [],
        "booking_state": booking_state,
    }
