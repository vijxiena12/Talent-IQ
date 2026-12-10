# TalentIQ User & System Workflows

## 1. Candidate Workflows

### 1.1 Registration & Authentication
1. User registers via `POST /api/auth/register` (role `INDIVIDUAL` or `RECRUITER`) or logs in via `POST /api/auth/login`.
2. Backend returns `{ id, email, role, token }` (HS256 JWT valid for 30 days).
3. Frontend stores the user object in `localStorage` and attaches `Authorization: Bearer <token>` on every API call via `frontend/src/lib/api.ts`.
4. `ProtectedRoute.jsx` verifies cached sessions against `GET /api/auth/me` and redirects to `/login` on `401` or `404`.

### 1.2 Resume ATS Analysis (Candidate Dashboard)
1. Candidate uploads a resume PDF and pastes a job description on `IndividualDashboard.tsx`.
2. `POST /api/assessment/analyze` parses PDF text (`extractor.py`), indexes scoped chunks and skills into ChromaDB (`vector_store.py`), runs Agent 3 (`agent_3_validator.py`), computes `skillMatch`, `experience`, `keywords`, and `formatting` scores (`calculate_dynamic_scores`), and requests actionable tips from Ollama (`gemma3:4b`, falling back to heuristics).
3. Result is stored in SQLite (`resumes` table) and linked to the authenticated candidate's email.

### 1.3 Proctored AI Assessment Suite (`AssessmentSuite.tsx`)
```mermaid
sequenceDiagram
    participant C as Candidate Browser
    participant API as FastAPI Backend
    participant AI as Agents 1–5 + ChromaDB
    participant CV as YOLO + MediaPipe
    participant SB as Docker Sandbox

    C->>API: POST /api/screen (resume PDF + JD)
    API->>AI: Agent 3 -> Agent 2 -> Agent 1 -> Agent 4
    AI-->>C: session_id, resume_id, interview_questions, mcqs, dsa
    loop Every 2s during Interview & Test
        C->>API: POST /api/proctor (session_id, frame_b64)
        API->>CV: YOLODetector + FaceMonitor + PoseAnalyzer + BehaviorEngine
        CV-->>C: status, suspicion_score, alerts, behavior
    end
    C->>API: POST /api/code/execute (code, language, test_cases)
    API->>SB: docker run code-sandbox:latest
    SB-->>C: test_results, all_passed
    C->>API: POST /api/individual/submit-assessment
    API->>AI: Agent 5 evaluates interview_answers
    API-->>C: Authoritative scores (MCQ, DSA, Interview, Technical, Integrity)
    C->>API: GET /api/results/{session_id}
```

### 1.4 Scoring Rules
- **DSA Score:** Percentage of passed test cases (`0.0` if tests were not executed).
- **Interview Score:** `0–100` score from Agent 5 (or heuristic completeness/filler fallback).
- **Technical / Overall Score:** `0.35 * MCQ + 0.40 * DSA + 0.25 * Interview` (or `0.45 * MCQ + 0.55 * DSA` when no interview answers exist).
- **Integrity Score:** `max(0, 100 - suspicion_score)` derived authoritatively from `SessionLog` events; kept separate from `technical_score` in reports.

---

## 2. Recruiter Workflows

1. **Job Management (`backend/app/api/recruiter.py`):**
   - Create (`POST /api/jobs`), list owned (`GET /api/jobs`), update (`PUT /api/jobs/{job_id}`), and delete (`DELETE /api/jobs/{job_id}`) job descriptions. Ownership is enforced on every write/delete.
2. **Bulk Resume Screening:**
   - `POST /api/recruiter/upload-resumes` extracts each PDF inside its own isolated `vector_scope`, stores embeddings tagged with `jd_id` and `resume_id`, runs Agent 3 ATS matching, and persists scores in SQLite.
3. **Candidate Leaderboard & Search:**
   - `GET /api/recruiter/candidates/{jd_id}` returns candidates ordered by `ats_score` alongside any completed assessment scores (`mcq_score`, `dsa_score`, `interview_score`, `technical_score`, `integrity_score`, `behavior_summary`, `interview_feedback`).
   - `GET /api/recruiter/search-resumes` performs semantic search across historical candidate resume chunks scoped to the recruiter's owned jobs.
   - `GET /api/recruiter/resume/{resume_id}` and `/download` retrieve extracted text or the original PDF file.
