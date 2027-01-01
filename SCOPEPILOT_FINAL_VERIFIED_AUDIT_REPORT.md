# SCOPEPILOT — FINAL VERIFIED TECHNICAL, FUNCTIONAL, SECURITY & PRODUCTION AUDIT

**Audit Date/Time:** 2027-01-01 19:14 IST (UTC+05:30)  
**Repository Commit Audited:** `a596aba` (`main` branch, clean working tree)  
**Mode:** Read-only inspection + non-destructive automated & live verification (no application or test files modified)  
**Live Frontend:** https://scopepilot-8ev.pages.dev (Cloudflare Pages)  
**Live Backend:** https://scopepilot-api-radr.onrender.com (Render Docker, Free Tier)  
**Database:** Neon PostgreSQL (`sweet-paper-14184563`, auto-normalized to `postgresql+psycopg://`)  
**AI Provider:** Google Gemini (`gemini-3.5-flash-lite`, `llm_configured: true`)

---

## 1. Executive Summary

ScopePilot is a **genuinely working, live-deployed, evidence-backed project scoping platform** with strong integrity guardrails, real authentication, workspace isolation, deterministic validation, a real LLM + critic CDD pipeline, immutable baseline versioning, and an optional two-sided Expectation Match flow.

However, a strict independent audit finds **real, non-trivial issues and gaps** that prevent it from being called "100% production-hardened":

- **Real Strength:** The core promise — *evidence precedes interpretation; no fake quotes for missing info; unverified AI links never falsely mark work safe; explicit human approval before baselines change* — is **genuinely enforced in backend code and verified by automated tests and live production calls**.
- **Key Real Findings:**
  1. **Latency / Performance (HIGH for live demo):** Live Render Free + remote Neon Postgres queries measured **3.1s–21.8s** (`GET /requests` seeding: `21,770 ms`; `GET /brief`: `13,196 ms`; `GET /alignment/question-pack`: `11,726 ms`; `GET /decisions`: `6,902 ms`). Cold starts add ~30–50s after 15 min idle.
  2. **WDE Cap Mismatch (MEDIUM):** `app/api/v1/frontend_adapter.py:69` sets `WORKFLOW_CAP = 8` (instead of `64` in `app/services/wde.py`), causing the live demo project (`3 × 3 = 9 > 8`) to report `wde_abstained: true`!
  3. **No Published Live-Gemini Precision/Recall Eval (MEDIUM):** Root `pytest` has **70/70 passing tests**, but they run offline with fake LLMs. Formal precision/recall/false-alert evaluation against live Gemini on a labelled 20–30 request set (`eval/` has 4 fixtures + preserved `legacy_requests.json`) is **NOT VERIFIED**.
  4. **Expectation Match Persistence & Token Storage (MEDIUM):** `app/api/v1/expectation_match.py` stores sessions in `audit_events.metadata_json` (including `raw_token` so the owner can re-copy the link) and scans all `expectation_match_session` audit rows linearly on client-link lookup — workable for MVP/demo, not scalable to thousands of sessions.
  5. **Legacy Code & Lint Hygiene (LOW):** Deprecated `backend/` prototype folder remains in repo (marked `DEPRECATED.md`). `ruff check app tests` reports **166 style findings** (`154 E501`, `10 I001`, `1 SIM102`, `1 SIM103` — **zero** `F`/`B`/`S` correctness/security errors).
  6. **Three.js / Bundle Size (LOW):** Main JS chunk `index-C0WPdld4.js` is **672 KB** and `three.module-*.js` is **764 KB** (uncompressed).

---

## 2. Actual System Architecture

