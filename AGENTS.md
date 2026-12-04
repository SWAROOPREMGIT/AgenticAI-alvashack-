# AGENTS.md

Instructions for AI coding agents and human contributors working in this
repository. Read this file, `task-split.md`, and the relevant documents in
`docs/` before changing code.

## 1. Project identity

- **Project:** Smart School Management and Intervention Assistant
- **Working product name:** School Ops Copilot
- **Purpose:** A human-in-the-loop assistant that detects school operational
  issues, drafts proposals, and routes every proposal to a staff member for
  approval, editing, or rejection.
- **Core rule:** No outbound message or schedule change happens without a
  recorded human decision.

## 2. Source of truth

Use this priority order when instructions appear to conflict:

1. The approved project requirements supplied by the team.
2. `task-split.md` for ownership, scope, dependencies, and acceptance criteria.
3. `docs/architecture.md` for design and boundaries.
4. `docs/api-contract.md` for interfaces shared between workstreams.
5. `docs/privacy.md` for data handling and privacy rules.
6. This file for engineering and coordination conventions.

If a requirement is missing or ambiguous, ask the team. Do not invent
requirements, data, capabilities, or integrations.

## 3. Architecture summary

- **Frontend:** Next.js (App Router), React, TypeScript, Tailwind CSS.
- **Backend:** FastAPI, SQLAlchemy 2, Pydantic v2, Python 3.11+.
- **Database:** SQLite by default through `DATABASE_URL`; models must remain
  compatible with PostgreSQL.
- **AI layer:** a provider interface with deterministic offline mock behavior
  as the default. A hosted provider is optional and configured through
  environment variables.
- **Data:** synthetic CSV inputs only. No real student, parent, or staff data.

All suggestions share one approval workflow and one audit trail. Do not create
parallel approval mechanisms for individual features.

## 4. Repository layout

```text
backend/app/          FastAPI application and domain modules
backend/tests/        Backend unit and integration tests
frontend/app/         Next.js routes and UI
frontend/components/  Reusable UI components (created during feature work)
frontend/lib/         API client and shared frontend utilities
data/                 Synthetic CSV inputs and documented formats
docs/                 Architecture, API contract, privacy, contribution logs
docs/contributions/   One factual log per team member
reports/              Final per-member PDF reports at project completion
```

Keep new code inside the owning workstream's area. Shared contract files
(`docs/api-contract.md`, `docs/architecture.md`) require coordination with every
consumer before modification.

## 5. Coding conventions

### Python

- Follow PEP 8 with a 100-character line limit.
- Use type hints on public functions and Pydantic models for request and
  response bodies.
- Keep route handlers thin; put domain logic in service modules and database
  access in repository or query functions.
- Use `ruff` for linting and formatting checks.
- Prefer explicit, descriptive names over abbreviations.

### TypeScript and React

- Use strict TypeScript. Do not use `any` to bypass a type problem.
- Prefer server components unless client-side state or browser APIs are needed.
- Put API calls in `frontend/lib/` rather than inside presentational components.
- Handle loading, empty, error, and unauthorized states explicitly.
- Meet WCAG 2.1 AA basics: semantic elements, labels, focus states, keyboard
  navigation, and sufficient contrast.

### API

- Prefix routes with `/api/v1`.
- Use consistent JSON error bodies with a stable machine-readable `code`.
- Validate all input at the boundary with Pydantic.
- Return appropriate status codes: 400, 401, 403, 404, 409, 422, 500.
- Never expose internal exceptions, stack traces, secrets, or raw PII.

## 6. Domain invariants

1. **Human approval:** A suggestion starts in `pending`. Only an authorized
   staff member may move it to `approved`, `edited`, or `rejected`.
2. **Audit append-only:** Every create, edit, approve, reject, import, and send
   produces an audit event with actor, timestamp, entity, action, and a
   before/after snapshot where applicable. Audit rows are never updated or
   deleted by application code.
3. **Explanation required:** Every suggestion stores its evidence and a
   human-readable explanation ("why was this suggested"). A suggestion without
   evidence is a defect.
4. **Redaction before LLM:** Raw PII must never be sent to any model provider.
   Redact and tokenize first, then restore tokens locally after the response.
5. **Mock sends:** Outbound messages are recorded by a mock channel. No real
   email, SMS, or messaging integration is added without approval.
6. **Deterministic decisions:** Ranking and risk scores must be deterministic
   and testable. The LLM may draft language, but it does not decide who is
   flagged or which substitution wins.

## 7. Data rules

- Use synthetic data only. Do not add real names, phone numbers, addresses, or
  student records.
- Attendance and timetable data enter through CSV import or the seed script.
- Document any new CSV format in `data/README.md` and validate it on import.
- Keep seed data reproducible. A fresh clone must be able to generate the demo
  dataset with one documented command.
- Store dates in ISO 8601 and use timezone-aware timestamps for audit events.

## 8. Security and privacy

