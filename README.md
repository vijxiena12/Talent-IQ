# TalentIQ — AI-Powered Recruitment & Assessment Platform

[![Frontend](https://img.shields.io/badge/Frontend-React%20%2B%20TypeScript-61DAFB?style=for-the-badge&logo=react)](https://react.dev)
[![Backend](https://img.shields.io/badge/Backend-FastAPI%20%28Python%29-009688?style=for-the-badge&logo=fastapi)](https://fastapi.tiangolo.com/)
[![VectorDB](https://img.shields.io/badge/Vector%20Store-ChromaDB-red?style=for-the-badge&logo=databricks)](https://docs.trychroma.com/)
[![LocalLLM](https://img.shields.io/badge/Local%20AI-Ollama-white?style=for-the-badge&logo=ollama)](https://ollama.com/)
[![Computer Vision](https://img.shields.io/badge/Proctoring-YOLOv8%20%2B%20MediaPipe-FF2F2F?style=for-the-badge&logo=opencv)](https://opencv.org/)

TalentIQ is an end-to-end recruitment screening, technical assessment, and AI proctoring platform. It combines **semantic ATS matching** (SentenceTransformers + ChromaDB), a **5-agent local LLM pipeline** (via Ollama), **sandboxed Python/C++ code execution** (via Docker), and **webcam computer-vision proctoring** (YOLOv8n + MediaPipe Face & Pose Landmarkers).

---

## Core Capabilities

- **For Candidates:**
  - Upload resumes and compare them semantically against job descriptions with skill-match, keyword, experience, and formatting breakdowns.
  - Complete a guided 5-step proctored assessment: resume screening, setup, voice/text AI interview (Web Speech TTS/STT), technical MCQs + Monaco coding challenge (Python & C++), and a detailed evaluation report.
  - Review historical assessments and manage extracted profile details and account settings.
- **For Recruiters:**
  - Create and manage job openings (`POST/GET/PUT/DELETE /api/jobs`), bulk-upload candidate PDFs, and rank applicants by ATS compatibility.
  - Inspect candidate assessment results (MCQ, DSA, Interview, Technical Score, Integrity Score, behavioral metrics) and semantically search historical resumes stored in ChromaDB.

---

## Architecture Overview

```mermaid
graph LR
    Frontend["Frontend (React + TypeScript + Vite)"] <-->|"REST + Bearer JWT"| Backend["Backend (FastAPI — backend/app/)"]
    Backend --> SQLite[("SQLite (backend/data/app.db)")]
    Backend --> Chroma[("ChromaDB (backend/.chroma_db/)")]
    Backend --> Ollama["Local LLMs (Ollama)"]
    Backend --> Vision["Proctoring (YOLOv8n + MediaPipe)"]
    Backend --> Sandbox["Docker Sandbox (code-sandbox:latest)"]
```

See [docs/architecture.md](docs/architecture.md) for module responsibilities, agent orchestration, and concurrency/security details.

---

## Repository Structure

```text
TalentIQ/
├── frontend/                     # React + TypeScript + Vite client
│   ├── src/
│   │   ├── components/
│   │   │   ├── auth/             # Auth layout & illustrations
│   │   │   ├── hero/             # Landing page sections
│   │   │   ├── interview/        # Webcam proctoring stream (ProctorStream.tsx)
│   │   │   ├── layout/           # AppSidebar, SketchyDashboardLayout, ProtectedRoute
│   │   │   └── ui/               # Reusable UI primitives
│   │   ├── hooks/
│   │   ├── lib/                  # Axios API client & utilities
│   │   ├── pages/
│   │   │   ├── auth/             # Login & Signup
│   │   │   ├── candidate/        # IndividualDashboard, Profile, AssessmentSuite
│   │   │   ├── recruiter/        # RecruiterDashboard, JobOpenings, Resumes, Analytics, AIInsights, Screening
│   │   │   └── common/           # Dashboard router, Preview, Settings
│   │   └── legacy/               # Archived v1 JSX pages/components (unreferenced by TS app)
│   └── package.json
│
├── backend/                      # FastAPI server & AI pipelines
│   ├── app/
│   │   ├── main.py               # FastAPI app setup & router registration
│   │   ├── api/                  # auth, candidate, recruiter, interview routers
│   │   ├── agents/               # Agents 1–5 + in-process ChromaDB retrieval tools
│   │   ├── services/             # PDF extractor, embedder, scoped ChromaDB, JD extractor, session utils
│   │   ├── proctoring/           # YOLOv8n + MediaPipe face/pose detectors & BehaviorEngine
│   │   ├── sandbox/              # Docker code_executor & Python/C++ sandbox_runner
│   │   ├── db/                   # SQLAlchemy models, SQLite setup & scoring helpers
│   │   ├── schemas/              # Pydantic models
│   │   └── core/                 # Dependencies (per-session proctoring store) & logger
│   ├── scripts/                  # CLI screener, Streamlit demo, resume import & smoke scripts
│   ├── tests/                    # Unit & integration tests
│   ├── fastapi_app.py            # Root entrypoint shim (`uvicorn fastapi_app:app`)
│   ├── requirements.txt
│   └── run.bat
│
├── docker/                       # Sandbox container definition & Compose config
│   ├── Dockerfile.sandbox
│   ├── sandbox_entrypoint.sh
│   └── docker-compose.yml
│
├── docs/                         # Detailed project documentation
│   ├── architecture.md
│   ├── workflows.md
│   ├── setup.md
│   └── api-reference.md
│
├── .env.example                  # Environment variable template
└── .gitignore
```

---

## Quick Start

1. **Configure environment variables** (see [.env.example](.env.example) and [docs/setup.md](docs/setup.md)).
2. **Start the Backend (`http://127.0.0.1:8000`):**
   ```powershell
   cd backend
   .\venv\Scripts\Activate.ps1
   python fastapi_app.py
   ```
3. **Build the Docker code sandbox** (required for running candidate code submissions):
   ```bash
   docker build -t code-sandbox:latest -f docker/Dockerfile.sandbox .
   ```
4. **Start the Frontend (`http://localhost:5173`):**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

Demo accounts seeded automatically on backend startup:
- **Recruiter:** `recruiter@demo.ai` / `password123`
- **Candidate:** `candidate@demo.ai` / `password123`

---

## Documentation Index

- [Architecture & Module Guide](docs/architecture.md)
- [End-to-End Workflows & Scoring](docs/workflows.md)
- [Installation, Docker & Testing Guide](docs/setup.md)
- [REST & WebSocket API Reference](docs/api-reference.md)
