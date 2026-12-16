# Futurionyx

**Your experience. Your next evolution.**

Futurionyx is a reusable, local-first **AI Career Intelligence Platform**. It helps professionals across industries understand their experience, improve their resumes, discover relevant opportunities, identify transferable skills, and plan their next career move.

The product is deliberately industry-agnostic: nothing in the application is hardcoded for a particular person, employer, industry or career history. Skills, role profiles, questions, scoring rules and rewrites are driven by generic domain data and deterministic logic.

> Futurionyx is a product name used for this application. No trademark registration, domain ownership, or legal clearance is claimed.
>
> All Futurionyx analytical scores are transparent heuristics produced by the application. They are **not ATS scores**, do not replicate any employer's screening system, and are **not guarantees** of interview selection.

---

## 1. Quick start (local)

Requirements: **Python 3.12+**, **Node.js 20+** (Node 26 was used here), npm.

### Windows one-click launch (`start-futurionyx.bat`)

After the one-time setup below has been run once, double-click **`start-futurionyx.bat`** in the repository root (or run it from a terminal). **No command prompt windows stay open:** the batch file hands off to a hidden Windows PowerShell process (`launcher\start.ps1`) and closes immediately (just a brief flash when double-clicked). The implementation lives in `launcher\FuturionyxLauncher.psm1`, `launcher\start.ps1`, `launcher\stop.ps1` and `launcher\run-frontend.cmd`.

**How the launcher works**

- **Serialized operations (locking):** launch and stop share a named Windows mutex (`Local\FuturionyxLauncher_<repo-hash>`). A second launch waits up to 75 seconds for an in-progress launch to finish and then reuses the healthy services instead of reporting a false port conflict; a stop requested during a launch waits for that launch to finish. Named mutexes are released by Windows if a process crashes, so an abandoned lock is recovered automatically.
- **Read-only prerequisite checks:** project files, `backend\.venv` (FastAPI/uvicorn import check) and `frontend\node_modules` (Vite) are verified. **Nothing is installed automatically** and no user data is deleted.
- **Verified services and ports:** the backend is accepted only when `http://127.0.0.1:8000/api/health` returns Futurionyx's `name`/`status`. The frontend is recognised only by the Futurionyx-specific `X-Futurionyx-App: futurionyx` response header configured in `frontend/vite.config.ts` (never by `/src/main.tsx`). Vite is configured with `strictPort: true`, so it fails instead of silently moving to port 5174 when 5173 is occupied. An unrelated program on port 8000 or 5173 (including another Vite app) produces a port-conflict error and is never touched.
- **Hidden processes with ownership records:** backend (`backend\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000`) and frontend (`launcher\run-frontend.cmd`, which runs `npm run dev` in `frontend\`) start hidden with logs in `data\logs\backend.{out,err}.log` and `data\logs\frontend.{out,err}.log`. Each service gets a JSON ownership record (`backend.owner.json`, `frontend.owner.json`) containing its PID, process creation time (Windows FILETIME), executable path, full command line, repository root, service identity and expected port. Frontend readiness also verifies the `/api/health` proxy through Vite.
- **Readiness wait and rollback:** each started service must become ready within 60 seconds; immediate process exits are detected during the wait. If a launch fails, an ownership record cannot be written, or readiness times out, only the processes started by that launch are terminated (frontend, then backend as applicable), only its own ownership records are removed, and any pre-existing healthy Futurionyx service is left running. Log tails from the failed service are included in the error report.
- **Logs and error reports:** `data\logs` is verified writable before anything starts; if the repository log directory is unavailable (for example a read-only checkout), the launcher falls back to `%TEMP%\Futurionyx\<repo-hash>\logs` for logs, ownership records and reports. Failures open a unique `launcher-error-<timestamp>-<pid>-<rand>.txt` in Notepad with an actionable message and the last lines of the relevant logs (including immediate process failures). Reports are never overwritten or deleted by later launches, so diagnostics accumulate in the active log directory and can be removed manually.
- **Browser:** once both services respond, **http://localhost:5173** opens in the default browser.

**To stop Futurionyx:** double-click **`stop-futurionyx.bat`** in the repository root (or run `stop-futurionyx.bat --no-pause` from a terminal). Stop takes the same launcher lock, reads ownership records from `data\logs\` and the `%TEMP%` fallback, and validates each record immediately before termination: PID exists, creation time matches (protects against Windows PID reuse), executable is the repository venv Python or Windows `cmd.exe`, command line matches the exact expected invocation, repository root matches, and service identity/port match. It stops the verified process tree with `taskkill /PID <pid> /T /F` (covering the uvicorn reloader/worker tree or the frontend cmd/npm/Vite tree), checks the `taskkill` exit code, and waits until the process is confirmed gone. Ownership records are removed only after confirmed termination or confirmed absence (missing PID, or a reused PID with a different creation time). Validation or termination failures are reported as `[FAIL]` and the record is kept — an unrelated process is never killed. Finally, ports 8000 and 5173 are verified and any remaining listener is reported without being killed. Repeated stops are safe and idempotent. Closing the launcher does not stop anything.

### One-time setup (Windows PowerShell)

```powershell
# 1) Backend environment + dependencies
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2) Frontend dependencies (and a production build for single-port mode)
cd ..\frontend
npm install
npm run build
```

### Manual launch — single-port production build (Windows PowerShell)

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. API docs: http://127.0.0.1:8000/docs

### Manual launch — development mode (hot reload)

```powershell
# terminal 1
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
# terminal 2
cd frontend
npm run dev        # http://localhost:5173 — /api is proxied to port 8000
```

Press `Ctrl+C` in each terminal to stop the services. In development mode, changes under `frontend/src` reload instantly; run `npm run build` again when you want the single-port server on port 8000 to serve the updated UI.

### macOS / Linux

```bash
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cd ../frontend && npm install && npm run build
cd ../backend && .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Troubleshooting

