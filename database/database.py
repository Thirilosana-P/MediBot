"""SQLite database connection, schema initialization, and CRUD helpers for MediBot."""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = Path(os.getenv("MEDIBOT_DB_PATH", str(BASE_DIR / "database" / "medibot.db")))

SEED_DOCTORS: list[dict[str, Any]] = [
    {
        "name": "Dr. Ananya Sharma",
        "specialty": "Cardiology",
        "department": "Heart & Vascular Institute",
        "qualification": "MD, DM (Cardiology)",
        "experience_years": 14,
        "available_days": ["Mon", "Tue", "Thu", "Fri"],
        "available_slots": ["09:00 AM", "10:00 AM", "11:00 AM", "02:00 PM", "03:00 PM"],
        "consultation_fee": 120,
        "room_number": "204-A",
        "bio": "Interventional cardiologist specializing in hypertension, preventive heart care, and echocardiography.",
    },
    {
        "name": "Dr. Marcus Vance",
        "specialty": "General Medicine",
        "department": "Internal Medicine",
        "qualification": "MBBS, MD (Internal Medicine)",
        "experience_years": 11,
        "available_days": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
        "available_slots": ["09:00 AM", "09:30 AM", "10:30 AM", "11:30 AM", "02:30 PM", "04:00 PM"],
        "consultation_fee": 75,
        "room_number": "102-B",
        "bio": "Primary care physician focused on acute fever, diabetes management, thyroid disorders, and preventive checkups.",
    },
    {
        "name": "Dr. Priya Nair",
        "specialty": "Pediatrics",
        "department": "Child & Adolescent Care",
        "qualification": "MD (Pediatrics), DCH",
        "experience_years": 10,
        "available_days": ["Mon", "Wed", "Thu", "Sat"],
        "available_slots": ["09:30 AM", "10:30 AM", "11:30 AM", "03:00 PM", "04:30 PM"],
        "consultation_fee": 85,
        "room_number": "115-A",
        "bio": "Pediatrician dedicated to childhood vaccinations, nutrition, respiratory infections, and developmental milestones.",
    },
    {
        "name": "Dr. Daniel Kim",
        "specialty": "Orthopedics",
        "department": "Bone & Joint Center",
        "qualification": "MS (Orthopedics), Fellowship in Sports Medicine",
        "experience_years": 13,
        "available_days": ["Tue", "Wed", "Fri", "Sat"],
        "available_slots": ["10:00 AM", "11:00 AM", "01:30 PM", "03:00 PM", "04:00 PM"],
        "consultation_fee": 110,
        "room_number": "308-C",
        "bio": "Orthopedic specialist treating sports injuries, joint pain, arthritis, and fracture rehabilitation.",
    },
    {
        "name": "Dr. Elena Rostova",
        "specialty": "Neurology",
        "department": "Neurosciences Center",
        "qualification": "MD, DM (Neurology)",
        "experience_years": 15,
        "available_days": ["Mon", "Wed", "Fri"],
        "available_slots": ["09:00 AM", "10:30 AM", "02:00 PM", "03:30 PM"],
        "consultation_fee": 135,
        "room_number": "401-A",
        "bio": "Neurologist experienced in migraine management, epilepsy, neuropathy, and stroke follow-up care.",
    },
    {
        "name": "Dr. Sofia Alverez",
        "specialty": "Dermatology",
        "department": "Skin & Allergy Clinic",
        "qualification": "MD (Dermatology)",
        "experience_years": 8,
        "available_days": ["Tue", "Thu", "Fri", "Sat"],
        "available_slots": ["09:30 AM", "11:00 AM", "02:00 PM", "03:30 PM", "05:00 PM"],
        "consultation_fee": 90,
        "room_number": "210-B",
        "bio": "Clinical dermatologist treating eczema, acne, skin allergies, and dermatologic screenings.",
    },
    {
        "name": "Dr. Arjun Mehta",
        "specialty": "ENT",
        "department": "Ear, Nose & Throat",
        "qualification": "MS (ENT)",
        "experience_years": 9,
        "available_days": ["Mon", "Tue", "Thu", "Sat"],
        "available_slots": ["10:00 AM", "11:30 AM", "02:30 PM", "04:00 PM"],
        "consultation_fee": 95,
        "room_number": "218-A",
        "bio": "ENT specialist managing sinusitis, hearing evaluations, tonsillitis, and sleep-related airway issues.",
    },
    {
        "name": "Dr. Claire Bennett",
        "specialty": "Gynecology",
        "department": "Women's Health Center",
        "qualification": "MD (OB-GYN)",
        "experience_years": 12,
        "available_days": ["Mon", "Wed", "Thu", "Fri"],
        "available_slots": ["09:00 AM", "10:30 AM", "01:30 PM", "03:00 PM"],
        "consultation_fee": 115,
        "room_number": "312-A",
        "bio": "Obstetrician and gynecologist providing prenatal care, wellness exams, and hormonal health support.",
    },
]


