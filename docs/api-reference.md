# TalentIQ API Reference

Base URL: `http://127.0.0.1:8000/api`  
Interactive Swagger docs when running locally: `http://127.0.0.1:8000/docs`

All authenticated endpoints require `Authorization: Bearer <jwt_token>`.

---

## Health
| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | Public | Returns `{ "status": "ok", "timestamp": ..., "modular": true }`. |

## Authentication & User Profile (`app/api/auth.py`)
| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/auth/register` | Public | Register a new `INDIVIDUAL` or `RECRUITER` user and return JWT token. |
| `POST` | `/api/auth/login` | Public | Authenticate email/password and return JWT token. |
| `GET` | `/api/auth/me` | JWT | Validate current JWT and return `{ id, email, role, full_name }`. |
| `POST` | `/api/auth/google` | — | Disabled (`501 Not Implemented`; unverified email-only login removed). |
| `PUT` | `/api/user/profile` | JWT | Update authenticated user's profile metadata. |
| `POST` | `/api/user/change-password` | JWT | Verify current password and update password for authenticated user. |
| `GET` | `/api/user/dashboard` | JWT | Return profile summary, separated `assessments`, `resume_scans`, `applications`, suggestions, and restored `dashboard_state`. |

## Candidate & Assessment (`app/api/candidate.py`)
| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/individual/profile` | JWT | Return genuine candidate profile merged from user fields and latest uploaded resume. |
| `PUT` | `/api/individual/profile` | JWT | Update editable candidate profile fields (`full_name`, `title`, `location`, `phone`, `summary`, `skills`, `experience`, `projects`). |
| `POST` | `/api/individual/sync-resume` | JWT | Re-parse the candidate's latest uploaded resume file to refresh extracted profile fields. |
| `GET` | `/api/individual/history` | JWT | Return completed `Assessment` records for the authenticated user. |
| `GET` | `/api/individual/applications` | JWT | Return all submitted job applications (`jd_id` populated) with status and ATS match details. |
| `GET` | `/api/individual/resume-suggestions` | JWT | Return matched/missing skills and ATS score from the user's latest resume. |
| `POST` | `/api/jobs/{job_id}/preview-match` | JWT | Preview ATS compatibility for a job using an uploaded file or latest saved resume before applying. |
| `POST` | `/api/individual/apply` | JWT | Upload a resume (`.pdf`, `.docx`, `.txt`) to apply for a `job_id`, persist the file permanently, and compute ATS match. |
| `POST` | `/api/individual/apply-existing` | JWT | Apply to a `job_id` using the candidate's existing saved resume. |
| `POST` | `/api/assessment/analyze` | JWT | Run ATS analysis + breakdown + LLM/heuristic suggestions on an uploaded `.pdf`/`.docx`/`.txt` resume and JD. |
| `POST` | `/api/code/execute` | JWT | Execute Python or C++ code against test cases inside the Docker sandbox. |
| `POST` | `/api/individual/submit-assessment` | JWT | Run Agent 5 interview evaluation, compute authoritative integrity + technical scores, and save `Assessment`. |

## Screening, Proctoring & Results (`app/api/interview.py`)
| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/screen` | JWT | Run full ATS + Agent 2 + Agent 1 + Agent 4 screening pipeline and create a proctoring `session_id`. |
| `POST` | `/api/proctor` | JWT (Owner) | Analyze a base64 webcam frame via YOLOv8n + MediaPipe + per-session `BehaviorEngine`. |
| `POST` | `/api/proctor/event` | JWT (Owner) | Log browser integrity events (tab switch, focus blur, copy/paste) into the active proctoring session. |
| `GET` | `/api/results/{session_id}` | JWT (Owner / Recruiter) | Return screener data, integrity logs, behavioral summary, and unified scores. |
| `WS` | `/api/ws/progress/{session_id}` | WebSocket | Progress socket endpoint for session updates. |

## Recruiter & Jobs (`app/api/recruiter.py`)
| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/jobs/all` | JWT | List all open job descriptions. |
| `GET` | `/api/jobs` | Recruiter JWT | List jobs created by the authenticated recruiter. |
| `POST` | `/api/jobs` | Recruiter JWT | Create a new job opening. |
| `PUT` | `/api/jobs/{job_id}` | Recruiter JWT (Owner) | Update an owned job opening. |
| `DELETE` | `/api/jobs/{job_id}` | Recruiter JWT (Owner) | Delete an owned job, associated resume files, and ChromaDB vectors. |
| `POST` | `/api/recruiter/upload-resumes` | Recruiter JWT (Owner) | Bulk upload and ATS-score PDFs for an owned `job_id`. |
| `GET` | `/api/recruiter/candidates/{jd_id}` | Recruiter JWT (Owner) | List ranked candidates and assessment reports for an owned `job_id`. |
| `GET` | `/api/recruiter/search-resumes` | Recruiter JWT | Semantic search across historical resume chunks owned by the recruiter. |
| `GET` | `/api/recruiter/resume/{resume_id}` | JWT (Owner / Recruiter) | Extract and return text + download URL for a resume. |
| `GET` | `/api/recruiter/resume/{resume_id}/download` | JWT (Owner / Recruiter) | Download the stored resume PDF. |
