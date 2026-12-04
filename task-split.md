# Task Split

## 1. Project overview

**Project:** Smart School Management and Intervention Assistant
**Working product name:** School Ops Copilot

The product is a human-in-the-loop operations assistant for schools. It detects
operational issues from attendance and timetable data, drafts a suggested action,
and places it in an Approval Inbox. A staff member approves, edits, or rejects
the suggestion before anything is sent or changed. Every suggestion carries an
explanation, and every decision is recorded in an append-only audit log.

**Primary outcome:** less administrative effort, with every action traceable to
a human decision.

**Constraints and assumptions**

- Synthetic data only; attendance and timetable data via CSV import.
- No real message sending; a mock channel records outbound messages.
- Human approval is mandatory for every action.
- PII must be redacted before any LLM call.
- Stack: Next.js frontend, FastAPI backend, SQLite for development
  (Postgres-compatible models), optional hosted LLM with an offline mock default.
- Deadline and deployment target are not confirmed. Scope below is sized for a
  24-hour hackathon and can be adjusted with team approval.

## 2. Team roster

| Member | Workstream | Primary branch |
|---|---|---|
| Naveen | Backend and platform | `feature/task-1-platform` |
| Premswaroop | AI and ML | `feature/task-2-intelligence` |
| Dhaatri | Frontend and UX | `feature/task-3-experience` |
| Lahari | Product, content, and governance | `feature/task-4-governance` |

## 3. Workstream 1 — Backend and platform (Naveen)

**Objective:** Provide the platform spine: storage, roles, approval workflow,
audit trail, and APIs that every other workstream builds on.

**Deliverables**

1. SQLAlchemy models and database initialization for users, roles, staff,
   students, classes, rooms, timetable slots, attendance records, suggestions,
   audit events, message drafts, and imports.
2. Seed script that creates a reproducible synthetic demo school, including
   students, staff, timetable, and attendance history.
3. CSV import endpoints for attendance and timetable files, with row validation
   and a summary report of accepted and rejected rows.
4. Authentication with hashed passwords and JWT access tokens.
5. Role-based access control for at least: administrator, coordinator,
   counselor, and teacher. Server-side enforcement on every protected route.
6. Approval workflow engine shared by all suggestion types:
   `pending → approved | edited | rejected`, including edit history and an
   immutable audit event per transition.
7. Append-only audit log API with filtering by actor, entity type, action, and
   date range.
8. REST endpoints listed in `docs/api-contract.md` (or a documented, approved
   revision of it).
9. Run instructions for local development and a container or scripted
   deployment path that works without manual database setup.
10. Backend test suite covering auth, RBAC, approval transitions, audit
    immutability, CSV validation, and error responses.

**Acceptance criteria**

- A fresh clone can initialize the database and seed demo data with one
  documented command.
- Unauthenticated requests to protected endpoints return 401; unauthorized
  roles return 403.
- Every approval transition writes exactly one audit event and cannot be
  replayed into an invalid state.
- Audit records cannot be modified or deleted through the API.
- Attendance and timetable CSV imports reject malformed rows with row-level
  error messages and leave the database consistent.
- `ruff check .` and `pytest` pass.
- API behavior matches `docs/api-contract.md` or the approved revision.

**Dependencies**

- Needs the API contract agreed with Premswaroop and Dhaatri before endpoint
  implementation.
- Provides schema, seed data, and endpoints to Tasks 2 and 3.
- Provides audit storage required by Task 4's privacy and governance checks.

## 4. Workstream 2 — AI and ML (Premswaroop)

**Objective:** Build the intelligence layer that generates explainable,
deterministic suggestions and protects PII before any model call.

**Deliverables**

1. LLM provider interface with two implementations:
   - deterministic offline mock provider (default, no network or key required);
   - optional OpenAI-compatible provider configured through environment
     variables.
2. PII redaction pipeline that detects and tokenizes names, phone numbers,
   email addresses, student and staff identifiers, and addresses before any
   outbound model call, then restores tokens in the local response.
