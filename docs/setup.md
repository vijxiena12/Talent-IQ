# TalentIQ Setup & Run Guide

## Prerequisites
- **Python:** 3.10+ (3.11 recommended)
- **Node.js:** 18+ and npm
- **Ollama:** Installed and running locally (`http://localhost:11434`) for LLM-generated questions, evaluations, and suggestions
- **Docker:** Required to execute candidate Python/C++ submissions inside the isolated `code-sandbox:latest` container

---

## 1. Environment Variables

Copy `.env.example` values as needed:
- **Backend:** Set `TALENTIQ_JWT_SECRET` in your shell before starting Uvicorn so JWTs remain valid across server restarts.
- **Frontend:** Verify `frontend/.env` sets `VITE_API_BASE="http://127.0.0.1:8000/api"`.

---

## 2. Backend Setup

```bash
cd backend
```

Create or activate the virtual environment:
```powershell
# Windows PowerShell
.\venv\Scripts\Activate.ps1
```
```bash
# macOS / Linux
source venv/bin/activate
```

Install dependencies:
```bash
pip install -r requirements.txt
```

Pull the Ollama models used by the AI agents (optional; agents fall back gracefully if Ollama is offline):
```bash
ollama pull gemma3:4b
ollama pull qwen2.5-coder:7b
```

Start the FastAPI backend (`http://127.0.0.1:8000`):
```bash
python fastapi_app.py
```
*(Or via Uvicorn directly: `uvicorn fastapi_app:app --host 0.0.0.0 --port 8000`.)*

On startup, `app/main.py` initializes `backend/data/app.db` and seeds two demo accounts:
- **Recruiter:** `recruiter@demo.ai` / `password123`
- **Candidate:** `candidate@demo.ai` / `password123`

---

## 3. Docker Code Sandbox Setup

Build the isolated Python/C++ sandbox image from the repository root:
```bash
docker compose -f docker/docker-compose.yml --profile buildonly build sandbox
```
Or directly:
```bash
docker build -t code-sandbox:latest -f docker/Dockerfile.sandbox .
```

---

## 4. Frontend Setup

```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173/` in your browser.

To run the production TypeScript + Vite build check:
```bash
npm --prefix frontend run build
```

---

## 5. Running Backend Verification Tests

From `backend/`:
```powershell
.\venv\Scripts\python.exe -c "import os, sys, unittest; os.environ['TALENTIQ_JWT_SECRET']='test-secret'; sys.path.insert(0, 'tests'); mods = ['test_chromadb_isolation', 'test_proctoring_isolation', 'test_assessment_scoring', 'test_auth_rbac', 'test_ai_fallbacks_and_sandbox']; suite = unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromName(m) for m in mods]); res = unittest.TextTestRunner(verbosity=2).run(suite); sys.exit(0 if res.wasSuccessful() else 1)"
```
*(Note: `backend/tests/test_auth.py` uses `pytest`, which is not listed in `requirements.txt` by default.)*
