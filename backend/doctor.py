"""Doctor directory, specialty matching, and slot availability logic."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from database.database import get_booked_slots, get_doctor_by_id, list_doctors

SYMPTOM_TO_SPECIALTY: dict[str, str] = {
    "heart": "Cardiology",
    "chest": "Cardiology",
    "palpitation": "Cardiology",
    "blood pressure": "Cardiology",
    "bp": "Cardiology",
    "hypertension": "Cardiology",
    "cardiolog": "Cardiology",
    "fever": "General Medicine",
    "cold": "General Medicine",
    "flu": "General Medicine",
    "cough": "General Medicine",
    "diabetes": "General Medicine",
    "sugar": "General Medicine",
    "thyroid": "General Medicine",
    "anemia": "General Medicine",
    "anaemia": "General Medicine",
    "kidney": "General Medicine",
    "acidity": "General Medicine",
    "gastritis": "General Medicine",
    "cholesterol": "Cardiology",
    "general": "General Medicine",
    "child": "Pediatrics",
    "kid": "Pediatrics",
    "baby": "Pediatrics",
    "infant": "Pediatrics",
    "pediatric": "Pediatrics",
    "bone": "Orthopedics",
    "joint": "Orthopedics",
    "knee": "Orthopedics",
    "back pain": "Orthopedics",
    "fracture": "Orthopedics",
    "sprain": "Orthopedics",
    "orthoped": "Orthopedics",
    "headache": "Neurology",
    "migraine": "Neurology",
    "nerve": "Neurology",
    "dizzy": "Neurology",
    "seizure": "Neurology",
    "neurolog": "Neurology",
    "skin": "Dermatology",
    "rash": "Dermatology",
    "acne": "Dermatology",
    "eczema": "Dermatology",
    "allergy": "Dermatology",
    "dermatolog": "Dermatology",
    "ear": "ENT",
    "nose": "ENT",
    "throat": "ENT",
    "sinus": "ENT",
    "tonsil": "ENT",
    "hearing": "ENT",
    "ent": "ENT",
    "pregnan": "Gynecology",
    "women": "Gynecology",
    "gynec": "Gynecology",
    "period": "Gynecology",
    "prenatal": "Gynecology",
}


def get_all_doctors(specialty: str | None = None, query: str | None = None) -> list[dict[str, Any]]:
    """Return doctors filtered by specialty and/or search query."""
    return list_doctors(specialty=specialty, query=query)


def get_specialties() -> list[str]:
    """Return sorted unique specialties available in the hospital."""
    doctors = list_doctors()
    return sorted({doc["specialty"] for doc in doctors})


def find_doctor(doctor_id: int | None = None, name_or_query: str | None = None) -> dict[str, Any] | None:
    """Locate a single doctor by ID or partial name match."""
    if doctor_id is not None:
        return get_doctor_by_id(doctor_id)
    if name_or_query:
        needle = name_or_query.strip().lower()
        for doc in list_doctors():
            if needle in doc["name"].lower() or needle in doc["specialty"].lower():
                return doc
    return None


def recommend_specialty(text: str) -> str | None:
    """Infer the best matching medical specialty from a symptom or query string."""
    lower = (text or "").lower()
    for keyword, specialty in SYMPTOM_TO_SPECIALTY.items():
        if re.search(rf"\b{re.escape(keyword)}", lower):
            return specialty
    return None


def get_doctor_availability(doctor_id: int, date_str: str) -> dict[str, Any]:
    """Return open and booked time slots for a doctor on a given YYYY-MM-DD date."""
    doctor = get_doctor_by_id(doctor_id)
    if not doctor:
        raise ValueError(f"Doctor with ID {doctor_id} was not found.")

    try:
        parsed_date = datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError("Invalid date format. Please use YYYY-MM-DD.") from exc

    weekday_abbr = parsed_date.strftime("%a")
    is_available_day = weekday_abbr in doctor["available_days"]
    booked = get_booked_slots(doctor_id, date_str.strip())

    all_slots = doctor["available_slots"]
    open_slots = [slot for slot in all_slots if slot not in booked] if is_available_day else []

    return {
        "doctor_id": doctor["id"],
        "doctor_name": doctor["name"],
        "specialty": doctor["specialty"],
        "date": date_str.strip(),
        "weekday": weekday_abbr,
        "available_days": doctor["available_days"],
        "works_on_date": is_available_day,
        "open_slots": open_slots,
        "booked_slots": sorted(booked),
    }


def format_doctors_summary(doctors: list[dict[str, Any]]) -> str:
    """Format a list of doctor dictionaries as clean Markdown bullet points."""
    if not doctors:
        return "No matching doctors were found at this time."
    lines = []
    for doc in doctors:
        days = ", ".join(doc["available_days"])
        lines.append(
            f"- **{doc['name']}** ({doc['specialty']} — {doc['qualification']}, "
            f"{doc['experience_years']} yrs exp.) | Days: {days} | Fee: ${doc['consultation_fee']} | Room {doc['room_number']}"
        )
    return "\n".join(lines)
