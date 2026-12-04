# Contribution Log — Premswaroop

**Workstream:** AI and ML
**Branch:** `feature/task-2-intelligence` (follow-ups: `feature/task-2-intelligence-followup`, `feature/task-2-intelligence-api-integration`, `feature/task-2-intelligence-verify-run`, `feature/task-2-phase6-integration`)
**Owned areas:** LLM wrapper, PII redaction, substitution ranking, explanations,
leak tests, mock send channel, effort metrics.

## Individual contributions

| Date | Task | Branch | Commit | Tests and results | Notes |
|---|---|---|---|---|---|
| 2026-12-04 | Implemented AI/ML module: `RedactionPipeline` (tokenize/restore PII; leak check helper), `LLMProvider` interface with deterministic `MockProvider` default + optional OpenAI-compatible provider + cache/fallback, attendance risk metrics/scoring and intervention suggestions, substitution ranking with eligibility gates and explainable score components, explanation builder, parent-message drafting (EN/KN/HI templates, redaction-aware), parent-query triage (rule-based taxonomy/priority/safety overrides), mock send channel (record-only), and admin-effort metrics. Added unit tests across AI modules. | `feature/task-2-intelligence` | `13a77a9` | Not run at commit time (only Windows Store Python alias stub present). | Designed for no raw PII to provider, deterministic mock mode, evidence-backed explanations, and mock-only sends. |
| 2026-12-04 | Added Task 1 integration service builders (`build_attendance_warning_suggestion`, `build_substitution_suggestion`, `build_parent_teacher_communication`) and provider payload leak-prevention tests. | `feature/task-2-intelligence-followup` | `18a22ac`, `d61e054` | Not run at commit time (no Python runtime installed yet). | Supports approval-first parent-teacher AI communication. |
| 2026-12-04 | Added mountable FastAPI AI router (`backend/app/ai/router.py`) and stateless API smoke tests (`backend/tests/test_ai_api.py`). | `feature/task-2-intelligence-api-integration` | `799f2bf`, `0d2136d` | Not run at commit time (no Python runtime installed yet). | Integration handoff for Task 1 platform mount. |
| 2026-12-05 | Phase 5 verification: ran checks on Python 3.15 runtime, fixed AI lint issues, and documented `opentelemetry-api<1.46` local compatibility pin for FastAPI `TestClient`. | `feature/task-2-intelligence-api-integration` | `b311141` | `ruff check .` passed; `pytest -q` passed (`36 passed, 1 warning`) after local `opentelemetry-api<1.46` downgrade. | Recorded in Phase 5 branch prior to Task 1 integration. |
| 2026-12-05 | Phase 6 integration: mounted `ai_router` into `backend/app/api/v1/__init__.py` and added DB-backed approval-creating endpoints (`evaluate-and-create`, `suggest-and-create`, `communicate-and-create`) in `backend/app/ai/router.py`. | `feature/task-2-phase6-integration` | `5125a0c` | Verified in Phase 7 below. | Wired AI builders into Task 1 models, shared `Suggestion`/`MessageDraft` approval workflow, and append-only audit log. |
| 2026-12-05 | Phase 7 verification & fixes: fixed `MessageDraft.translation_review_status` constraint mapping (`unreviewed`/`reviewed`), added missing `db.flush()` before `audit.record()` in `suggest_and_create_substitution`, aligned substitution candidate payload fields (`is_free`, `subject_qualified`, `current_weekly_periods`, `creates_clash`, `staff_name`) and time-window overlap check with `scoring.py`, returned `redacted_text` from `triage_parent_query`, and added DB-backed integration tests (`backend/tests/test_ai_integration.py`) covering RBAC, approval execution, and provider leak checks. | `feature/task-2-phase6-integration` | `74345e1` | `.\.venv\Scripts\python.exe -m ruff check .` passed (`All checks passed!`); `.\.venv\Scripts\python.exe -m pytest` passed (`103 passed, 1 warning`; `StarletteDeprecationWarning` on `httpx`/`testclient`). Frontend: `npm run lint` and `npm run typecheck` passed; `npm run build` failed on Node `v20.18.0` (`require(esm)` in `@tailwindcss/node` requires Node `^20.19.0 \|\| ^22.13.0 \|\| >=24`). | Local `backend/.venv` pinned `opentelemetry-api==1.45.3` (`<1.46.0`) to resolve `fastapi==0.165.1` `get_logger()` `TypeError`. |
| 2026-12-05 | Completed remaining Task 2 intelligence & contract endpoints (`docs/api-contract.md` §§6–10): added deterministic room/staff clash detection + ranked resolution options (`detect_resource_clashes`, `build_resource_clash_suggestion`) and daily digest ranking (`rank_daily_digest`) in `scoring.py`/`service.py`; extracted shared DB-to-AI helpers (`db_helpers.py`); added `contract_router.py` implementing `GET /attendance/warnings`, `GET /attendance/warnings/{id}`, `GET /substitutions/{slot_id}/candidates`, `POST /substitutions/{slot_id}/suggest`, `GET /resources/clashes`, `POST /resources/clashes/{id}/suggest`, `POST/GET /parents/drafts`, `POST /parents/drafts/{id}/send`, `POST/GET /parents/queries`, and `GET /digest` mounted in `backend/app/api/v1/__init__.py`; added unit + contract integration tests (`test_scoring.py`, `test_contract_intelligence.py`). | `feature/task-2-phase6-integration` | `8144d7b`, `d1f46ff` | `.\.venv\Scripts\python.exe -m ruff check .` passed (`All checks passed!`); `.\.venv\Scripts\python.exe -m pytest` passed (`110 passed, 1 warning`). | All Workstream 2 deliverables and documented intelligence endpoints now implemented and tested; KN/HI draft review handoff to Lahari remains marked `unreviewed`. |
| 2026-12-05 | Hardened `/api/v1/ai/*` RBAC and privacy checks: added `require_roles(...)` across all 8 utility endpoints in `backend/app/ai/router.py`, marked `POST /api/v1/ai/mock-send` deprecated (`Deprecation: true`) and approval-gated via `approval_service.execute`, made `known_names` redaction and `contains_raw_pii()` case-insensitive in `backend/app/ai/redaction.py`, and added 401/403 RBAC, `/parent-message/draft`, `/parent-query/triage`, `/effort/estimate`, `edit`/`reject` approval, `404` negative-path, staff-clash, `OpenAICompatibleProvider`, `ADDRESS` redaction, and triage PII leak tests (`test_ai_api.py`, `test_contract_intelligence.py`, `test_communication.py`, `test_redaction.py`, `test_leak_prevention.py`). | `feature/task-2-phase6-integration` | RBAC & test hardening commit | `.\.venv\Scripts\python.exe -m ruff check .` passed (`All checks passed!`); `.\.venv\Scripts\python.exe -m pytest -v` passed (`124 passed, 1 warning`). | `ruff format --check .` remains failing on 18 AI files due to existing BOM/line-wrapping formatting (cosmetic cleanup skipped). |