| Symptom | What to check |
| --- | --- |
| Notepad opens with a `launcher-error-*.txt` report | Read the report: it lists the problem and the last lines of the relevant logs. Reports are stored in `data\logs\` (or `%TEMP%\Futurionyx\<repo-hash>\logs\` when the repository log directory is not writable). |
| Report says prerequisites are missing | Run the one-time setup commands listed in the report. Nothing is installed automatically. |
| `Port conflict` / port 8000 or 5173 already in use | Another program (including another Vite app on 5173, which lacks the Futurionyx identity header) holds the port. Close it or free the port (for example `Get-NetTCPConnection -LocalPort 8000 -State Listen`) and run the launcher again. Vite is configured with `strictPort`, so Futurionyx itself will not move to 5174. |
| Report says the backend did not become ready or exited | The report includes `backend.err.log` / `backend.out.log` tails. Reinstall backend packages: `cd backend` then `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`. If the venv was moved or its base Python was upgraded, delete `backend\.venv` and repeat the one-time setup. |
| Report says the frontend did not become ready or exited | The report includes `frontend.out.log` / `frontend.err.log` tails. Check that port 5173 is free and re-run `cd frontend` and `npm install` (Node.js 20+ is required). |
| Report title `Launcher busy` | Another launch or stop is holding the launcher lock (wait up to 75 s). If no other launcher is running, the lock was held by a crashed process; Windows releases it automatically — run the launcher again. |
| Logs/reports are under `%TEMP%\Futurionyx\<hash>\logs` instead of `data\logs` | The repository `data\logs` directory could not be created or written (for example read-only checkout or permissions). Fix permissions if you want state in the repo; the stop script checks both locations. |
| Browser opens but the page shows "Cannot reach the Futurionyx server" | The backend did not start or is on another port. Check the newest `launcher-error-*.txt` and `backend.err.log`, verify http://127.0.0.1:8000/api/health responds, then run `stop-futurionyx.bat` and `start-futurionyx.bat` again. |
| Blank page on http://127.0.0.1:8000 (single-port mode) | `frontend/dist` is missing or stale — run `cd frontend` and `npm run build`. The dev server at http://localhost:5173 does not need a build. |
| `stop-futurionyx.bat` prints `[FAIL] Could not stop ... ownership record kept` | `taskkill` failed (for example access denied) or ownership validation failed; the service is still running and its record was intentionally kept. Check the PID/record in the log directory, or stop the process manually. Unrelated processes are never killed. |
| `stop-futurionyx.bat` prints `[WARN] Port ... is still in use ... not killed` | An unrelated listener is using the port, or only a wrapper process was killed leaving a child behind. The stop script does not kill unverified processes; close it manually (Task Manager) and run the launcher again. |
| Stale `*.owner.json` or legacy `*.pid` files | Handled automatically: stale records for absent PIDs or reused PIDs (creation-time mismatch) are cleared without killing anything; legacy bare `.pid` files are removed and never used for termination. |
| Want a clean slate | Run `stop-futurionyx.bat`, then delete the `data\` folder (next start recreates an empty local database). Export your data first from **Settings → Export JSON** if you want a backup. |

### Run the tests

```powershell
# Backend suite
cd backend
.\.venv\Scripts\python.exe -m pytest -q