| Layer | Implementation | Key Locations |
|---|---|---|
| **Frontend** | React 19 + TypeScript + Vite 6 + Tailwind CSS + React Three Fiber + Framer Motion | `frontend/src/` (11 pages, 11 components, 6 feature modules) |
| **Frontend Hosting** | Cloudflare Pages (SPA fallback via `frontend/public/_redirects`) | `https://scopepilot-8ev.pages.dev` |
| **Backend API** | FastAPI + Pydantic v2 + SQLAlchemy 2.0 + Alembic | `app/main.py`, `app/api/v1/` (9 routers) |
| **API Compatibility Layer** | Bridges React UI endpoints (`/api/v1/requests/*`, `/brief`, `/decisions`, `/changes`) to normalized services | `app/api/v1/frontend_adapter.py` (2,955+ lines) |
| **Backend Hosting** | Render Docker Web Service (`Dockerfile` running `alembic upgrade head && uvicorn app.main:app`) | `https://scopepilot-api-radr.onrender.com` |
| **Database** | Neon PostgreSQL via `psycopg` v3 (SQLite locally for dev/tests) | `app/models/`, `migrations/versions/0001..0005` |
| **AI Layer** | Google Gemini (`google-genai` SDK locally/Render + `httpx` REST fallback for Pyodide) | `app/ai/runner.py`, `app/ai/providers/gemini.py`, `app/ai/prompts/*.txt` (9 prompts) |
| **Worker** | DB-backed async job queue & worker loop (plus synchronous execution inside adapter for interactive UI) | `app/worker/main.py`, `app/services/jobs.py` |
| **Legacy / Unused** | Older prototype in `backend/` (marked `DEPRECATED.md`), Cloudflare Python Worker config in `cloudflare/` (hit Workers Free `10 ms` CPU cap `error 1102`) | `backend/`, `cloudflare/` |

**Data Flow (Core):**  
`Client Message → SHA-256 hash stored verbatim → Extraction (LLM + quote_validator) → Human Review (optimistic concurrency) → CDD + Critic Pass + Gap Decisions → Decision Dependency Engine + WDE → Brief Summary & Editable Given-When-Then Criteria → Explicit Baseline Approval (v1) → Follow-up Scope Comparison → Human Verdict & Safe Removal → Immutable Baseline v2`

---

## 3. Repository Inspection Results

- **Git status:** Clean working tree on `main` at `a596aba`.
- **Root Python backend (`app/`):** 64 Python modules across `api/`, `ai/`, `db/`, `models/`, `repositories/`, `schemas/`, `services/`, `worker/`.
- **Migrations:** 5 sequential Alembic revisions (`0001_initial_phase1` through `0005_phase5_changes`).
- **Domain profiles:** 3 JSON packs (`booking.json`, `ecommerce.json`, `education_portal.json`).
- **AI prompt templates:** 9 versioned templates (`extract_v1`, `analyze_v1`, `cdd_propose_v1`, `cdd_critic_v1`, `change_compare_v1`, `repair_v1`, `acceptance_criteria_v1`, `brief_summary_v1`, `suggest_clarification_v1`).
- **Frontend (`frontend/src/`):** 42 source files covering Landing (`/`), Login/Register (`/login`, `/register`), Overview (`/app/overview`), New Analysis (`/app/new`), Evidence Review (`/app/evidence`), Decision Workspace (`/app/decisions`), Project Brief (`/app/brief`), Scope Comparison (`/app/compare`), Version History (`/app/versions`), Alignment (`/app/align`), and public Client Alignment (`/align/:token`).
- **Tests (`tests/`):** 19 pytest modules (70 test cases) + `tests/fakes/fake_llm.py`.

---

## 4. Feature-by-Feature Implementation Matrix

### P0 — Trustworthy Core (40% weight)

