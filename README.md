# AI DocMate — Voice-First AI Documentation & Public Service Assistant

**"Your voice. Your documents. Your next step."**

AI DocMate is a full-stack, voice-first AI documentation and public-service guidance assistant for India, supporting **English, Kannada (ಕನ್ನಡ), Hindi (हिन्दी), Tamil (தமிழ்), and Telugu (తెలుగు)** across both **Citizen** and **Government Staff** workflows.

---

## Architecture Overview

- **Frontend:** React + Vite + Tailwind CSS + React Router + Lucide React (`frontend/`)
- **Backend:** Python + FastAPI + Uvicorn + WebSockets + scikit-learn TF-IDF RAG (`backend/`)
- **Database & Security:** PostgreSQL + Row Level Security (`supabase/migrations/001_initial_schema.sql`) with automatic **Local Development / Demo Mode** (SQLite + private local vault) when Supabase credentials are not configured.
- **Voice Abstraction:** BHASHINI Dhruva Pipeline (ASR + TTS) with clearly labelled Browser Web Speech API / SpeechSynthesis fallback.

---

## Quick Start (Local Development)

### 1. Environment Configuration
Copy `.env.example` to `.env` in the project root (and optionally `frontend/.env`):
```bash
cp .env.example .env
```
> **Note:** AI DocMate runs out-of-the-box in **Local Development / Demo Mode** even if Supabase, BHASHINI, and Gemini/OpenAI keys are left blank.

### 2. Run the FastAPI Backend
```bash
cd backend
.venv/bin/uvicorn app.main:app --reload --port 8000
```
API docs will be available at `http://localhost:8000/docs`.

### 3. Run the React Frontend
```bash
cd frontend
npm run dev
```
Open `http://localhost:5173` in Chrome or Edge (recommended for Web Speech API).

### 4. Local Demo Accounts
When running in Local Development / Demo Mode, the following accounts are seeded automatically:
- **Citizen:** `citizen@docmate.in` / `DocMate@123`
- **Approved Staff:** `staff@docmate.in` / `StaffMate@123`
- **Pending Staff (tests approval gate):** `pending.staff@docmate.in` / `StaffMate@123`
- **Admin (approves staff):** `admin@docmate.in` / `AdminMate@123`

---

## Testing Instructions

### Backend Integration Tests
```bash
cd backend
.venv/bin/python -m pytest -v
```
Covers: health/mode endpoints, RBAC & staff approval gate, private document upload validation & owner-only access, multilingual voice conversation & missing-document recovery, checklist evaluation, Form Copilot confirmation, and case-based citizen consent.

### Frontend Production Build
```bash
cd frontend
npm run build
```

---

## Deployment Instructions

1. **Database (Supabase):**
   - Create a Supabase project and run `supabase/migrations/001_initial_schema.sql` in the SQL Editor.
   - Create a private storage bucket named `docmate-private-vault` (`public = false`).
   - Set `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, and `SUPABASE_JWT_SECRET` in your backend environment.
2. **Backend (Render / Railway / Cloud Run):**
   - Deploy `backend/` with start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - Configure `CORS_ORIGINS` to your deployed frontend origin.
3. **Frontend (Vercel / Netlify):**
   - Build command: `npm run build` (publish directory: `dist/`).
   - Set `VITE_API_BASE_URL` to your deployed FastAPI backend URL.

---

## Feature Readiness: Functional vs. Awaiting External Credentials

| Feature | Status | Notes |
|---|---|---|
| Citizen & Staff Auth, Roles, Staff Approval Gate | **Fully Functional** | Uses local SQLite + JWT in dev mode; ready for Supabase Auth + RLS via `001_initial_schema.sql`. |
| Private Document Vault (Upload, Preview, Delete, Masking) | **Fully Functional** | Enforces MIME/magic-byte checks, 10 MB limit, owner-only access, and Aadhaar/PAN/Passport masking. |
| PDF Text Extraction | **Fully Functional** | Uses `pypdf` for embedded-text PDFs; detects encrypted/scanned PDFs honestly. |
| Image OCR | **Awaiting External Tool/Key** | Uses `pytesseract` if `tesseract` is installed locally, or `GEMINI_API_KEY` Vision; otherwise flags `needs_manual_review` for user entry. |
| Voice-First Multilingual Assistant (5 Languages) | **Functional with Fallback** | Real-time WebSocket + REST pipeline; uses BHASHINI ASR/TTS when `BHASHINI_*` keys are set, and Browser Web Speech API fallback otherwise. |
| Passport Seva Knowledge Base & Grounded RAG | **Fully Functional** | Verified `passportindia.gov.in` rules, TF-IDF retrieval, citations; upgrades to Gemini/OpenAI generation when `GEMINI_API_KEY` or `OPENAI_API_KEY` is set. |
| Document Intelligence & Missing-Doc Recovery | **Fully Functional** | Evaluates Fresh, Re-issue, Tatkaal, Minor rules and surfaces official alternatives. |
| Form Copilot Simulator & 8-Step Progress Tracker | **Fully Functional** | Pre-fills from confirmed vault fields, explains legal terms, generates Readiness Report (never auto-submits). |
| Staff Console & Case-Based Consent | **Fully Functional** | Requires admin approval + explicit citizen consent grant before viewing citizen cases; supports printable reports & escalation. |