# Frontend unit/component tests
cd ..\frontend
npm test

# Launcher unit tests (safe, mocked, isolated) and safe Windows integration tests
cd ..
powershell -NoProfile -ExecutionPolicy Bypass -File launcher\tests\Run-LauncherTests.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File launcher\tests\Run-LauncherIntegrationTests.ps1
```

The backend suite currently contains **139 tests** covering document parsing, extraction, quality analysis, AI providers, industry/job intelligence, matching, discovery, evidence bank, career planning, Studio revisions, career-targeted master-resume management, exports, persistence, isolation and a real-resume end-to-end flow. The frontend suite contains **31 Vitest + Testing Library tests** covering formatting helpers, the API client, diffing, the shared design-system components and Resume Studio workflow separation. The launcher has **36 unit tests** (ownership validation, PID reuse, locking, rollback, error reporting, stop failures) and **6 safe Windows integration tests** (real launch/reuse/stop, concurrent launches, launch overlapping stop, unrelated app on 5173, Vite `strictPort`, record-write rollback and orphan reporting). Integration tests require ports 8000 and 5173 to be free (they stop launcher-managed services first and abort rather than touch unrelated listeners), isolate the backend database with `FUTURIONYX_DATA_DIR`, and clean up only test-created state. See [Testing](#7-testing) for details.

### Configuration (optional)

Copy `.env.example` if you want to override defaults via environment variables. Everything works with zero configuration; data is stored in `./data/` (created on first run, gitignored).

**Private local files live in `local/`** — a git-ignored folder at the project root for anything that must stay on your machine (personal test resumes, scratch notes, private exports). The real-world test resume is at `local/Adarsh_resume.pdf`; tests use it automatically when present and skip otherwise.

| Variable | Purpose | Default |
| --- | --- | --- |
| `FUTURIONYX_DATA_DIR` | SQLite DB + uploaded resume files | `<repo>/data` |
| `FUTURIONYX_MAX_UPLOAD_MB` | Upload size limit | `10` |
| `FUTURIONYX_AUTH_MODE` | `local` (single local user) or `header` (dev-only `X-User-Id` tenant switch for isolation testing) | `local` |
| `FUTURIONYX_LOCAL_USER_ID` / `_NAME` | Local user identity | `local-user` / `Local Professional` |
| `FUTURIONYX_AI_TIMEOUT_SECONDS` | LLM request timeout | `60` |
| `FUTURIONYX_JOB_SOURCE_TIMEOUT_SECONDS` | Job-board request timeout | `15` |
| `FUTURIONYX_OPENAI_API_KEY` / `_BASE_URL` / `_MODEL` | Optional env override for the OpenAI-compatible provider (key never stored in DB) | unset |
| `FUTURIONYX_OLLAMA_BASE_URL` / `_MODEL` | Optional env override for Ollama | unset |

---

## 2. What you can do

| Section | Capabilities |
| --- | --- |
| **Dashboard** | Career snapshot, profile completeness, resume quality overview, job compatibility overview (best match, average score and score distribution across saved jobs), skills gap overview (readiness, evidenced / transferable / essential gaps and priority gaps), targets, recent job matches, transition progress, recent activity and prioritised next actions — all driven by live data with loading/error/empty states. |
| **My Profile** | Guided onboarding, full editing of contact details, summary, work history, education, certifications, technical/non-technical skills, industries worked in, target industries/titles, preferred locations, voluntary work-authorization/sponsorship fields and career objectives. One-click **import from resume** with explicit overwrite control. |
| **Resume Intelligence** | Upload PDF / DOCX / TXT (validated by extension and magic bytes, 10 MB limit). Evidence-tagged extraction of contact, summary, roles, sub-assignments, bullets, skills/tools, education, certifications, projects and measurable accomplishments. Multiple resumes and versions, master resume, revision history, DOCX/PDF export, per-version quality report. |
| **Industry Intelligence** | 12 industries (Automotive, Software & IT, AI, Healthcare, Finance & Accounting, Manufacturing, Aerospace & Defense, Cybersecurity, Data & Analytics, Product Management, Marketing & Digital, Education) with job families, titles, required/preferred skills, tools, certifications, experience expectations, emerging technologies and career paths. Clearly labelled curated reference data; personal fit overlay; optional insight (AI or deterministic) that is labelled separately. |
| **Experience Discovery** | Conversational discovery asking **one question at a time**, adapting follow-ups to answers and prioritising gaps in the existing resume. Answers become **proposals only** — approve, edit or reject each one before it enters the verified evidence bank. |
| **Job Matching** | Paste a job description manually or search public job boards (Arbeitnow, Remotive) when available. Parses requirements, preferred qualifications, responsibilities, skills, years, seniority, education and certifications. Produces an **explainable 8-dimension compatibility report** and keeps resume quality as a separate score. Flags unverified/stale/expired listings; never fabricates listings. |
| **Skills Gap Analysis** | Compare your evidence with any industry/role: have / transferable bridge / missing, essentials vs optional advantages, readiness score with published formula, recommended technologies, certifications, project ideas, learning resources and relevant existing experience. |
| **Career Transition Planner** | 30/60/90-day roadmaps generated from a fresh gap analysis — learn, project, certification, networking, portfolio, application and interview actions with a reason and effort estimate for every item; progress is persisted. |
| **Resume Studio — Career-Targeted Master Resume** | Dedicated master-resume workflow (default tab) for a selected **career direction** — a curated industry/role profile or custom direction, never a single job description. Shows the active master's filename, version and date; upload an original, generated or manually modified master (PDF / DOCX / TXT) with an extracted-content preview, explicit confirmation and a new preserved version; roll back or export any version. Generates an evidence-grounded career assessment (10 evaluation areas + overall alignment) that separates **A) evidence-supported improvements**, **B) items requiring your confirmation** (e.g. inferred skills) and **C) career development gaps**; never fabricates experience, skills, tools, certifications or metrics, never converts exposure to expertise and never inserts unsupported claims. Accept / edit / reject proposals, then generate an updated master resume as a new active version and continue iteratively. Evidence Bank, approved discovery answers, profile, jobs/matches and earlier job-specific resumes are preserved. |
| **Resume Studio — Job / Role Tailoring** | Existing job-specific workflow (separate tab), kept distinct from master improvements: grounded, reviewable proposals for a target role, industry or saved job — summary rewrites, bullet rewrites, evidence-backed skill additions, duplicate-bullet removals. Accept / edit / reject each change; keyword gaps are reported, not inserted. Applying accepted changes creates a **new version**; originals are never overwritten. DOCX/PDF export of any version. |
| **Settings** | AI provider configuration (built-in, Ollama, OpenAI-compatible with user key + explicit consent), connection test, privacy statements, local storage overview, full JSON data export, complete data deletion, product/about details. |

---

## 3. Architecture assessment (Phase 1)

At the start of the project the workspace contained only the personal test resume (4-page text-based PDF) and **was not a Git repository**. There was no existing code, documentation, package manifest, database or framework to preserve, so Futurionyx was built as a greenfield modular monolith. The resume now lives in the git-ignored `local/` folder (`local/Adarsh_resume.pdf`) and is treated strictly as **test data**: it is never committed, not copied into application source, and the test `test_application_source_contains_no_personal_test_resume_data` derives identifying tokens from the document at runtime and fails if any appear under `backend/app` or `frontend/src`.

### Technology choices

| Layer | Choice | Why |
| --- | --- | --- |
| Backend | Python 3.12, FastAPI, Pydantic v2 | Fast local development, strong validation, typed request models, automatic docs. |
| Persistence | SQLite via stdlib `sqlite3` (WAL mode) | Zero-ops local-first storage; every row carries `user_id`; no ORM lock-in. |
| Document parsing | PyMuPDF (PDF), python-docx (DOCX), utf-8/cp1252/utf-16 (TXT) | Reliable text extraction, already available, fully local. |
| Export | PyMuPDF `Story` HTML/CSS engine (PDF), python-docx (DOCX) | Professional formatting from structured content; edits flow into exports. |
| AI | Provider abstraction: built-in deterministic engine (default, free), Ollama (local), OpenAI-compatible APIs (user key + consent) | No vendor lock-in, no silent paid calls, useful fully offline. |
| Frontend | React 19 + TypeScript + Vite, React Router, lucide-react, bundled Inter Variable + IBM Plex Mono fonts, token-driven custom CSS design system (`styles.css`, `theme.ts`, `ui.tsx`) | Independent presentation layer, no business logic in components, no UI component library; light slate canvas with a deep-navy sidebar and indigo primary actions. |
| Tests | pytest + FastAPI TestClient + httpx MockTransport | Deterministic, no real network or paid APIs in tests. |

### Backend module map

```
backend/app/
├── main.py                 FastAPI app, error handlers, SPA serving
├── config.py               Environment-driven settings
├── branding.py             Centralised product/branding + disclaimers
├── db.py                   Schema, additive migrations, Database wrapper, activity log
├── schemas.py              Pydantic request models
├── api/
│   ├── deps.py             Authentication seam (local user / dev header mode)
│   └── routes.py           All /api endpoints
└── services/
    ├── ai/                 Provider abstraction (base.py, providers.py)
    ├── documents/          parsers.py (upload validation + text extraction), exporter.py
    ├── resume/             taxonomy.py (skills/resources), extractor.py, quality.py
    ├── industry/           catalog.py (12 industries, 60 role profiles), insight_service.py
    ├── jobs/               parser.py, sources.py (job-board adapters + freshness), matcher.py, service.py
    ├── discovery/          engine.py (question bank, adaptive selection, proposals), service.py
    ├── profile_service.py  Profile persistence, completeness, import-from-resume
    ├── resume_service.py   Upload pipeline, versions, master resume, export, profile→resume
    ├── master_resume_service.py Career-direction targeting, master upload preview/confirm, evidence-grounded master assessment
    ├── evidence_service.py Evidence bank CRUD, resume→evidence sync, skill inventory
    ├── career_service.py   Gap analysis, transferable bridges, 30/60/90 roadmaps
    ├── studio_service.py   Grounded change proposals, review workflow, revision application
    └── dashboard_service.py Dashboard aggregation, export/delete/storage helpers