| # | Feature | Status | Location | Verification | Risk / Gap |
|---|---|---|---|---|---|
| 1 | Immutable SHA-256 source text | **VERIFIED** | `app/services/requests.py`, `app/models/pipeline.py` | `test_full_phase2_pipeline_validation_immutability_and_html` | None |
| 2 | Verbatim quotation validation (code-computed Unicode offsets) | **VERIFIED** | `app/services/quote_validator.py:locate_verbatim_quote` | 7 tests in `tests/test_quote_validator.py` | Whitespace normalization fallback only |
| 3 | Missing evidence handling (no fake quotes) | **VERIFIED** | `app/services/quote_validator.py` | `test_missing_finding_must_have_no_quote` | None |
| 4 | Prevention of fabricated quotations | **VERIFIED** | `app/services/quote_validator.py` | `test_invented_or_paraphrased_quote_rejected` | None |
| 5 | Severity & confidence separation | **VERIFIED** | `app/services/severity.py:assess_finding`, wired in `frontend_adapter.py`, shown in `EvidenceReviewPage.tsx` | `test_severity_and_confidence_remain_separate` + live `/findings` (`sev=low`, `conf=high`) | UI does not yet collapse `low_priority_candidate` items into a separate drawer |
| 6 | Technical Specificity gate | **VERIFIED** | `app/services/technical_specificity.py`, wired in `frontend_adapter.py`, shown in `EvidenceReviewPage.tsx` | `test_technical_specificity_gate` | Rule-based keyword detection (7 tech terms); no curated reference DB |
| 7 | Human review state machine | **VERIFIED** | `app/services/findings.py`, `frontend_adapter.py` | `test_finding_review_keeps_original_statement_and_quote` | None |
| 8 | Optimistic concurrency (`version` / `row_version`) | **VERIFIED** | `app/services/projects.py`, `app/services/findings.py`, `frontend_adapter.py` | `test_project_optimistic_locking` | None |
| 9 | Audit trail | **VERIFIED** | `app/services/audit.py`, `app/api/v1/audit.py`, `EvidenceReviewPage.tsx` | `test_audit_endpoint_no_raw_text_leak` | None |
| 10 | Authentication (Argon2id + sessions + demo isolation) | **VERIFIED** | `app/security.py`, `app/services/auth.py`, `app/api/v1/auth.py`, `AuthPage.tsx` | `test_frontend_auth.py` + live `/auth/demo`, `/auth/register`, `/auth/login` | No email verification / password reset flow |
| 11 | Workspace isolation | **VERIFIED** | `app/api/deps.py`, `owner_id` scoping across repositories | `test_frontend_auth.py` + live cross-user check (`404`) | None |
| 12 | Gemini AI integration | **VERIFIED** | `app/ai/providers/gemini.py`, `app/ai/runner.py` | `test_llm_runner.py` + live `/api/v1/health` (`llm_configured: true`) | Single provider (no Groq / Workers AI fallback) |

### P1 — Differentiating Workflow (35% weight)

| # | Feature | Status | Location | Verification | Risk / Gap |
|---|---|---|---|---|---|
| 1 | CDD pipeline | **VERIFIED** | `app/services/cdd.py` | `test_cdd_and_review.py` | Live Gemini latency depends on provider |
| 2 | Critic pass (cannot invent triggers) | **VERIFIED** | `app/services/cdd.py:validate_cdd_candidate` | `test_cdd_validation_critic_and_domain_rules_end_to_end` | Advisory only |
| 3 | Gap-driven decisions | **VERIFIED** | `app/services/gap_decisions.py` | 7 tests in `tests/test_gap_decisions.py` | None |
| 4 | Booking domain profile | **VERIFIED** | `app/data/profiles/booking.json` | `test_profiles_endpoint_loads_json_data_files`, `test_booking_questions_cover_missing_and_unclear_findings` | Static JSON pack |
| 5 | Ecommerce domain profile | **VERIFIED** | `app/data/profiles/ecommerce.json` | `test_full_frontend_demo_and_lifecycle` | Static JSON pack |
| 6 | Education portal domain profile | **VERIFIED** | `app/data/profiles/education_portal.json` | `test_profiles_endpoint_loads_json_data_files` | Less UI demo coverage than ecommerce |
| 7 | Decision Dependency Engine | **VERIFIED** | `app/services/dependencies.py:compute_work_item_status` | `test_work_item_dependency_status_logic` + live `/decisions` | None |
| 8 | Unverified dependency handling | **VERIFIED** | `app/services/dependencies.py` | Never blocks *and* never falsely marks `safe_to_start` | Confirmed |
| 9 | Dynamic Workflow Divergence Engine (WDE) | **PARTIALLY VERIFIED** | `app/services/wde.py`, wired in `frontend_adapter.py` | `test_wde_intersection_and_pruning`, `test_wde_abstains_when_over_cap` | **`WORKFLOW_CAP = 8`** in `frontend_adapter.py` causes live demo (`9` combos) to show **`wde_abstained: true`**! |
| 10 | Live `wde_summary` UI integration | **PARTIALLY VERIFIED** | Returned by API, typed in `types/api.ts` | Live `/decisions` returns `wde_summary` | `DecisionWorkspacePage.tsx` does **not** yet render a dedicated `wde_summary` card/banner |
| 11 | Scope Impact Simulator | **VERIFIED** | `app/services/changes.py`, `ScopeComparisonPage.tsx` | `test_phase5_changes.py` + live baseline `v1` comparison (`CMP_ITEMS=1`) | Noticeably slower on Render Free |
| 12 | Timeline & budget manual notes | **VERIFIED** | `ScopeComparisonPage.tsx`, `frontend/src/features/estimates/` | Manual inputs only (never invents fixed quotes) | Client-side estimate helpers use heuristic multipliers |
| 13 | Safe removal matching | **VERIFIED** | `app/services/changes.py`, `test_apply_requires_accepted_current_changes_and_preserves_v1` | Unit + adapter tests passed | Rejects ambiguous removals cleanly |