@contextmanager
def get_connection(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with row access by column name."""
    target_path = Path(db_path) if db_path else DEFAULT_DB_PATH
    target_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | str | None = None) -> None:
    """Create database tables if missing and seed initial doctor records."""
    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS doctors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                specialty TEXT NOT NULL,
                department TEXT NOT NULL,
                qualification TEXT NOT NULL,
                experience_years INTEGER NOT NULL,
                available_days TEXT NOT NULL,
                available_slots TEXT NOT NULL,
                consultation_fee INTEGER NOT NULL,
                room_number TEXT NOT NULL,
                bio TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS appointments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                booking_code TEXT NOT NULL UNIQUE,
                patient_name TEXT NOT NULL,
                patient_phone TEXT NOT NULL,
                patient_email TEXT DEFAULT '',
                doctor_id INTEGER NOT NULL,
                appointment_date TEXT NOT NULL,
                appointment_time TEXT NOT NULL,
                reason TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'Confirmed',
                created_at TEXT NOT NULL,
                FOREIGN KEY (doctor_id) REFERENCES doctors(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS chat_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                message TEXT NOT NULL,
                intent TEXT DEFAULT 'general',
                created_at TEXT NOT NULL
            );
            """
        )

    seed_doctors(db_path)


def seed_doctors(db_path: Path | str | None = None) -> None:
    """Insert default doctors when the doctors table is empty."""
    with get_connection(db_path) as conn:
        count = conn.execute("SELECT COUNT(*) FROM doctors").fetchone()[0]
        if count > 0:
            return
        for doc in SEED_DOCTORS:
            conn.execute(
                """
                INSERT INTO doctors (
                    name, specialty, department, qualification, experience_years,
                    available_days, available_slots, consultation_fee, room_number, bio
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc["name"],
                    doc["specialty"],
                    doc["department"],
                    doc["qualification"],
                    doc["experience_years"],
                    json.dumps(doc["available_days"]),
                    json.dumps(doc["available_slots"]),
                    doc["consultation_fee"],
                    doc["room_number"],
                    doc["bio"],
                ),
            )


def _row_to_doctor(row: sqlite3.Row) -> dict[str, Any]:
    """Convert a SQLite doctor row into a plain dictionary."""
    data = dict(row)
    data["available_days"] = json.loads(data["available_days"])
    data["available_slots"] = json.loads(data["available_slots"])
    return data


def list_doctors(
    specialty: str | None = None,
    query: str | None = None,
    db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """List doctors optionally filtered by specialty or search query."""
    init_db(db_path)
    sql = "SELECT * FROM doctors WHERE 1=1"
    params: list[Any] = []

    if specialty and specialty.lower() != "all":
        sql += " AND LOWER(specialty) = LOWER(?)"
        params.append(specialty.strip())

    if query:
        like = f"%{query.strip().lower()}%"
        sql += (
            " AND (LOWER(name) LIKE ? OR LOWER(specialty) LIKE ? "
            "OR LOWER(department) LIKE ? OR LOWER(bio) LIKE ?)"
        )
        params.extend([like, like, like, like])

    sql += " ORDER BY specialty, name"
    with get_connection(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_row_to_doctor(row) for row in rows]


def get_doctor_by_id(doctor_id: int, db_path: Path | str | None = None) -> dict[str, Any] | None:
    """Fetch a single doctor by numeric ID."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM doctors WHERE id = ?", (doctor_id,)).fetchone()
    return _row_to_doctor(row) if row else None