```

The frontend lives in `frontend/` and talks only to `/api`. A built `frontend/dist` is served by FastAPI so the whole product runs from one local process. See `docs/ARCHITECTURE.md` for the detailed data model, API list and design decisions.

---

## 4. AI provider architecture & cost transparency

- **Default: Futurionyx Built-in Engine** — free, local, deterministic. Handles every feature: extraction, classification, quality scoring, job parsing/matching, gap analysis, roadmaps, built-in Studio rewrites and discovery proposal extraction. No network request is made.
- **Ollama (local models)** — free open models on your machine (e.g. `llama3.2`, `qwen2.5`). Text goes only to the Ollama URL you configure (default `http://localhost:11434`). Requires Ollama installed and running; the connection test checks installed models.
- **OpenAI-compatible API** — your own API key and base URL (OpenAI, OpenRouter, Groq, Together, LM Studio server, vLLM, …). These providers **may charge you**. Requirements:
  1. an API key (stored locally in SQLite; never returned by any endpoint, never logged, excluded from exports; env override supported),
  2. an explicit **"Allow external AI processing"** consent toggle. Without consent, no external HTTP request is made and generative features transparently fall back to the built-in engine with a note.
- The active provider is always visible in the sidebar and top bar and can be tested from Settings.
- An OpenCode subscription is **not** assumed to provide API access; nothing here depends on one.