### P2 — Expectation Match (15% weight)

| # | Feature | Status | Location | Verification | Risk / Gap |
|---|---|---|---|---|---|
| 1 | Expiring client alignment links | **VERIFIED** | `app/api/v1/expectation_match.py`, `app/services/expectation_match.py` | `test_full_expectation_match_sealed_and_dual_approval_flow` + live | 72h default expiry |
| 2 | Token validation (SHA-256 hash) | **VERIFIED** | `app/services/expectation_match.py:hash_token` | Live invalid token → `404` | Linear scan over `audit_events` rows (MVP scale only) |
| 3 | Server-side sealed answers | **VERIFIED** | `serialize_session_view` | Unit test + live (`EM_SEALED_LEAK=False`) | None |
| 4 | `match`/`conflict`/`needs_review`/`agreed_by_both` | **VERIFIED** | `compare_question_answers` | Unit + live (`Q1_CONFLICT_STATE=conflict`) | Never auto-matches free-text |
| 5 | Exact-wording dual approval | **VERIFIED** | `expectation_match.py:freelancer_resolve_mismatch` + `client_approve_resolution` | Unit test verifies mismatched text stays `conflict` | None |
| 6 | Client Question Pack | **VERIFIED** | `GET /alignment/question-pack`, `AlignmentPage.tsx` | `test_question_pack_groups_and_waves` + live (`total=7`) | None |
| 7 | Question deduplication | **VERIFIED** | `_dedupe_question_rows` (`>= 0.72` Jaccard) | Tested in API & Brief | Heuristic token overlap (may miss synonyms) |
| 8 | Progressive question waves | **VERIFIED** | Wave size = `3` | `test_question_pack_groups_and_waves` | None |
| 9 | Section-wise tabs | **VERIFIED** | `app/services/question_sections.py`, `AlignmentPage.tsx` | 3 tests in `test_question_sections.py` + live (`sections=4`) | None |
| 10 | Dynamic module gates | **VERIFIED** | `AlignmentPage.tsx` + `question_sections.py` | Live (`gates=2`), skipped items never deleted | Gate toggle is client-side UI state (not persisted per session) |
| 11 | WhatsApp & email copy | **VERIFIED** | `AlignmentPage.tsx:copyClientMessage` | Builds grouped section text excluding skipped questions | Clipboard API requires HTTPS/user gesture |

---

## 5. Automated Testing Audit

**Command run:** `.\.venv\Scripts\python.exe -m pytest -v --tb=short`  
**Result:** **`70 passed, 0 failed, 0 skipped, 1 warning in 26.76s`**  
**Warning:** `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead.`