def is_slot_booked(
    doctor_id: int,
    appointment_date: str,
    appointment_time: str,
    db_path: Path | str | None = None,
) -> bool:
    """Return True if an active (non-cancelled) appointment holds the given slot."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT 1 FROM appointments
            WHERE doctor_id = ? AND appointment_date = ? AND appointment_time = ?
              AND status != 'Cancelled'
            LIMIT 1
            """,
            (doctor_id, appointment_date, appointment_time),
        ).fetchone()
    return row is not None


def get_booked_slots(
    doctor_id: int,
    appointment_date: str,
    db_path: Path | str | None = None,
) -> set[str]:
    """Return all booked slot strings for a doctor on a given date."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT appointment_time FROM appointments
            WHERE doctor_id = ? AND appointment_date = ? AND status != 'Cancelled'
            """,
            (doctor_id, appointment_date),
        ).fetchall()
    return {row["appointment_time"] for row in rows}


def create_appointment(
    patient_name: str,
    patient_phone: str,
    doctor_id: int,
    appointment_date: str,
    appointment_time: str,
    reason: str = "",
    patient_email: str = "",
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Insert a new confirmed appointment and return the joined record."""
    init_db(db_path)
    booking_code = f"MED-{uuid.uuid4().hex[:6].upper()}"
    created_at = datetime.utcnow().isoformat(timespec="seconds") + "Z"

    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO appointments (
                booking_code, patient_name, patient_phone, patient_email,
                doctor_id, appointment_date, appointment_time, reason, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Confirmed', ?)
            """,
            (
                booking_code,
                patient_name.strip(),
                patient_phone.strip(),
                patient_email.strip(),
                doctor_id,
                appointment_date.strip(),
                appointment_time.strip(),
                reason.strip(),
                created_at,
            ),
        )
        appt_id = cursor.lastrowid
        row = conn.execute(
            """
            SELECT a.*, d.name AS doctor_name, d.specialty AS doctor_specialty,
                   d.room_number AS room_number, d.consultation_fee AS consultation_fee
            FROM appointments a
            JOIN doctors d ON d.id = a.doctor_id
            WHERE a.id = ?
            """,
            (appt_id,),
        ).fetchone()
    return dict(row)


def list_appointments(
    booking_code: str | None = None,
    phone: str | None = None,
    db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """List appointments, optionally filtered by booking code or phone number."""
    init_db(db_path)
    sql = """
        SELECT a.*, d.name AS doctor_name, d.specialty AS doctor_specialty,
               d.room_number AS room_number, d.consultation_fee AS consultation_fee
        FROM appointments a
        JOIN doctors d ON d.id = a.doctor_id
        WHERE 1=1
    """
    params: list[Any] = []
    if booking_code:
        sql += " AND UPPER(a.booking_code) = UPPER(?)"
        params.append(booking_code.strip())
    if phone:
        sql += " AND a.patient_phone LIKE ?"
        params.append(f"%{phone.strip()}%")
    sql += " ORDER BY a.appointment_date DESC, a.id DESC"

    with get_connection(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(row) for row in rows]


def cancel_appointment(booking_code: str, db_path: Path | str | None = None) -> dict[str, Any] | None:
    """Mark an appointment as Cancelled by booking code and return the updated row."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE appointments SET status = 'Cancelled' WHERE UPPER(booking_code) = UPPER(?)",
            (booking_code.strip(),),
        )
        row = conn.execute(
            """
            SELECT a.*, d.name AS doctor_name, d.specialty AS doctor_specialty,
                   d.room_number AS room_number, d.consultation_fee AS consultation_fee
            FROM appointments a
            JOIN doctors d ON d.id = a.doctor_id
            WHERE UPPER(a.booking_code) = UPPER(?)
            """,
            (booking_code.strip(),),
        ).fetchone()
    return dict(row) if row else None


def save_chat_message(
    session_id: str,
    role: str,
    message: str,
    intent: str = "general",
    db_path: Path | str | None = None,
) -> None:
    """Persist a single chat message to chat_history."""
    init_db(db_path)
    created_at = datetime.utcnow().isoformat(timespec="seconds") + "Z"
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO chat_history (session_id, role, message, intent, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (session_id, role, message, intent, created_at),
        )


def get_chat_history(
    session_id: str,
    limit: int = 20,
    db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Retrieve the most recent messages for a chat session in chronological order."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT role, message, intent, created_at
            FROM chat_history
            WHERE session_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (session_id, limit),
        ).fetchall()
    return [dict(row) for row in reversed(rows)]