### What actually uses the configured LLM

Only three user-triggered generative features: Resume Studio summary/bullet rewrites, Industry Intelligence "Generate insight", and structuring a discovery answer into proposals. Everything else is deterministic code.

### Grounding guarantees

- **Studio summary/bullet rewrites:** proposed text is rejected and replaced by the deterministic rewrite if it introduces any number not present in the source, any new capitalised entity, or fails length/first-person checks. Grounding results are stored per change and shown to the reviewer.
- **Discovery:** proposals displayed to the user always use the user's own sentence; LLM output is used only for classification/tags, and any proposal with numbers the user did not state is discarded.
- **User edits:** grounding is recomputed against source facts; newly introduced numbers are flagged for review (the user may still accept their own edits).
- **Deterministic built-in rewrites:** never add numbers or facts; they only replace weak lead-ins / filler wording or build summaries from resume facts (latest title, computed years/roles, evidenced skills, target label).

---

## 5. Privacy & security

- Local-first: documents are parsed on this machine; uploads are validated, kept under `data/uploads/<user>/`, and deleted when the resume or all data is deleted.
- No temporary files are written during parsing; any stale files in `data/tmp` are cleaned at startup.
- External data flows happen only when you trigger them: your configured AI provider (with consent) and job-board searches (keywords + location only — never your resume/profile).
- API keys: never in source code, never returned by the API (only `api_key_set`, `api_key_last4`, `api_key_source`), never logged, excluded from exports.
- Authentication seam: `app/api/deps.py#get_current_user_id`. In `local` mode every request maps to one local user. For multi-user deployment, replace this dependency with real session/JWT auth — **all services already scope every query by `user_id` and ownership checks return 404 for other users' resources** (covered by isolation tests). `FUTURIONYX_AUTH_MODE=header` is a development-only seam for testing multiple tenants; do not expose it publicly without real authentication.
- Data subject controls: export everything as JSON, delete everything (DB rows + uploaded files) with typed confirmation.
- Input validation: Pydantic models, upload extension + magic-byte validation, ZIP expansion guard for DOCX, text truncation limits, friendly error messages, upload path confinement.
- Logs contain only error type and request path — never request bodies, resumes or keys.