3. Automated leak tests that inspect the outbound payload and assert that no
   raw PII leaves the application.
4. Attendance risk scoring with a documented formula, threshold, and evidence
   fields.
5. Counselor intervention suggestions derived from risk evidence, including a
   safe template fallback when the model is unavailable.
6. Substitution ranking that scores candidates by free period, subject match,
   and workload fairness. Weights must be configurable constants, documented,
   and covered by tests.
7. Explanation builder that produces a human-readable "why was this suggested"
   summary plus structured evidence for every suggestion type.
8. Parent communication drafting in English, Kannada, and Hindi with a
   documented fallback when translation quality is insufficient.
9. Parent-query triage that classifies incoming queries into documented
   categories and routes them to a suggested owner.
10. Mock send channel that records outbound messages without external calls.
11. Administrative-effort metrics with explicit assumptions, covering items
    processed and estimated minutes saved.
12. Tests for redaction, ranking determinism, explanation content, triage
    categories, mock provider behavior, and failure fallbacks.

**Acceptance criteria**

- With `LLM_PROVIDER=mock`, all suggestion features work offline and produce
  deterministic output for the same input.
- Leak tests demonstrate that raw PII is absent from provider payloads.
- Ranking output is stable across runs and explains each score component.
- Every suggestion includes non-empty evidence and an explanation.
- Provider failures degrade to documented fallbacks rather than breaking the
  approval flow.
- Trilingual drafts exist for the seeded demo scenarios, with a documented
  review status for Kannada and Hindi content.
- `ruff check .` and `pytest` pass.

**Dependencies**

- Needs Task 1 models, seed data, and the approval API contract.
- Provides suggestion payloads and explanations consumed by Task 3.
- Consumes Task 4's content templates, triage taxonomy, and policy wording.

## 5. Workstream 3 — Frontend and UX (Dhaatri)

**Objective:** Deliver a clear, accessible interface where staff can review and
decide on suggestions with confidence.

**Deliverables**

1. Next.js application shell with navigation, layout, and role-aware menu
   rendering.
2. Authentication screens and session handling against the backend API.
3. Approval Inbox with:
   - filterable list of pending and decided items;
   - detail view showing the suggestion, evidence, and explanation;
   - approve, edit, and reject actions with confirmation;
   - visible audit context for each item.
4. Daily digest view with ranked items and reasons for rank.
5. Room and resource clash view.
6. Attendance warning dashboard with student risk context and suggested
   interventions.
7. Parent communication review screen with language selection and draft editing.
8. Audit log screen with filters by actor, action, entity, and date.
9. Shared design system: typography, color, spacing, buttons, forms, badges,
   tables, empty states, loading skeletons, and error states.
10. Responsive layout and accessibility checks (keyboard navigation, labels,
    focus visibility, contrast).
11. Pitch-deck visuals or screenshots that reflect the actual implemented UI.

**Acceptance criteria**

- A reviewer can complete the full demo flow without leaving the UI: open inbox,
  inspect explanation, edit, approve, and see the audit entry.
- Unauthorized roles do not see or reach restricted actions.
- Every data view handles loading, empty, error, and unauthorized states.
- The production build succeeds with `npm run build`.
- `npm run lint` and `npm run typecheck` pass.
- Basic accessibility checks pass for the main demo flow.
- UI copy matches Task 4's approved content where applicable.

**Dependencies**

- Needs Task 1 endpoints and Task 2 suggestion payloads.
- Needs Task 4's copy, labels, and policy wording.
- Provides screenshots and UI evidence for Task 4's demo script and reports.

## 6. Workstream 4 — Product, content, and governance (Lahari)

**Objective:** Keep the product coherent, safe, and presentable: requirements,
content, policies, testing, and the demo narrative.

**Deliverables**

1. Requirement and acceptance-criteria notes for each feature, maintained
   alongside `task-split.md`.
2. Parent communication content:
   - templates in English, Kannada, and Hindi;
   - tone, clarity, and safeguarding review notes;
   - documented translation review status.
