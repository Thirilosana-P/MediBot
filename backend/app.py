"""Flask web server and REST API for MediBot."""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Ensure project root (MediBot/) is importable whether run via `python backend/app.py` or `python -m backend.app`.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory

from ai.gemini import get_active_model_name, is_gemini_configured
from ai.rag import get_rag
from ai.report import explain_medical_report, extract_text_from_upload
from backend.appointment import book_appointment, cancel_appointment_by_code, find_appointments
from backend.chatbot import handle_chat_message
from backend.doctor import get_all_doctors, get_doctor_availability, get_specialties
from database.database import get_chat_history, init_db

load_dotenv(PROJECT_ROOT / ".env")

FRONTEND_DIR = PROJECT_ROOT / "frontend"


def create_app() -> Flask:
    """Create and configure the Flask application."""
    app = Flask(__name__, static_folder=str(FRONTEND_DIR), static_url_path="")
    app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB max report upload

    # Initialize SQLite schema & seed doctors on startup.
    init_db()

    @app.get("/")
    def index():
        return send_from_directory(FRONTEND_DIR, "index.html")

    @app.get("/api/health")
    def health():
        rag_stats = get_rag().stats()
        return jsonify(
            {
                "status": "ok",
                "hospital": "MediCare General Hospital",
                "gemini_configured": is_gemini_configured(),
                "gemini_model": get_active_model_name(),
                "rag": rag_stats,
                "doctor_count": len(get_all_doctors()),
            }
        )

    @app.post("/api/chat")
    def chat():
        payload = request.get_json(silent=True) or {}
        message = payload.get("message", "")
        session_id = str(payload.get("session_id") or "default").strip() or "default"
        try:
            result = handle_chat_message(message, session_id=session_id)
            return jsonify(result)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        except Exception as exc:
            return jsonify({"error": f"Unable to process message: {exc}"}), 500

    @app.get("/api/chat/history")
    def chat_history():
        session_id = request.args.get("session_id", "default").strip() or "default"
        limit = min(int(request.args.get("limit", 30)), 100)
        return jsonify({"session_id": session_id, "messages": get_chat_history(session_id, limit=limit)})

    @app.get("/api/doctors")
    def doctors():
        specialty = request.args.get("specialty")
        query = request.args.get("q")
        return jsonify(
            {
                "specialties": get_specialties(),
                "doctors": get_all_doctors(specialty=specialty, query=query),
            }
        )

    @app.get("/api/doctors/<int:doctor_id>/slots")
    def doctor_slots(doctor_id: int):
        date_str = request.args.get("date", "")
        if not date_str:
            return jsonify({"error": "Query parameter 'date' (YYYY-MM-DD) is required."}), 400
        try:
            return jsonify(get_doctor_availability(doctor_id, date_str))
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    @app.get("/api/appointments")
    def list_appointments_route():
        booking_code = request.args.get("booking_code")
        phone = request.args.get("phone")
        return jsonify({"appointments": find_appointments(booking_code=booking_code, phone=phone)})

    @app.post("/api/appointments")
    def create_appointment_route():
        payload = request.get_json(silent=True) or {}
        try:
            created = book_appointment(
                patient_name=payload.get("patient_name", ""),
                patient_phone=payload.get("patient_phone", ""),
                patient_email=payload.get("patient_email", ""),
                doctor_id=int(payload.get("doctor_id", 0)),
                appointment_date=payload.get("appointment_date", ""),
                appointment_time=payload.get("appointment_time", ""),
                reason=payload.get("reason", ""),
            )
            return jsonify({"appointment": created}), 201
        except (TypeError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 400

    @app.patch("/api/appointments/<booking_code>/cancel")
    def cancel_appointment_route(booking_code: str):
        try:
            cancelled = cancel_appointment_by_code(booking_code)
            return jsonify({"appointment": cancelled})
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 404

    @app.post("/api/report/analyze")
    def analyze_report_route():
        try:
            if request.content_type and "multipart/form-data" in request.content_type:
                uploaded = request.files.get("file")
                report_text = request.form.get("report_text", "").strip()
                if uploaded and uploaded.filename:
                    extracted = extract_text_from_upload(uploaded.filename, uploaded.read())
                    report_text = f"{extracted}\n\n{report_text}".strip()
            else:
                payload = request.get_json(silent=True) or {}
                report_text = str(payload.get("report_text", "")).strip()

            result = explain_medical_report(report_text)
            return jsonify(result)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        except Exception as exc:
            return jsonify({"error": f"Report analysis failed: {exc}"}), 500

    return app


app = create_app()

if __name__ == "__main__":
    host = os.getenv("MEDIBOT_HOST", "127.0.0.1")
    port = int(os.getenv("MEDIBOT_PORT", "5000"))
    debug = os.getenv("MEDIBOT_DEBUG", "false").lower() == "true"
    app.run(host=host, port=port, debug=debug)
