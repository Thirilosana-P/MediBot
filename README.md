# MediBot – AI Hospital Assistant

MediBot is a full-stack AI hospital assistant for **MediCare General Hospital**, combining conversational triage & appointment scheduling, a ChromaDB RAG pipeline over hospital PDF documentation, a doctor directory, SQLite persistence, and a plain-English lab report explainer.

## Project Structure

```text
MediBot/
├── frontend/
│   ├── index.html       # Single-page UI (Chat, Doctors, Appointments, Lab Report Explainer)
│   ├── style.css        # Responsive medical UI theme
│   └── script.js        # Frontend state, API calls, Markdown rendering
├── backend/
│   ├── app.py           # Flask server & REST API endpoints
│   ├── chatbot.py       # Emergency triage, multi-turn booking, RAG + Gemini chat router
│   ├── appointment.py   # Appointment validation, booking, lookup, and cancellation
│   └── doctor.py        # Doctor search, symptom-to-specialty matching, slot availability
├── ai/
│   ├── gemini.py        # Gemini API integration (works with Local Smart Mode if key is unset)
│   ├── rag.py           # PyMuPDF/pypdf + ChromaDB vector index over hospital_info.pdf
│   └── report.py        # Biomarker parser + patient-friendly lab report explainer
├── database/
│   └── database.py      # SQLite schema initialization, doctor seeding, CRUD helpers
├── data/
│   └── hospital_info.pdf # Hospital visiting hours, departments, lab/pharmacy, insurance info
├── .env                 # GEMINI_API_KEY configuration
└── requirements.txt
```

## Setup & Running

1. Install dependencies (if needed):
   ```bash
   pip install -r requirements.txt
   ```
2. Optional — add your Gemini API key in `.env`:
   ```env
   GEMINI_API_KEY=your_actual_gemini_api_key
   ```
   *(If `GEMINI_API_KEY` is left blank, MediBot automatically runs in **Local Smart Mode** using ChromaDB RAG, SQLite doctor/appointment data, and rule-based lab parsing.)*
3. Start the server from inside `MediBot/`:
   ```bash
   python backend/app.py
   ```
4. Open `http://127.0.0.1:5000` in your browser.

## Key API Endpoints

- `GET /api/health` — Backend, Gemini, and ChromaDB RAG status
- `POST /api/chat` — Send a chat message (`{"message": "...", "session_id": "..."}`)
- `GET /api/chat/history` — Fetch conversation history for a session
- `GET /api/doctors` — List/filter doctors (`?specialty=...&q=...`)
- `GET /api/doctors/<id>/slots?date=YYYY-MM-DD` — Check open clinic slots
- `GET /api/appointments` / `POST /api/appointments` / `PATCH /api/appointments/<code>/cancel`
- `POST /api/report/analyze` — Analyze uploaded PDF/TXT lab report or pasted report text