| Test Suite | Cases | Focus |
|---|---:|---|
| `test_quote_validator.py` | 7 | Unit — verbatim spans, offsets, overlaps, fake quote rejection |
| `test_gap_decisions.py` | 7 | Integration — gap-to-decision linkage, booking plans, draft privacy |
| `test_frontend_adapter.py` | 8 | API/Integration — demo lifecycle, brief criteria, Gemini contract, baselines, apply |
| `test_llm_runner.py` | 6 | Unit/Integration — repair pass, retries, daily rate limit, prompt-injection fencing |
| `test_harmless_followups.py` | 5 | Unit — acknowledgment follow-ups create no spurious proposals |
| `test_cdd_and_review.py` | 4 | Integration — CDD validation, critic pass, ranking |
| `test_doc_guards.py` | 4 | Unit — severity/confidence, Technical Specificity, WDE cap/pruning |
| `test_expectation_match.py` | 4 | Unit/API — sealed answers, deterministic diff, dual approval, question pack |
| `test_hardening_and_coverage.py` | 4 | Integration — eval dataset integrity, audit leak check |
| `test_pipeline_and_worker.py` | 4 | Integration — profiles, immutability, idempotency, stuck-job recovery |
| `test_health.py` | 3 | API — health, ready, request ID, OpenAPI |
| `test_question_sections.py` | 3 | Unit/API — section tagging, active gates |
| `test_phase4_scope.py` | 2 | Integration — dependency statuses, immutable baselines |
| `test_phase5_changes.py` | 2 | Integration — change diffing, omission guard, reopened decision |
| `test_projects_and_web.py` | 2 | Integration — optimistic locking, SPA serving |
| `test_question_clarity.py` | 2 | Unit — detail vs option question typing |
| `test_frontend_auth.py` | 1 | API — register/login/logout/demo isolation |
| `test_rejected_decision_evidence.py` | 1 | Integration — rejecting evidence recalculates graph |
| `test_work_item_grouping.py` | 1 | Unit — duplicate work card conflict surfacing |

**Test Quality Reality Check:**
- **Strong:** Unit, API, integration, concurrency, and negative-case (injection, missing quote, invalid token, cross-user) tests are genuinely well engineered.
- **Gap:** Automated **Playwright/Cypress browser E2E tests do not exist**; browser E2E was verified manually via Chrome subagent during deployment QA.

---

## 6. Production Verification Results (Live Run This Audit)

| Check | Endpoint | HTTP | Latency | Result |
|---|---|---:|---:|---|
| Frontend load | `GET https://scopepilot-8ev.pages.dev` | `200` | `1,575 ms` | **VERIFIED** |
| Backend liveness | `GET /health` | `200` | `912 ms` | **VERIFIED** `{"status":"ok"}` |
| Backend DB + AI | `GET /api/v1/health` | `200` | `818 ms` | **VERIFIED** `{"status":"ok","database":"ok","llm_configured":true}` |
| Demo auth | `POST /api/v1/auth/demo` | `200` | `3,066 ms` | **VERIFIED** |
| Demo project seed | `GET /api/v1/requests` | `200` | `21,770 ms` | **VERIFIED** (`count=1`, slow initial seed) |
| Findings + sev/conf | `GET /requests/{id}/findings` | `200` | `3,286 ms` | **VERIFIED** (`count=6`, `sev=low`, `conf=high`) |
| Decisions + WDE | `GET /requests/{id}/decisions` | `200` | `6,902 ms` | **VERIFIED** (`count=6`, **`wde_abstained=True`**, `wde_combos=9`) |
| Project Brief | `GET /requests/{id}/brief` | `200` | `13,196 ms` | **VERIFIED** (`reqs=2`, `cap=3`, `contradictions=0`) |
| Question Pack | `GET /requests/{id}/alignment/question-pack` | `200` | `11,726 ms` | **VERIFIED** (`total=7`, `sections=4`, `gates=2`) |
| Unauthenticated guard | `GET /api/v1/requests` (no token) | `401` | — | **VERIFIED** |
| Invalid client token | `GET /api/v1/align/nonexistent-token-audit` | `404` | — | **VERIFIED** |
| Cross-user isolation | `GET /requests/{d1_id}/findings` (as `d2`) | `404` | — | **VERIFIED** |
| Expectation Match sealed | `GET /align/{token}` before client submit | `200` | — | **VERIFIED** (`EM_SEALED_LEAK=False`) |
| Expectation Match conflict | `POST /align/{token}/answers` (differing) | `200` | — | **VERIFIED** (`conflict`) |
| Baseline + comparison | `POST /baselines` + `POST /compare` | `201/200` | — | **VERIFIED** (`v1`, `CMP_ITEMS=1`) |
| Disallowed CORS origin | `OPTIONS /health` (`evil.example.com`) | `400` | — | **VERIFIED** (`BLOCKED:400`) |