**For public deployment you still need:** real authentication (OIDC/email + MFA), HTTPS, per-user encryption-at-rest/key management for any stored provider keys, rate limiting, backup/restore, CSRF/CSP hardening, and a secrets manager. These are intentionally out of scope for the local single-user MVP.

---

## 6. Local real-world validation

The workspace resume was used end-to-end through the API and the browser UI (upload → extraction → profile import → industry insight → job paste → match → gap analysis → roadmap → discovery approval → Studio proposals → apply → export → dashboard). It is not referenced by the application design.

Test fixtures in `backend/tests/fixtures/` are **synthetic** resumes from five unrelated industries: nursing (healthcare), accounting (finance), teaching (education), marketing (marketing & digital) and production supervision (manufacturing). They exist to prove the platform does not assume a software or automotive background.

---

## 7. Testing

```powershell
# Backend (pytest)
cd backend
.\.venv\Scripts\python.exe -m pytest -q

# Frontend (Vitest + Testing Library, jsdom)
cd ..\frontend
npm test

# Launcher unit tests (safe, mocked, isolated)
cd ..
powershell -NoProfile -ExecutionPolicy Bypass -File launcher\tests\Run-LauncherTests.ps1

# Launcher safe Windows integration tests (real services on 8000/5173; requires free ports)
powershell -NoProfile -ExecutionPolicy Bypass -File launcher\tests\Run-LauncherIntegrationTests.ps1
```

The launcher unit suite (36 tests, `launcher/tests/Run-LauncherTests.ps1`) runs against isolated temporary directories and mocks. It covers ownership validation and Windows PID-reuse simulation, wrong executable/repository root/creation time/command line, unrelated `uvicorn`/`vite`/`npm run dev` processes, stop-script taskkill failures and forged records, backend/frontend timeout and launch-failure rollback, record-write failures, pre-existing service preservation, prerequisite failure without installs/deletions, unwritable `data\logs` fallback to `%TEMP%\Futurionyx`, unique diagnostic reports, mutex contention, concurrent-launch waiting, stale/abandoned lock recovery, and Vite `strictPort`/identity-header configuration.

The launcher integration suite (6 tests, `launcher/tests/Run-LauncherIntegrationTests.ps1`) exercises the real batch launcher, PowerShell entry points and Vite/uvicorn services: fresh launch with ownership verification and reuse, stop and repeated stop; two concurrent launches; a launch overlapping a stop; an unrelated app occupying 5173 (not misidentified by `/src/main.tsx`, with Vite refusing to move to 5174); an ownership-record write failure triggering real rollback; and an orphaned frontend wrapper being reported without blindly killing its child. It refuses to run if an unrelated process holds port 8000 or 5173, isolates the backend database via `FUTURIONYX_DATA_DIR`, and removes only test-created state.