## Shared work

The initial repository scaffold, architecture notes, API contract draft, and
documentation structure were created as a shared team baseline before task work
began. They are not attributed to this member individually.

Wiring `ai_router` and `ai_contract_router` into `backend/app/api/v1/__init__.py`
crosses into Task 1's router index and should be acknowledged by Naveen during
branch integration.

## Remaining work

- Coordinate with Naveen on pinning `opentelemetry-api>=1.44.0,<1.46.0` (or compatible `fastapi`) in `backend/pyproject.toml` and merging `feature/task-2-phase6-integration` when authorized.
- Handoff Kannada (`kn`) and Hindi (`hi`) parent message templates/drafts to Lahari for native/governance review (all DB drafts default to `translation_review_status="unreviewed"`).
- Proceed to project-wide next steps (`task-split.md` Sections 5, 6, 8):
  - **Task 3 (Dhaatri, Frontend & UX):** Replace scaffold `frontend/app/page.tsx` with the Next.js UI connected to `/api/v1` and `/api/v1/ai/*` (upgrade Node to `>=20.19.0` / `>=22.13.0` for `npm run build`).
  - **Task 4 (Lahari, Product & Governance):** Complete QA execution log, privacy/RBAC verification, and demo script on the integrated stack.

## Notes

- Keep entries factual and verifiable against commits and executed commands.
- Distinguish shared deliverables from individual work.
- Report model output quality honestly; KN/HI content remains unreviewed until signed off.