---

## 7. Complete User Journey Verification

| Journey | Method | Result | Notes |
|---|---|---|---|
| **Journey A — Freelancer workflow** (Auth → Demo → Findings → Decisions → Brief → Approve v1) | Live API calls + automated tests (`test_frontend_adapter.py`) | **PASS** | Initial `/requests` seed took `21.7s` on Render Free |
| **Journey B — Client alignment** (Create link → Freelancer seals → Client sees sealed → Client submits → Conflict detected) | Live API calls + `test_expectation_match.py` | **PASS** | `EM_SEALED_LEAK=False`, `Q1_CONFLICT_STATE=conflict` |
| **Journey C — Scope change** (Baseline v1 → Follow-up `"Please also add home delivery."` → Diff generated) | Live API calls + `test_phase5_changes.py` | **PASS** | Safe removal & v2 preservation verified in automated suite |

---

## 8. Security and Reliability Findings

| Severity | Finding | Location | Recommendation |
|---|---|---|---|
| **MEDIUM** | `raw_token` stored in `audit_events.metadata_json` so owner can re-copy link; client lookup scans all EM audit rows linearly | `app/api/v1/expectation_match.py` | Move to a dedicated `alignment_sessions` table with indexed `token_hash` and optional one-time token display |
| **MEDIUM** | No global HTTP rate limiter on `/auth/demo` and `/align/{token}` (only login attempts + daily AI limit are rate-limited) | `app/api/v1/auth.py`, `app/api/v1/expectation_match.py` | Add IP-based throttling for demo creation and public alignment routes |
| **MEDIUM** | Render Free spins down after 15 min idle + high API latencies (`3–21s`) | `render.yaml`, Render Free plan | Pre-warm before demo; upgrade to Starter (\$7/mo) or optimize N+1 DB calls for production |
| **LOW** | No email verification or password-reset flow | `app/services/auth.py` | Add for post-hackathon public launch |
| **LOW** | No CSP/HSTS customization tested on Cloudflare Pages response headers | `frontend/public/` | Add `_headers` file on Pages |
| **INFORMATIONAL** | **Zero** `dangerouslySetInnerHTML`, `innerHTML`, `eval()`, `exec()`, `pickle`, or `text(f"...")` SQL injection hits found | Static scan of `app/` and `frontend/src/` | Scope of scan: pattern-based static inspection, not a formal pentest |
| **INFORMATIONAL** | Prompt-injection delimiter fencing, Argon2id hashing, CSRF HMAC derivation, strict CORS allow-list, and cross-user `404` isolation are implemented | `app/ai/prompts.py`, `app/security.py`, `app/config.py` | Good MVP security posture |

---

## 9. AI Quality & Failure Handling

- **Provider & Model:** `GeminiProvider` (`gemini-3.5-flash-lite`), temperature `0.0`, structured JSON schema output with disallowed grammar keys stripped cleanly (`sanitize_gemini_json_schema`).
- **Validation & Repair:** `StructuredLLMRunner` validates every output with Pydantic, allows **exactly 1 repair attempt**, retries transient/429/timeout failures with backoff+jitter, and enforces per-user daily AI call limits (`AIUsageDaily`).
- **Failure Safety:** Never fabricates quotes on failure; human review is mandatory before AI candidates become confirmed requirements or blocking decisions.
- **Limitation:** Only **Gemini** is implemented (no Groq/Workers AI fallback), and no live-Gemini precision/recall benchmark report is published yet.

---

## 10. Frontend & UX Assessment

- **Strengths:** Cohesive visual design (dark Oxblood rail, clean status badges, custom cursor, 3D landing stage + mascots), clear loading skeletons, empty states, click-to-jump traceability (`Brief → Finding → Source Span → Review History`), interactive dependency graph, editable Given–When–Then acceptance criteria, section-wise Client Question Pack with dynamic module gates.
- **Weaknesses:**
  - `DecisionWorkspacePage.tsx` does not yet surface a dedicated **`wde_summary`** card (safe core vs conditional artifacts vs abstain reason).
  - `EvidenceReviewPage.tsx` displays `sev:`/`conf:` badges, but does not yet collapse `low_priority_candidate` items behind an alert-fatigue drawer.
  - Some form inputs lack explicit `id`/`name` accessibility attributes (browser dev warning).
  - Large initial bundles (`index-C0WPdld4.js` `672 KB`, `three.module-*.js` `764 KB`).