The backend suite (129 tests) takes ~80 seconds (includes PDF/DOCX generation and many API flows). Tests never call real AI or job-board services: HTTP is mocked with `httpx.MockTransport`, and the real-resume tests skip automatically if `local/Adarsh_resume.pdf` is absent (for example on a fresh clone or in CI).

The frontend suite (28 tests in `frontend/src/*.test.ts(x)`) runs in about 2 seconds and covers `format.ts` helpers, the `api.ts` client (JSON handling, HTTP/network errors), `diffWords`/`DiffText` and the shared UI primitives (`Button`, `Badge`, `ProgressBar`, `ScoreRing`, `Modal`, `Tabs`, `Field`, `ChipsInput`, `Callout`, `EmptyState`, `ErrorBanner`, `ToastProvider`). Run a single file with `npx vitest run src/ui.test.tsx`.

Coverage by file:

| File | Focus |
| --- | --- |
| `test_documents.py` | TXT/DOCX/PDF parsing, invalid/fake/corrupt/scanned/oversized files, DOCX lists, export + re-parse round trips. |
| `test_extraction_quality.py` | Evidence-tagged extraction on 5 synthetic industries + real resume, industry-agnostic checks (no cross-industry leakage), inference marking, taxonomy aliasing, metric detection, quality scoring bounds/behaviour. |
| `test_ai_providers.py` | Built-in default, key handling/never leaked, consent gating (zero requests without consent), OpenAI/Ollama success + failure mapping (401/429/5xx/timeout/garbage/404), connection tests, env override, per-user isolation. |
| `test_industry_jobs.py` | Catalog validity, industry detection, insight labels, JD parsing, job-source adapters (mocked + failure paths), freshness/expiry, 8-dimension matching, persistence. |
| `test_discovery_evidence.py` | Adaptive question selection, proposal extraction, AI grounding, approval/edit/reject flow, one-question-at-a-time, completion, evidence CRUD, resume evidence sync, unified skill inventory. |
| `test_career.py` | Gap analysis across industries/roles, held certifications excluded, transferable bridges, encouraging copy, roadmap phases/items/why/progress/delete. |
| `test_studio.py` | Deterministic rewrites, grounding checks, review/edit/reset/reject/apply, originals untouched, duplicate removal, evidence-backed add-skill, AI grounded vs hallucinated handling, no external calls without consent. |
| `test_master_resume.py` | Career-targeted master upload preview/confirmation (DOCX/PDF, validation, parser failures leave no state), version preservation/rollback, career-direction curation/custom/validation, assessment without a job description, A/B/C categories, grounded summary/bullets, confirmation-only inferred skills, truthfulness/no unsupported ADAS claims, edit/accept/reject/apply/confirm-skill iteration, re-upload of generated master, preservation of evidence/profile/discovery/jobs/matches, job-tailoring separation and per-user isolation. |
| `test_api_isolation.py` | Empty new users, cross-user 404 isolation on 21 resource probes, persistence across restart, header auth mode, validation errors, resume management, profile import/from-profile, export excludes keys, delete-all removes rows/files, dashboard aggregation, log hygiene. |
| `test_real_resume_e2e.py` | Full real-resume flow, per-industry synthetic flows with readiness floors, source scan for personal data, branding consistency. |

---

## 8. Known limitations & remaining work

