# Futurionyx — Architecture Reference

This document describes the modular architecture, data model, core algorithms and API surface. The product is a modular monolith with strict separation between presentation (React), API/application services (FastAPI), document processing, AI orchestration, domain intelligence and persistence (SQLite).

## 1. Layers & boundaries

```
┌──────────────────────────── frontend/ (React 19 + TypeScript + Vite) ─────────────────────────────┐
│ pages/*  (presentation only; no business rules)  ──►  src/api.ts (typed fetch client)              │
└───────────────────────────────────────────────────┬────────────────────────────────────────────────┘
                                                    │  /api  (JSON, multipart uploads, file downloads)
┌───────────────────────────────────────────────────▼────────────────────────────────────────────────┐
│ backend/app/api (routes.py, deps.py) — validation, HTTP mapping, auth seam                         │
├─────────────────────────────────────────────────────────────────────────────────────────────────────┤
│ Application services (one module per bounded capability)                                            │
│  profile_service · resume_service · evidence_service · career_service · master_resume_service + studio_service             │
│  dashboard_service · discovery/service · jobs/service · industry/insight_service                  │
├─────────────────────────────────────────────────────────────────────────────────────────────────────┤
│ Domain engines                                                                                      │
│  resume/extractor + quality + taxonomy · documents/parsers + exporter                               │
│  jobs/parser + sources + matcher · discovery/engine · industry/catalog                              │
│  ai/ (provider abstraction)                                                                         │
├─────────────────────────────────────────────────────────────────────────────────────────────────────┤
│ Persistence: db.py (SQLite, WAL, one connection per operation) + local files under data/            │
└─────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

- **No business logic in React components.** Scores, gaps, roadmaps, proposals, grounding checks and eligibility for adding skills are all computed server-side.
- **Presentation independence.** Every service returns plain JSON; the UI could be replaced without touching the backend.
- **Provider independence.** `services/ai` isolates all LLM communication behind `ChatProvider`.

## 2. Persistence & multi-user readiness

Every user-owned table carries `user_id` and every read/write filters on it. Fetching another user's record yields `404` (no resource enumeration). Ownership is checked at the service boundary before any mutation.

| Table | Purpose |
| --- | --- |
| `users` | Minimal user record (`id`, optional email/display name). Local user auto-created. |
| `profiles` | JSON profile document (contact, summary, work history, education, certifications, skills, industries worked/target, target titles, preferred locations, voluntary authorization fields, career objectives, onboarding state). |
| `ai_settings` | Active provider, model, base URL, locally stored API key (never returned), external-processing consent flag. |
| `resumes` | Logical resume document (`title`, `is_master`, `active_version_id`, additive `master_direction_json` for the career direction targeted by this master resume). |
| `resume_versions` | Immutable version snapshots: version number, label, source (`upload`/`generated`/`profile`), original filename, stored file path, checksum, raw text, extracted JSON, quality JSON, base version id, generation metadata. |
| `quality_reports` | Append-only quality report history per version. |
| `evidence_items` | Reusable evidence bank: category, statement, detail, skills/tools, metrics, `source_type` (`resume`/`discovery`/`manual`), `source_ref`, excerpt, confidence, `verification_status` (`verified`/`explicit`/`inferred`/`needs_confirmation`). Resume-sourced items mirror the active master version; discovery/manual items are never overwritten by resume sync. |
| `jobs` | Saved job listings with original description, source metadata, retrieval date, validity, freshness status and parsed JD JSON. |
| `job_matches` | Append-only match reports (overall score, label, full report JSON, resume/version referenced). |
| `gap_reports` | Persisted gap analysis reports. |
| `roadmaps` | Persisted 30/60/90-day plans + per-item completion state. |
| `discovery_sessions` / `discovery_messages` / `discovery_proposals` | Conversation state, transcript and staged proposals. Proposals stay `proposed` until explicit review; approval copies them into `evidence_items` with `verified` status. |
| `resume_change_sets` / `resume_changes` | Tailoring and career-direction master-improvement sets (target, base version, generated_by, keyword gaps, notes, applied version, additive `improvement_json` assessment report) and individual changes (original text, generated text, current proposed text, rationale, evidence, grounding, status, edited flag, additive `review_category` (`supported`/`confirmation`) and `confirm_skill` change type for explicit confirmation of inferred skills). |
| `activities` | Recent activity feed for the dashboard. |

Schema initialisation is idempotent (`CREATE TABLE IF NOT EXISTS`); additive column migrations run at startup (`Database._ensure_column`).

File storage: uploads are stored at `data/uploads/<safe_user_id>/<version_id>.<ext>`; only imports/exports use absolute paths confined to the data directory. Deleting a resume deletes its files, versions, quality reports and Studio sets (and promotes another resume to master if needed). Deleting all data empties every user table and removes the user's upload folder.

## 3. Document processing

`services/documents/parsers.py`
- Extension allow-list (`.pdf`, `.docx`, `.txt`), size limit (10 MB default), magic bytes (`%PDF`, ZIP + `word/document.xml`), DOCX zip-bomb expansion guard (100 MB uncompressed), empty/scanned PDF detection, corrupt-file errors, UTF-8/UTF-16/CP1252 decoding, truncation limit (400k chars), warning when extraction looks garbled.
- DOCX body traversal preserves document order and prefixes numbered/list-style paragraphs with a bullet marker so extraction sees bullets.
- No temporary files are written.

`services/documents/exporter.py`
- `render_resume_text(content)` produces a clean plain-text round-trippable rendering.
- `build_docx(content)` (python-docx) and `build_pdf(content)` (PyMuPDF `Story` HTML/CSS) render from structured content, so accepted Studio edits appear in exports. Headings follow conventional names (Professional Summary, Skills & Tools, Professional Experience, Education, Certifications, Projects).

## 4. Resume extraction & evidence model

`services/resume/extractor.py` is deterministic and industry-agnostic.

1. **Section segmentation** — matches conventional headings (summary, skills, experience, education, certifications, projects, additional) with inline-heading support; preserves raw section text.
2. **Contact extraction** — email, phone (validation, rejects date ranges), LinkedIn (normalised URL), websites, name (first plausible header line), location (`Location:` label or `City, Region` header segment using explicit region lists so credentials like “RN”/“CPA” are never mistaken for states).
3. **Skills & tools** — parses bullet-glyph lists (`▸ ...`), wrapped comma lists, category headings (`Category: items` / two-column spacing), parentheses-aware item splitting, category classification; each item resolves against the taxonomy (exact labels first, then longest alias). **Inferred skills** are found by taxonomy matching across summary/experience/projects text and are stored with `verification_status: "inferred"`, lower confidence and the supporting sentence.
4. **Experience parsing** — state machine over bullets/text lines:
   - date-range anchors (month-year, numeric, year-only, “Present/Current”) with union-based total experience computation;
   - role header parsing for company / location / title orderings, combined `Title | Employer | Location` lines and context lines (`Project: ...`);
   - sub-role **assignments** (e.g. programme/product rotations with their own dates) attached to a parent role and carried onto each bullet;
   - wrapped bullet continuation, bullet-level metric detection, per-role confidence and `needs_confirmation` when employer/title/dates are incomplete.
5. **Education / certifications / projects** — multi-line grouping, degree levels (incl. M.Ed., B.Tech, etc.), institution/location/year split, issuer detection, project blocks.
6. **Accomplishments** — bullets/summary sentences containing measurable expressions.
7. **Stats** — roles, bullets, quantified bullets, listed vs inferred skills, education, certifications, projects, total years.

Every extracted item carries `source_section`, `source_excerpt` (verbatim), `verification_status` and `confidence`. Missing sections/fields are reported, never filled.

## 5. Resume quality analysis

`services/resume/quality.py` — **Futurionyx Resume Quality Score** (0–100), nine dimensions:

| Dimension | Max | Logic |
| --- | --- | --- |
| Contact & header readiness | 10 | name 1, email 3, phone 2.5, LinkedIn 2, location 1.5 |
| Professional summary | 12 | presence, 35–125 words optimal, overlap with evidenced skills, first-person penalty |
| Experience structure & completeness | 16 | per-role employer .25 / title .25 / start .20 / end .10 / bullets .20 |
| Measurable impact | 20 | share of bullets with metrics vs 35% target |
| Action-verb strength | 10 | share of bullets opening with a strong verb vs 80% target |
| Skills organization | 12 | listed count band (dense lists >40 penalised), category grouping |
| Bullet quality & readability | 10 | length bands 10–35 words, duplicate penalty |
| Section completeness | 5 | education 1.5, certifications 1, projects 1, summary .5, skills .5, additional .5 |
| Formatting & extractability | 5 | ≥4 standard headings, text length, header contact in first lines |

Grades: A+ ≥90, A ≥85, A- ≥80, B+ ≥75, B ≥70, B- ≥65, C+ ≥60, C ≥55, D ≥45, F below. Output includes findings (`critical`/`warning`/`info`/`strength`), evidence examples, dimension summaries, strengths and prioritized actions ranked by potential gain. Disclaimer explicitly states these are not ATS scores.

## 6. Skills taxonomy & transferable bridges

`services/resume/taxonomy.py` holds ~150 canonical skills across 31 families (validation/testing, systems, embedded, automotive, software, cloud/DevOps, data, AI/ML, cybersecurity, quality/compliance, leadership, communication, manufacturing, supply chain, finance, healthcare, marketing, product, UX, HR, education, business…). Each skill has regex aliases, kind (`skill`/`tool`/`technology`), related skills and a family. Short ambiguous labels (e.g. `CAN`, `UDS`, `Power BI`) resolve only through exact-label aliases.

Transferable bridging (`transferable_bridges`): an existing skill bridges to a target skill when they share a family or are explicitly related. Bridges earn partial credit (0.45–0.65) in matching/gap analysis and are always shown with a `why` explanation. The taxonomy also supplies strong action verbs, weak lead-ins, metric detection (with guard against product codes like `F-150`), curated learning resources per family/skill and project-idea templates.

## 7. Industry catalog

`services/industry/catalog.py` — 12 industries, 60 role profiles. Each industry: summary, detection keywords, job families, titles, required/preferred skills, tools, certifications (name, issuer, why, level), experience expectations (summary, typical years by level, notes), emerging technologies, career paths (from, to, typical years, notes), adjacent industries and roles (title, level, description, required/preferred skills, certifications). Module import validates every skill name against the taxonomy and every adjacent industry id. Source metadata (`curated_reference`, basis, reviewed `2026-12`, version) is returned by the API and displayed in the UI. `insight_service.py` generates either a clearly labelled AI insight (only when an LLM is configured and consented) or a deterministic built-in insight, with distinct `source_type`, `source_label`, `generated_by` and disclaimers.

## 8. Job intelligence & explainable matching

**JD parsing** (`jobs/parser.py`) detects section headings (responsibilities / requirements / preferred / company), converts bullets and wrapped lines into qualification items, classifies cue words when no headings exist, matches skills against the taxonomy per section, and extracts minimum years, education level (+ equivalent-experience acceptance), certifications with preferred flag (section- and clause-aware; e.g. “BLS required; ACLS preferred”), seniority from the title and an industry hint.

**Job sources** (`jobs/sources.py`) — `ArbeitnowSource` and `RemotiveSource` adapters: HTML stripped, normalised listings with employer/title/location/type/description/source name/URL/retrieved timestamp/posted date, keyword-relevance ranking, optional location filter (remote roles kept). Failures (timeout, connection, HTTP error, invalid JSON, unexpected shape) raise `JobSourceError` with actionable messages and the API returns HTTP 502 `job_source_error`; the UI recommends manual paste, which never depends on the network. `assess_job_freshness` classifies `active_at_retrieval`, `unverified` (manual), `expired` (valid_through passed), `inaccessible`, and flags stale/potentially outdated listings with retrieval age.

**Explainable matcher** (`jobs/matcher.py`) — eight weighted dimensions summing to 100:

| Dimension | Weight | Evidence produced |
| --- | --- | --- |
| Skills alignment | 24 | 80% matched required + 20% matched preferred, with status and evidence per skill |
| Relevant experience | 18 | evidenced years vs requirement (55%) + coverage of requirements/responsibilities by resume/evidence (45%) |
| Responsibility alignment | 14 | best-matching evidence per responsibility with similarity (concept-aware text similarity; 0.42 similarity = full item coverage) |
| Industry experience | 8 | direct industry match (1.0), adjacent industry (0.55), unrelated (0.25), unknown/neutral; detected industries need real signal (≥3 hits and ≥ half of top score) |
| Tools & technology | 9 | specific tools/technologies named in the JD, inferred evidence 70% |
| Seniority alignment | 7 | job title level vs candidate title/years; 1-level difference earns 75% |
| Education & certifications | 6 | degree level satisfaction / equivalent-experience partial credit + certificate mentions |
| Transferable skills | 14 | direct or bridged (partial credit) skills for required skills, with bridge explanations |

Overall score = weighted sum; label Strong ≥80, Good ≥65, Moderate ≥50, Low below. Confidence reflects how much structure the job yielded **and** how much evidence the resume contains (empty resume → low). Output also contains matched/missing skills, transferable bridges, missing qualifications with importance and reasons, candidate/job snapshots, methodology and disclaimer. `resume_quality` is attached separately as its own score.

## 9. Skills gap & career transition planning

`services/career_service.py`
- `analyze_gap(user_id, industry_id, role)`: resolves target required/preferred skills from role profile + industry profile; evaluates each skill as `have` (strong vs partial for inferred), `transferable` (bridges) or `missing`; readiness = 75% required + 25% preferred with direct 1.0 / transferable 0.5 (0.6 preferred) / missing 0; levels strong/good/building/early with encouraging wording. Produces transferable skills, relevant existing experience (similarity-ranked resume/evidence bullets), recommended technologies, certifications not already held, project ideas, learning resources, target titles and source metadata. Persisted in `gap_reports`.
- `generate_roadmap`: fresh gap analysis → three phases (Days 1–30 Foundations, 31–60 Applied Depth, 61–90 Position & Transition) with typed actions (`learn`, `project`, `certification`, `networking`, `portfolio`, `application`, `interview`), effort hours, reasons, resource links, milestones, notes and disclaimers. Essentials drive Phase 1; optional advantages never precede essentials; networking and application steps are always included. Item completion toggles persist and feed dashboard progress.

## 10. Experience discovery & evidence bank

`services/discovery/engine.py` + `service.py`
- 18 open-ended core questions spanning outcomes, problem solving, measurable results, process improvement, collaboration, tools, compliance, leadership, communication, data, quality, mentoring, initiative, resources, risk, change, outside projects and overlooked skills, plus six adaptive follow-up rules (case detail, people/leadership, tools, improvement impact, stakeholders, metric prompt) and 12 coverage flags computed from the active resume + evidence bank.
- `select_next_question`: follow-ups respond to the latest answer (never chained twice in a row), then prioritise unasked core questions that address uncovered themes, then remaining questions; returns `(None, None)` when exhausted and marks the session completed.
- `respond`: stores the answer, creates proposals (built-in or consent-gated LLM with statement grounding), stores a summary message and the next question in one turn. Proposals are `proposed` only.
- `review_proposal`: approve (with optional edits; category/statement/title/skills/tools/metrics) → creates a `verified` evidence item with `source_type="discovery"`; reject → stored as rejected, never in bank; repeated review → 409.
- Evidence bank: CRUD + filters, automatic skill/tool enrichment from statements and metrics detection. `sync_resume_evidence` mirrors only the active master resume version (replacing prior resume-sourced rows) and leaves discovery/manual items untouched. `get_skill_inventory` combines profile skills, active resume skills/tools (explicit vs inferred) and verified discovery/manual evidence, keeping raw names, sources and the strongest status.

## 11. Resume Studio

`services/studio_service.py`
1. **Target resolution** — role (+ optional industry profile), industry (+ optional role), or saved job (required/preferred skills, responsibilities).
2. **Evidence classification** — target skills split into supported (in inventory), bridges, and keyword gaps (not evidenced). Only directly evidenced skills can be added or highlighted.
3. **Proposal generation** — built-in engine: grounded summary rewrite from resume facts; deterministic bullet rewrites (weak lead-ins like “Responsible for”, “Used …”, “Helped with …”; filler removal); duplicate bullet removal; `add_skill` only for supported skills missing from the listing. Optional LLM (if configured): summary rewrite + up to three most-relevant bullet rewrites, all validated by grounding checks (no new numbers, no new capitalised entities, length limits, no first person, JSON-only) — rejected AI text falls back to deterministic logic. Notes report bullets without metrics, bridges, excluded keywords and free-form instruction limitations.
4. **Review** — accept, accept-with-edit (grounding recomputed against source facts + derived stats when edited; new numbers flagged), reject, reset (restores the original generated text and grounding). Change sets applied are locked (409).
5. **Apply** — requires ≥1 accepted change; copies base structured content, applies rewrites/summary/skill additions then duplicate removals in descending index order, recomputes metrics/accomplishments/stats, renders raw text, re-runs quality, creates a new version (`source="generated"`, `base_version_id` set, generation metadata), makes it active, resyncs evidence if master. Original version is untouched. Returns the new version + updated set.
6. **Exports** — any version can be exported to DOCX or PDF at any time.


### Career-targeted master resume

`services/master_resume_service.py` adds a dedicated master-resume workflow alongside job/role/industry tailoring:
1. **Career direction** - resolves a curated industry/role profile or custom direction label to target skills/tools/certifications/keywords and stores it on the master resume row (`master_direction_json`); no job description is involved.
2. **Preview and confirmed upload** - parses PDF/DOCX/TXT with the existing document pipeline, returns extracted preview + quality + preservation details without writing anything, then stores a confirmed upload with the existing version-record machinery as a new active version. Previous version rows/files are never overwritten or merged; any version can be reactivated/exported via existing endpoints.
3. **Assessment and proposals** - deterministic evidence-grounded assessment (10 evaluation areas + overall alignment) and reviewable change set (`target_type='career_direction'`) split into A) evidence-supported improvements, B) items requiring user confirmation (inferred `confirm_skill` changes + guidance prompts) and C) career development gaps. Never fabricates claims, never converts exposure to expertise, never inserts gaps or unsupported domain claims (e.g. ADAS/autonomous work), and proposes no bullet removals/compression.
4. **Review and iteration** - reuses the existing accept/edit/reject/reset review and apply pipeline; applying creates a new `generated` master version labelled `Master update: <direction>`, resyncs only resume-sourced evidence, preserves discovery/manual evidence, profile, jobs/matches and earlier versions, and allows the next assessment on the new active version or a re-uploaded export.

## 12. AI provider layer

`services/ai/base.py` & `providers.py`
- Catalog: `builtin` (free/local/deterministic), `ollama` (local LLM), `openai_compatible` (external, user key, may cost money).
- `get_ai_settings` merges env overrides for credentials. `public_ai_settings` never exposes keys (only `api_key_set`, `api_key_last4`, `api_key_source`) and includes warnings (consent missing, model missing, key missing).
- `update_ai_settings` validates provider/model/base URL/API key requirements and stores values; `clear_api_key` removes stored keys. Keys ≤512 chars, never logged.
- `build_provider(ai, require_consent=True)`: external providers require consent for data-bearing calls; connectivity tests pass `require_consent=False` because they send only a generic “Reply OK” probe.
- `try_llm_json`: returns `{ok, data, generated_by, note, skipped}`; never raises for provider/consent/parse failures, so services fall back deterministically and surface the reason. HTTP errors are mapped (401/403 key, 402 credits, 404 model, 429 quota, 5xx server, timeouts, connection), and messages never include secrets.
- Timeout is configurable (default 60 s).

## 13. API overview (`/api`)

| Area | Endpoints |
| --- | --- |
| System | `GET /health`, `GET /branding`, `GET /dashboard` |
| Profile | `GET /profile`, `PUT /profile`, `POST /profile/import-from-resume` |
| Resumes | `GET /resumes`, `POST /resumes/upload`, `POST /resumes/from-profile`, `GET /resumes/{id}`, `PATCH /resumes/{id}`, `DELETE /resumes/{id}`, `POST /resumes/{id}/master`, `GET /resumes/{id}/versions/{vid}`, `POST /resumes/{id}/versions/{vid}/activate`, `GET /resumes/{id}/versions/{vid}/export?format=docx|pdf` |
| Evidence | `GET /evidence` (category/status/q/source_type), `POST /evidence`, `PATCH /evidence/{id}`, `DELETE /evidence/{id}`, `GET /skills/inventory` |
| Industry | `GET /industries`, `GET /industries/{id}`, `POST /industries/{id}/insight` |
| Jobs | `GET /jobs`, `POST /jobs`, `POST /jobs/search`, `GET /jobs/{id}`, `DELETE /jobs/{id}`, `POST /jobs/{id}/match` |
| Career | `POST /career/gap-analysis`, `GET /career/gap-reports`, `GET /career/gap-reports/{id}`, `POST /career/roadmaps`, `GET /career/roadmaps`, `GET /career/roadmaps/{id}`, `PATCH /career/roadmaps/{id}/items/{item_id}`, `DELETE /career/roadmaps/{id}` |
| Discovery | `POST /discovery/sessions`, `GET /discovery/sessions`, `GET /discovery/sessions/{id}`, `POST /discovery/sessions/{id}/respond`, `POST /discovery/proposals/{id}/review` |
| Studio | `POST /studio/change-sets`, `GET /studio/change-sets`, `GET /studio/change-sets/{id}`, `PATCH /studio/changes/{id}`, `POST /studio/change-sets/{id}/apply` |
| Master resume | `GET /master-resume`, `PUT /master-resume/direction`, `POST /master-resume/upload-preview`, `POST /master-resume/upload` (requires explicit `confirm`), `POST /master-resume/improvements` |
| Settings | `GET /settings`, `PUT /settings/ai`, `POST /settings/ai/test`, `GET /settings/export`, `POST /settings/delete-data` |

Error format: `{ "detail": "<safe human-readable message>", "code": "<machine code>" }` with 4xx for validation/ownership/conflicts and 500 for unexpected errors (logged without bodies). Static frontend assets and SPA fallback are served by `main.py` when `frontend/dist/index.html` exists.

## 14. Frontend architecture

- `src/App.tsx`: shell (sidebar grouped navigation, engine card, sticky top bar with active provider), route table, app context providing settings/branding refresh.
- `src/api.ts`: fetch wrapper with `ApiError`, JSON helpers, multipart upload and authenticated-less local download helper.
- `src/ui.tsx`: design-system components (Card, Button, Badge, ProgressBar, ScoreRing, Modal, Tabs, Field, ChipsInput, Callout, Toasts, `useAsync`, word-level `DiffText`).
- `src/pages/*`: ten pages matching the product sections. Each page uses `useAsync`/explicit loading states, error banners with retry, empty states with next actions, form validation messages and progress indicators. No page displays static placeholder data. Resume Studio is split into `ResumeStudio.tsx` (mode wrapper: master workflow by default, or tailoring when legacy job/target params are present), `MasterResumeStudio.tsx` (career-targeted master workflow) and `TailorResumeStudio.tsx` (existing job/role/industry tailoring).
- Design system: `src/styles.css` with brand tokens (indigo→violet→cyan gradient, deep-navy sidebar, soft cards), responsive breakpoints (sidebar becomes an overlay drawer under 1040 px), local variable fonts bundled via `@fontsource-variable` (no external font requests).