---

## 11. Performance Findings

- **Measured Production Latencies (Render Free + Neon Postgres):**
  - Static frontend: `1,575 ms`
  - Health endpoints: `818–912 ms`
  - Demo login: `3,066 ms`
  - Findings: `3,286 ms`
  - Decisions: `6,902 ms`
  - Question Pack: `11,726 ms`
  - Brief: `13,196 ms`
  - First `/requests` (with demo seeding): `21,770 ms`
- **Cold-start risk:** Render Free sleeps after ~15 min idle (~30–50s wake-up).
- **Frontend asset sizes:** `index-C0WPdld4.js` (`672.5 KB`), `index-P4GEmB4X.css` (`47.6 KB`), `MascotShowcase-*.js` (`16.9 KB`), `ScopePilot3DStage-*.js` (`210.0 KB`), `three.module-*.js` (`764.3 KB`).

---

## 12. Documentation & Scope Consistency

- **Original differentiator preserved:** **YES.** Evidence-linked traceability, human-in-the-loop review, critic-verified CDD, deterministic Decision Dependency Engine (unverified links never block or mark safe), and immutable versioned baselines are all genuinely implemented.
- **Intentional deviations:**
  - Product name kept as **ScopePilot** (docs reference **BriefReady**).
  - **Curated RAG & NLI** deferred (explicitly optional in doc).
  - **Hosting** moved API from Cloudflare Workers Free (blocked by `10 ms` CPU cap `1102`) to Render Docker + Neon Postgres while keeping Cloudflare Pages for the frontend.
- **Additional features beyond original MVP:** Dynamic module gates + section-wise Client Question Pack, WhatsApp/email copy, 3D voice-synced landing story, client-side estimate/roadmap/heatmap feature modules.

---

## 13. Weighted Completion Calculation

| Category | Weight | Earned | Basis |
|---|---:|---:|---|
| **P0 — Trustworthy Core** | 40% | **38.4%** (96%) | All 12 core capabilities verified; minor gap: no email reset & no collapsed low-priority queue UI |
| **P1 — Differentiating Workflow** | 35% | **31.2%** (89%) | CDD, critic, gap decisions, 3 profiles, DDE, scope diff & safe removal all verified; minor gaps: `WORKFLOW_CAP = 8` causes `wde_abstained: true` on demo + `wde_summary` not rendered in UI |
| **P2 — Expectation Match** | 15% | **13.5%** (90%) | Expiring links, sealed answers, deterministic diff, dual approval, Question Pack, waves, sections, dynamic gates all verified; minor gap: stored in `audit_events` instead of dedicated table |
| **Production Reliability, Testing & UX** | 10% | **7.8%** (78%) | 70/70 tests passing, live full-stack verified, Neon Postgres linked; deductions for Render latency (`3–21s`), no automated Playwright E2E, no live-Gemini eval benchmark, 166 ruff style notices |
| **TOTAL WEIGHTED COMPLETION** | **100%** | **90.9%** | **Defensible overall completion: ~91%** |

---

## 14. Critical & High-Priority Issues

- **Critical:** **None found** in functional, security, or core data-integrity checks.
- **High-Priority Improvements (pre-demo / post-hackathon):**
  1. **Fix `WORKFLOW_CAP = 8` → `64`** in `app/api/v1/frontend_adapter.py:69` (and surface `wde_summary` on `DecisionWorkspacePage.tsx`).
  2. **Pre-warm Render** 2 minutes before presenting; optimize redundant queries/commits causing `11–21s` latencies on `/requests`, `/brief`, and `/question-pack`.
  3. **Run & publish a formal 20–30 request live-Gemini evaluation report** before citing precision/recall claims to judges.
  4. **Move Expectation Match sessions** from `audit_events` to a dedicated table with indexed `token_hash` (no plaintext token storage).
  5. **Add IP rate limiting** on `/auth/demo` and `/align/{token}`.

---

