"""Appointment scheduling, validation, lookup, and cancellation logic."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from backend.doctor import get_doctor_availability
from database.database import (
    cancel_appointment as db_cancel_appointment,
    create_appointment as db_create_appointment,
    get_doctor_by_id,
    is_slot_booked,
    list_appointments as db_list_appointments,
)


def normalize_time_slot(raw_time: str, valid_slots: list[str]) -> str | None:
    """Match user-supplied time text against a doctor's valid slot labels."""
    cleaned = re.sub(r"\s+", " ", (raw_time or "").strip()).upper()
    if not cleaned:
        return None

    for slot in valid_slots:
        if slot.upper() == cleaned:
            return slot

    # Support 24-hour or shorthand inputs such as "9:00", "14:00", "9 AM", "2:00 PM".
    match = re.match(r"^(\d{1,2})(?::(\d{2}))?\s*(AM|PM)?$", cleaned)
    if not match:
        return None

    hour = int(match.group(1))
    minute = int(match.group(2) or "00")
    meridiem = match.group(3)

    if meridiem == "PM" and hour != 12:
        hour += 12
    elif meridiem == "AM" and hour == 12:
        hour = 0

    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None

    candidate_dt = datetime.strptime(f"{hour:02d}:{minute:02d}", "%H:%M")
    candidate_label = candidate_dt.strftime("%I:%M %p")
    for slot in valid_slots:
        if slot.upper() == candidate_label.upper():
            return slot
    return None


def book_appointment(
    patient_name: str,
    patient_phone: str,
    doctor_id: int,
    appointment_date: str,
    appointment_time: str,
    reason: str = "",
    patient_email: str = "",
) -> dict[str, Any]:
    """Validate inputs and create a confirmed hospital appointment."""
    name = (patient_name or "").strip()
    phone = (patient_phone or "").strip()
    date_str = (appointment_date or "").strip()

    if len(name) < 2:
        raise ValueError("Please provide the patient's full name.")
    if len(re.sub(r"\D", "", phone)) < 7:
        raise ValueError("Please provide a valid phone number (at least 7 digits).")

    doctor = get_doctor_by_id(int(doctor_id))
    if not doctor:
        raise ValueError("Selected doctor was not found.")

    try:
        parsed_date = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError("Appointment date must be in YYYY-MM-DD format.") from exc

    if parsed_date < date.today():
        raise ValueError("Appointment date cannot be in the past.")

    availability = get_doctor_availability(doctor["id"], date_str)
    if not availability["works_on_date"]:
        days = ", ".join(doctor["available_days"])
        raise ValueError(
            f"{doctor['name']} is available on {days}. "
            f"{date_str} ({availability['weekday']}) is not a clinic day for this doctor."
        )

    matched_slot = normalize_time_slot(appointment_time, doctor["available_slots"])
    if not matched_slot:
        slots = ", ".join(doctor["available_slots"])
        raise ValueError(f"Invalid time slot. Available clinic slots for {doctor['name']}: {slots}.")

    if is_slot_booked(doctor["id"], date_str, matched_slot):
        open_str = ", ".join(availability["open_slots"]) or "none remaining"
        raise ValueError(
            f"{matched_slot} on {date_str} is already booked for {doctor['name']}. "
            f"Open slots: {open_str}."
        )

    return db_create_appointment(
        patient_name=name,
        patient_phone=phone,
        patient_email=patient_email,
        doctor_id=doctor["id"],
        appointment_date=date_str,
        appointment_time=matched_slot,
        reason=reason,
    )


def find_appointments(booking_code: str | None = None, phone: str | None = None) -> list[dict[str, Any]]:
    """Retrieve appointments filtered by booking code or phone number."""
    return db_list_appointments(booking_code=booking_code, phone=phone)


def cancel_appointment_by_code(booking_code: str) -> dict[str, Any]:
    """Cancel an appointment given its booking code."""
    code = (booking_code or "").strip().upper()
    if not code:
        raise ValueError("Please provide a booking code (for example, MED-A1B2C3).")
    existing = db_list_appointments(booking_code=code)
    if not existing:
        raise ValueError(f"No appointment found with booking code {code}.")
    if existing[0]["status"] == "Cancelled":
        raise ValueError(f"Appointment {code} is already cancelled.")
    updated = db_cancel_appointment(code)
    if not updated:
        raise ValueError(f"Could not cancel appointment {code}.")
    return updated