- **Authentication is a seam, not a login system.** Multi-user readiness is at the data/service layer; real auth, HTTPS and key-encryption remain for deployment.
- **Heuristic resume parsing.** PDF/DOCX layouts vary widely (multi-column, tables, text boxes, scanned images). Uncertain parses are marked `needs_confirmation`; scanned PDFs are rejected with guidance. Ambiguous role header orderings or wrapped bullets can still be imperfect.
- **Curated industry catalog (v1, reviewed 2026-12).** It is static reference data compiled from public occupational frameworks and certifying bodies — not live-verified market data. Industries, roles and skill requirements should be refreshed periodically and expanded (e.g. sales, HR, legal, energy, construction, public sector).
- **Job research is best-effort.** Arbeitnow and Remotive are free public APIs; listings may be stale or unavailable, so the UI always records source/URL/retrieval date, never claims availability is guaranteed, and keeps manual paste as the fallback. Saved listings are not re-checked automatically.
- **Matching is transparent heuristics, not machine-learned ranking.** Text similarity is lexical + taxonomy-concept based; it is not an ATS simulation. Semantic embeddings could improve responsibility alignment later.
- **AI features depend on the configured provider's quality.** Grounding guards block invented numbers/entities, but LLM wording can still be generic; users must review every change.
- **Single SQLite connection-per-operation model** is good for local single-user use; a multi-user deployment should move to PostgreSQL and proper migrations (current migrations are additive and automatic).
- **Frontend bundle** is a single ~540 kB JavaScript chunk (~151 kB gzip); route-level code splitting would improve first load.
- **Accessibility & i18n:** skip link, keyboard-visible focus rings, semantic landmarks, labelled dialogs (Escape/backdrop close, scroll lock), ARIA live regions for toasts/alerts and responsive layouts down to 375 px are in place; a formal WCAG audit and localisation are still pending.
- **Launcher is Windows-only.** `start-futurionyx.bat` / `stop-futurionyx.bat` target Windows 10/11 with built-in Windows PowerShell 5.1; macOS/Linux users should follow the manual commands in section 1.
- **Launcher process management limits:** Windows Job Objects were evaluated but not used — killing a job when its last handle closes would require a persistent broker process or suspended-process assignment, which is disproportionate for a local launcher. Instead the launcher uses strict ownership records (PID + creation time + executable + exact command line + repository root + service/port), a named-mutex lock and verified `taskkill /T` termination with rollback. Remaining edge cases: if only a wrapper process (frontend `cmd.exe` or the venv Python redirector) is killed externally, its children can keep running as orphans; the stop script detects the absent PID, clears the stale record and reports the port as still in use rather than killing an unverified process. A hard crash in the very small window between `Start-Process` and writing the ownership record could leave an untracked process that the stop script also refuses to kill. Diagnostics (`launcher-error-*.txt`) accumulate until removed manually. The mutex is session-local (`Local\`), which covers normal single-user desktop use.
- **No background jobs:** nothing runs while you are not using the app (by design for cost/privacy).

### Suggested next increments

1. Real authentication (OIDC or email magic-link) with per-user encrypted secret storage.
2. Route-level code splitting, accessibility audit, guided product tour.
3. Periodic job-source refresh with explicit re-validation and "mark as applied/closed".
4. Configurable industry catalog updates (versioned JSON + admin import).
5. Embedding-based responsibility similarity as an optional local model, keeping deterministic fallback.
6. Richer resume templates (multiple PDF/DOCX themes) and cover-letter drafting from verified evidence.

---

## 9. Git & development safeguards

- The project was moved into the Futurionyx folder and versioned for the first time for the PR to the private repository `adarsh9493/futurionyx`: base branch `main`, feature branch `feature/futurionyx-platform` (PR opened, not merged).
- `.gitignore` excludes `/local/` (the private local-files folder, including the personal test resume), `data/` (local database, uploaded resumes and generated artefacts), `backend/.venv/`, `frontend/node_modules/`, `frontend/dist/`, caches, `.env*`, `.playwright-mcp/` and exports. The Windows launcher (`start-futurionyx.bat`), its companion stop script (`stop-futurionyx.bat`), the launcher PowerShell module and scripts (`launcher\FuturionyxLauncher.psm1`, `launcher\start.ps1`, `launcher\stop.ps1`, `launcher\run-frontend.cmd`), the launcher test suites (`launcher\tests\`), the frontend redesign and the frontend tests are tracked in Git. Launcher runtime logs, ownership records (`*.owner.json`) and diagnostic reports live under `data\logs\` and are ignored with the rest of `data/`.
- Before any future commit, verify with `git status --ignored` that `local/` and `data/` are ignored and never stage them (`git add -f local/...` is forbidden). The pre-push check used for this PR is documented in the PR description.

See `docs/ARCHITECTURE.md` for deeper technical detail and `docs/PHASES.md` for the phase-by-phase status report.