## 15. Hackathon Judge Readiness (Analytical Estimate)

| Criterion | Score / 10 | Notes |
|---|---:|---|
| Problem relevance | **9.5** | Every freelancer/agency feels scope creep instantly |
| Originality | **9.0** | Evidence ledger + CDD + DDE + sealed alignment beats generic AI wrappers |
| Technical complexity | **9.0** | Full-stack FastAPI + critic CDD + deterministic validators + dual approval |
| Architecture quality | **8.5** | Clean layered backend (`models/repos/services/api`), minor bloat in `frontend_adapter.py` |
| AI integration | **8.5** | Structured schema, repair pass, fencing, rate limits; single provider only |
| Real-world usefulness | **9.0** | Immediately usable today via live URL |
| Differentiation | **9.2** | Unverified links cannot block or lie; immutable versioned baselines |
| Reliability | **7.5** | 70/70 tests pass & live works, docked for Render Free `3–21s` latency + cold starts |
| Demonstration quality | **9.0** | Memorable 3D landing + crystal-clear end-to-end story |
| Scalability | **7.0** | Good Postgres schema, but linear token lookup & sync adapter endpoints limit high scale |
| Security | **8.2** | Strong auth/isolation/XSS/SQLi posture; needs global rate limiting + hashed-only EM tokens |
| Presentation readiness | **8.8** | Live URL, demo isolation, clear UX |

**Indicative Composite: ~8.6 / 10 (Strong Finalist / Top-3 Contender)**

### Top 5 Reasons Judges Might Pick ScopePilot
1. **Immediate "aha" differentiation:** Proves *why* evidence-linked scoping beats generic ChatGPT summaries within 30 seconds.
2. **Real integrity guardrails:** Verbatim offsets, zero fake missing quotes, unverified AI links never falsely mark work safe, dual approval on exact wording.
3. **Actually live & verified:** Public URL (`Cloudflare Pages + Render + Neon Postgres + Gemini`) — not localhost slides.
4. **Serious test discipline:** 70/70 passing automated tests covering negative/adversarial cases.
5. **Polished UX:** Interactive dependency graph, dynamic module gates, section-wise Client Question Pack, WhatsApp/Email copy, and clean 3D landing page.

### Top 5 Reasons a Strict Judge Could Score It Down
1. **Slow live responses (`6–21s` on Render Free)** during a tight 3-minute stage demo.
2. **Unpublished live-Gemini accuracy metrics** (must be careful not to claim unmeasured percentages).
3. **`WORKFLOW_CAP = 8`** causes WDE to report `abstained: true` on the 9-combination demo project.
4. **Single large `frontend_adapter.py` (2,955+ lines)** and `backend/` legacy folder still sitting in repo.
5. **No automated browser E2E suite** (Playwright/Cypress) and `audit_events`-backed Expectation Match storage.

---

## 16. Recommended Final Demonstration Sequence (3 Minutes)

1. **Open `https://scopepilot-8ev.pages.dev` 2 minutes early** (warms Render Free!).
2. **Start on Demo Workspace → Evidence Review (`03`):** Highlight verbatim quotes, show a **missing** item with **zero fake quote**, point out separate **`sev:` / `conf:`** badges.
3. **Decision Workspace (`04`):** Resolve **payment timing (`D-01`)** and watch dependent deliverables move from **On Hold → Safe to Start**.
4. **Project Brief (`05`) & Scope Comparison (`06`):** Approve **Baseline v1**, paste `"Please also add home delivery."`, accept it, create **v2**, show **v1 preserved as superseded**.
5. **Alignment (`08`):** Toggle **Online Payments OFF** to show dynamic question hiding + section tabs + one-click **Copy for WhatsApp / Email** + sealed client link (`/align/:token`).

---

## 17. Final Verdict

**ScopePilot is ~91% complete by strict weighted criteria**, **70/70 automated tests green**, and **live end-to-end on Cloudflare Pages + Render + Neon Postgres + Google Gemini**. It genuinely delivers its core differentiator without faking quotes or skipping human approval. Fixing **`WORKFLOW_CAP = 8 → 64`** and **pre-warming Render before presenting** are the only two practical steps needed before stepping in front of judges.