- Never commit `.env` files, API keys, tokens, passwords, or private keys.
- Hash passwords with a modern algorithm; never log credentials or tokens.
- Enforce role checks on the server, not only in the UI.
- Apply least privilege to database and provider credentials.
- Limit CORS to configured origins.
- Log security-relevant events without recording sensitive values.
- Review `docs/privacy.md` before adding a new data field or external call.

## 9. Git workflow

- `main` contains the initial scaffold and stable baseline.
- Create one branch per task:
  - `feature/task-1-platform`
  - `feature/task-2-intelligence`
  - `feature/task-3-experience`
  - `feature/task-4-governance`
- Do not develop directly on `main` after the scaffold commit.
- Do not merge branches or modify `main` without explicit user authorization.
- Never push to a remote unless the user explicitly authorizes it.
- Before branching, check the current branch and working tree. Never discard or
  silently include unrelated changes.
- Use focused, descriptive commit messages in the imperative mood.
- Do not amend, reset, rebase, or force-push shared history without approval.
- Do not add AI agents as authors, co-authors, contributors, or maintainers in
  commits, files, or metadata.

## 10. Testing and quality gates

A task is not complete because code exists. Before marking work complete:

- Run the relevant unit tests.
- Run integration tests for cross-module behavior.
- Run linting and formatting checks.
- Run type checks and a production build where applicable.
- Verify existing behavior has not regressed.
- Test edge cases and error paths, including unauthorized access.
- Record the exact commands and actual results in the contribution log.

Minimum commands:

```powershell
cd backend
ruff check .
pytest

cd frontend
npm run lint
npm run typecheck
npm run build
```

Never report a test as passing unless it was executed successfully. Clearly
distinguish passed, failed, skipped, and not-run checks.

## 11. Ownership and boundaries

| Workstream | Owner | Owned areas |
|---|---|---|
| Backend and platform | Naveen | `backend/app/` core, database, auth, approval engine, audit, REST API, seed data |
| AI and ML | Premswaroop | `backend/app/ai/`, redaction, scoring, explanations, drafting, effort metrics |
| Frontend and UX | Dhaatri | `frontend/`, UI states, accessibility, visual design |
| Product and governance | Lahari | Feature specifications, content, privacy docs, test plans, demo script |

Rules:

- Do not modify files owned by another workstream without coordinating with its
  owner first.
- Shared files require agreement from all affected owners:
  `docs/api-contract.md`, `docs/architecture.md`, `docs/privacy.md`,
  `AGENTS.md`, `task-split.md`, and root configuration.
- If a change crosses ownership boundaries, record the handoff and the agreed
  interface in the task branch and contribution log.
- Small fixes that unblock another workstream are allowed only with a clear note
  in the handoff.

## 12. Multi-agent coordination

When multiple agents work in parallel:

1. Confirm the task, owner, branch, and allowed file scope before editing.
2. Treat `docs/api-contract.md` as the integration boundary. Propose contract
   changes before implementing against them.
3. Do not run destructive Git operations or rewrite another agent's branch.
4. Keep commits atomic and attributable to the workstream.
5. Before handoff, report:
   - task status and remaining work
   - changed files
   - branch name and commit hash
   - test commands and actual results
   - known issues or blocked dependencies
6. Update the member's contribution log as work happens, not at the end.

Conflict resolution: pause the conflicting change, compare both implementations
against the acceptance criteria, and ask the owning member to decide. Record the
decision in the relevant doc or contribution log.

## 13. Musti agent support

**Status: deferred, not configured.** No Musti integration has been verified in
this repository as of 2026-12-04. The team chose to add this section later,
after identifying the exact product and its documentation.

Agents must not:

- invent Musti commands, configuration keys, file formats, or capabilities;
- claim Musti support exists when it has not been tested;
- add a placeholder configuration that appears functional but is not.

When the team supplies the specific Musti product and documentation, add:

1. Product name, version, and source.
2. Installation and authentication steps.
3. Exact configuration file path and supported keys.
4. A verification command and its observed output.
5. The role of Musti in this project's multi-agent workflow.
6. Fallback coordination when Musti is unavailable.

Until then, coordinate through this file, `task-split.md`, branch and commit
handoffs, and the contribution logs.

## 14. Definition of done

- Acceptance criteria for the task are met.
- Relevant tests, lint, type checks, and builds pass.
- Security and privacy rules are respected.
- API contract and documentation are updated if interfaces changed.
- The contribution log records the work, commands, results, and remaining work.
- Changes are committed on the correct task branch.
- No secrets, generated databases, `node_modules`, or build output are committed.

## 15. Common commands

```powershell
# Repository state
git status
git branch --show-current

# Backend
cd backend
python -m pip install -e ".[dev]"
ruff check .
pytest
uvicorn app.main:app --reload

# Frontend
cd frontend
npm install
npm run lint
npm run typecheck
npm run build
npm run dev
```
