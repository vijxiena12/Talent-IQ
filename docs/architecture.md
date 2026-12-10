# TalentIQ System Architecture

## 1. High-Level Overview

TalentIQ is split into a **React + TypeScript** single-page client (`frontend/`) and a modular **FastAPI** backend (`backend/`) backed by **SQLite**, **ChromaDB**, **local Ollama LLMs**, **server-side computer vision proctoring**, and an **isolated Docker code sandbox**.

```mermaid
graph LR
    subgraph Client ["Frontend (frontend/) — React + TypeScript + Vite"]
        UI["Auth, Candidate & Recruiter UI"]
        Cam["Webcam Capture (ProctorStream.tsx)"]
        Editor["Monaco Code Editor"]
    end

    subgraph API ["Backend (backend/app/) — FastAPI + Uvicorn"]
        Routers["API Routers (app/api/)"]
        DB["SQLite + SQLAlchemy (app/db/)"]
        Agents["5-Agent AI Pipeline (app/agents/)"]
        ATS["Semantic ATS & Extractors (app/services/)"]
        Proctor["YOLOv8 + MediaPipe Engine (app/proctoring/)"]
        Sandbox["Docker Sandbox Runner (app/sandbox/)"]
    end

    subgraph Storage ["Local Persistence & Models"]
        SQLite[("backend/data/app.db")]
        Chroma[("backend/.chroma_db/")]
        Ollama["Ollama (localhost:11434)"]
        Docker["Docker (code-sandbox:latest)"]
    end

    UI <-->|"REST + Bearer JWT"| Routers
    Cam -->|"Base64 JPEG every 2s"| Routers
    Editor -->|"Code + Test Cases"| Routers
    Routers --> DB --> SQLite
    Routers --> ATS --> Chroma
    Routers --> Agents --> Ollama
    Agents --> Chroma
    Routers --> Proctor
    Routers --> Sandbox --> Docker
```

---

## 2. Backend Module Layout (`backend/app/`)

| Package | Responsibility | Key Files |
| :--- | :--- | :--- |
| `app/main.py` | FastAPI app initialization, CORS, router mounting, demo account seeding | `main.py` (re-exported by `backend/fastapi_app.py`) |
| `app/api/` | REST & WebSocket endpoints with JWT & RBAC enforcement | `auth.py`, `candidate.py`, `recruiter.py`, `interview.py` |
| `app/agents/` | Multi-agent orchestration & in-process ChromaDB retrieval tools | `agent_1_interviewer.py` … `agent_5_interview_evaluator.py`, `mcp_tools.py` |
| `app/services/` | PDF extraction, SentenceTransformer embeddings, scoped ChromaDB, JD skill parsing, session helpers | `extractor.py`, `embedder.py`, `vector_store.py`, `jd_extractor.py`, `api_utils.py` |
| `app/proctoring/` | Computer vision detectors & behavioral rule engine | `detection/{yolo,mediapipe_utils,pose_analyzer,model_downloader}.py`, `logic/rules.py` |
| `app/sandbox/` | Isolated Docker execution wrapper & Python/C++ test harnesses | `code_executor.py`, `sandbox_runner.py` |
| `app/db/` | SQLAlchemy ORM models (`User`, `JobDescription`, `Resume`, `Assessment`, `IntegrityLog`, `SessionLog`) & scoring helpers | `database.py` |
| `app/schemas/` | Pydantic data contracts (`ATSResult`, `EvaluationResult`, `InterviewQuestions`, `AssessmentData`) | `models.py` |
| `app/core/` | Thread-safe ML model loader, per-session `BehaviorEngine` store, logging | `dependencies.py`, `logger.py` |

---

## 3. AI Multi-Agent Pipeline

1. **Agent 3 (`agent_3_validator.py`) — Semantic ATS Validator:** Compares cleaned JD requirements against resume skills using normalized abbreviations, concept mapping, `all-MiniLM-L6-v2` embeddings, and CrossEncoder (`cross-encoder/ms-marco-MiniLM-L-6-v2`) fallback.
2. **Agent 2 (`agent_2_evaluator.py`) — Qualitative Evaluator:** Retrieves relevant resume chunks via `mcp_tools.query_resume` and asks Ollama for qualitative strengths, gaps, probe topics, and overall fit (`strong` / `moderate` / `weak`). Falls back to ATS-derived feedback if Ollama is offline or returns invalid JSON.
3. **Agent 1 (`agent_1_interviewer.py`) — Interview Question Generator:** Produces technical, behavioral, and scenario-based questions grounded in matched/missing skills and Agent 2's gap evaluation.
4. **Agent 4 (`agent_4_assessor.py`) — Assessment Generator:** Generates 3 MCQs and 1 DSA coding problem (Python + C++ templates and test cases). Falls back to a clearly labeled static fallback assessment (`is_fallback=True`) if Ollama is unavailable.
5. **Agent 5 (`agent_5_interview_evaluator.py`) — Interview Evaluator:** Scores interview answers (`interview_score`), evaluates technical accuracy and vocal confidence, and computes filler-word statistics (`um`, `ah`, `uh`, `like`, `you know`, `actually`, `basically`).

---

## 4. Concurrency & Security Design (Phase 1)

- **ChromaDB Isolation:** Every screening, analysis, job application, or bulk resume upload runs inside a `ContextVar`-backed `vector_scope` tagging vectors with `scope_id`, `session_id`, `resume_id`, and `jd_id`. No global collection wipes occur during API requests, and recruiters can query across historical resumes with `search_historical_resumes`.
- **Proctoring Isolation:** Heavy ML models (`YOLODetector`, `FaceMonitor`, `PoseAnalyzer`) are shared read-only singletons behind a thread lock, while `BehaviorEngine` state, pose motion history, and frame locks are scoped per `session_id` with 4-hour TTL cleanup.
- **Authentication & RBAC:** HS256 JWTs require `exp` validation, keys are read from `TALENTIQ_JWT_SECRET` / `JWT_SECRET`, endpoints derive user identity strictly from verified JWT claims, and recruiter routes verify both `"RECRUITER"` role and job ownership.
- **Code Execution Isolation:** Candidate Python and C++ submissions execute only inside `code-sandbox:latest` (`--network=none`, `--read-only`, `--cap-drop=ALL`, `--security-opt=no-new-privileges`, `--memory=256m`, `--cpus=1`, `--pids-limit=64`), never via unsandboxed host `exec()`.

---

## 5. Frontend Structure (`frontend/src/`)

- `pages/auth/` — `Login.tsx`, `Signup.tsx`
- `pages/candidate/` — `IndividualDashboard.tsx`, `Profile.tsx`, `AssessmentSuite.tsx`
- `pages/recruiter/` — `RecruiterDashboard.tsx`, `JobOpenings.tsx`, `Resumes.tsx`, `Analytics.tsx`, `AIInsights.tsx`, `Screening.tsx`
- `pages/common/` — `Dashboard.tsx`, `Preview.tsx`, `Settings.tsx`
- `components/layout/` — `AppSidebar`, `SketchyDashboardLayout`, `SketchyCard`, `sidebar`, `ProtectedRoute`
- `components/{auth,hero,interview,ui}/` — Domain and reusable UI primitives
- `lib/api.ts` — Axios client with automatic `Authorization: Bearer` header injection and `401`/`404` session cleanup
- `legacy/` — Archived v1 `.jsx` pages/components and old `vite.config.js` (unreferenced by the active TypeScript app)