3. Parent-query triage taxonomy with category definitions and routing rules.
4. Attendance warning policy: thresholds, escalation wording, and limits on
   automated conclusions.
5. Digest ranking rubric with documented weights and rationale.
6. Privacy package:
   - data inventory and classification;
   - PII redaction policy and verification method;
   - retention and deletion rules;
   - role-based access matrix;
   - threat model and human-oversight policy.
7. Test plan and QA execution log covering functional, privacy, security, and
   accessibility checks, with actual results.
8. Demo script for a judging run, including the problem, live flow, human
   oversight, privacy explanation, and effort metrics.
9. Coordination of contribution logs and verification that they match commits
   and completed work.
10. Final presentation narrative and judge Q&A preparation.

**Acceptance criteria**

- Every demo feature has a written acceptance criterion and a QA result.
- Kannada and Hindi content is present and its review status is stated honestly.
- Privacy documentation matches the implemented redaction and audit behavior.
- The demo script is executable end to end on the seeded dataset.
- Test results in the QA log are actual executed results, with failures and
  skips clearly marked.
- Contribution logs are factual and distinguish individual from shared work.
- No fabricated metrics, achievements, or test results.

**Dependencies**

- Needs feature behavior from Tasks 1–3 to finalize QA and privacy verification.
- Provides content and policy inputs to Tasks 2 and 3.
- Owns the completion checklist and final report evidence gathering.

## 7. Shared work and integration points

| Integration point | Owners | Agreement required |
|---|---|---|
| API contract (`docs/api-contract.md`) | Naveen, Premswaroop, Dhaatri | Any shape change before implementation |
| Suggestion schema and evidence format | Premswaroop, Naveen, Dhaatri | Fields and examples used by UI and API |
| Role and permission matrix | Naveen, Lahari, Dhaatri | Role names, allowed actions, UI visibility |
| Seed dataset and demo scenario | Naveen, Lahari | Same data used by QA, demo, and reports |
| Trilingual content | Lahari, Premswaroop, Dhaatri | Approved templates and fallback behavior |
| Privacy behavior | Lahari, Premswaroop, Naveen | Redaction coverage and audit evidence |
| Final integration test | All four | Joint sign-off before completion command |

Shared work must be recorded as shared in contribution logs. Do not attribute a
shared deliverable to one member.

## 8. Testing requirements

Each task must run the checks relevant to its work:

- **Backend:** `ruff check .`, `pytest`, plus API integration tests for changed
  endpoints.
- **Frontend:** `npm run lint`, `npm run typecheck`, `npm run build`, plus
  component or end-to-end tests where applicable.
- **AI/ML:** unit tests for redaction, ranking, explanation, triage, provider
  fallback, and leak prevention.
- **Governance:** QA execution log with actual results; privacy and
  accessibility checks recorded with evidence.

After all four tasks are complete, the team performs project-wide validation:
full test suites, cross-workstream integration, permission checks, privacy
checks, build verification, and a complete demo run. Results are recorded before
the project is declared finished.

## 9. Ownership boundaries and conflict resolution

- Each member owns the files listed in `AGENTS.md` section 11.
- Changes to shared files require agreement from affected owners.
- Cross-workstream fixes must be noted in the handoff and contribution log.
- Conflicts are resolved by comparing implementations against acceptance
  criteria, then the owning member decides and records the decision.
- Never merge branches or change `main` without explicit user authorization.

## 10. Completion checklist

- [ ] Task 1 complete and tested on its branch.
- [ ] Task 2 complete and tested on its branch.
- [ ] Task 3 complete and tested on its branch.
- [ ] Task 4 complete and tested on its branch.
- [ ] API contract reflects the implemented interfaces.
- [ ] Full test suite and build pass on the integration state.
- [ ] Privacy, RBAC, audit, and PII redaction verified.
- [ ] Demo runs end to end on synthetic data.
- [ ] Contribution logs updated and cross-checked against commits.
- [ ] User issues the exact command `Project is Finished`.
- [ ] Four individual PDF reports generated and verified.
