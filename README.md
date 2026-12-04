# Smart School Management and Intervention Assistant

Working product name: **School Ops Copilot**.

Schools coordinate attendance, timetables, substitutions, parent communication,
resources, and student support through disconnected registers and messaging
groups. That fragmentation consumes staff time and lets students who need
support slip through.

School Ops Copilot turns that fragmented work into clear, reviewable actions.
It detects issues, drafts a proposal, and requires a staff member to approve,
edit, or reject every item before anything is sent or changed. Each proposal
carries an explanation of why it was suggested, and every decision is written
to an audit log.

## Objectives

- Reduce administrative effort for coordinators, counselors, and teachers.
- Surface students who need support earlier, with actionable interventions.
- Keep humans accountable: no outbound message or schedule change without a
  recorded human decision.
- Protect privacy: synthetic data only, role-based access, and PII redaction
  before any LLM call.

## Planned capabilities

| Capability | Description |
|---|---|
| Approval Inbox | Approve, edit, or reject suggestions with a "why was this suggested" explanation. |
| Attendance early warnings | Risk flags with counselor intervention suggestions. |
| Substitution ranking | Rank candidates by free period, subject match, and workload fairness. |
| Parent communication | Drafts in English, Kannada, and Hindi, plus parent-query triage. |
| Clashes and digest | Room/resource clash detection and a ranked daily digest. |
| Governance | Role-based access, append-only audit log, and PII redaction. |

## Architecture

| Layer | Technology | Responsibility |
|---|---|---|
| Frontend | Next.js, React, TypeScript, Tailwind CSS | Approval Inbox, digest, clash and audit views. |
| Backend | FastAPI, SQLAlchemy 2, Pydantic v2 | Domain logic, approval workflow, RBAC, audit, REST API. |
| Database | SQLite by default, Postgres-compatible models | Persistent storage for development and demos. |
| AI layer | Provider interface with offline mock default | Drafting, explanations, triage, ranking helpers. |
| Data | Synthetic CSV files | Attendance, timetable, staff, room, and student fixtures. |

Detailed design: [docs/architecture.md](docs/architecture.md). The proposed API
surface is in [docs/api-contract.md](docs/api-contract.md), and the privacy
baseline is in [docs/privacy.md](docs/privacy.md).

## Repository layout

```text
backend/      FastAPI application, domain logic, tests
frontend/     Next.js application
data/         Synthetic CSV inputs and format notes
docs/         Architecture, API contract, privacy, contribution logs
reports/      Final per-member reports (generated at project completion)
AGENTS.md     Instructions for coding agents working in this repository
task-split.md Four-person workstream plan and acceptance criteria
```

## Quick start

Requirements: Python 3.11 or newer, Node.js 20 or newer, npm.

### Backend

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m app.seed
pytest
uvicorn app.main:app --reload
```

`python -m app.seed` drops and rebuilds the SQLite database with the synthetic
demo school and refreshes the CSV fixtures in `data/`. Every seeded account uses
the password `demo-password`:

| Email | Role |
|---|---|
| `admin@example.edu` | admin |
| `coordinator@example.edu` | coordinator |
| `counselor@example.edu` | counselor |
| `teacher@example.edu` | teacher |

The teacher account has TOTP two-factor authentication enabled. Add this
demo-only secret to Google Authenticator (or any TOTP app) to sign in:

```text
JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP
```

The same secret is used by the automated tests. It is synthetic demo data and
must never be reused outside the demo. If you lose it, an administrator can
reset the device with `POST /api/v1/admin/users/{user_id}/2fa/reset`.

Health check: <http://localhost:8000/health>. Interactive API documentation:
<http://localhost:8000/docs>.

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

The app runs at <http://localhost:3000>.

### Configuration

Copy `.env.example` to `.env` in the repository root or in `backend/`. The
backend defaults to an offline mock LLM provider, so no API key is required for
development or demonstration. Never commit real credentials.

## API status

Task 1 (backend platform) implements:

- `POST /api/v1/auth/login`, `GET /api/v1/auth/me`
- Two-factor authentication: `GET /api/v1/auth/2fa/status`,
  `POST /api/v1/auth/2fa/enroll`, `POST /api/v1/auth/2fa/confirm`,
  `POST /api/v1/auth/2fa/verify`, `POST /api/v1/auth/2fa/disable`
- `GET /api/v1/approvals`, detail, approve, edit, reject, execute
- `GET /api/v1/attendance/records`, `POST /api/v1/attendance/import`
- `GET /api/v1/timetable/slots`, `POST /api/v1/timetable/import`
- `GET /api/v1/resources/rooms`
- `GET /api/v1/audit`
- `GET/POST/PATCH /api/v1/admin/users`, `POST /api/v1/admin/users/{id}/2fa/reset`,
  `GET /api/v1/admin/imports`, `POST /api/v1/admin/seed` (development only)
- `GET /health`

When 2FA is required, `POST /auth/login` returns `mfa_required: true` with a
short-lived `mfa_token` instead of an access token. `enrollment_required` tells
the client to call `/2fa/enroll` and `/2fa/confirm`; otherwise it calls
`/2fa/verify`. Access tokens and MFA challenge tokens are not interchangeable.

The intelligence endpoints in `docs/api-contract.md` — attendance warnings,
substitution ranking, clash detection, parent drafts and query triage, and the
daily digest — belong to Tasks 2 and 3 and are not implemented yet. The
platform stores their data and exposes the approval and audit workflow they
will use.

## Quality checks

```powershell
# Backend
cd backend
ruff check .
pytest

# Frontend
cd frontend
npm run lint
npm run typecheck
npm run build
```

## Team and workstreams

| Member | Workstream |
|---|---|
| Naveen | Backend and platform |
| Premswaroop | AI and ML |
| Dhaatri | Frontend and UX |
| Lahari | Product, content, and governance |

Responsibilities, dependencies, and acceptance criteria are defined in
[task-split.md](task-split.md). Contribution logs live in
[docs/contributions/](docs/contributions/).

## Project status

The initial scaffold and documentation are committed to `main`. Feature work
is developed on separate `feature/task-*` branches and is not merged without
explicit authorization. No commits are pushed to the remote unless the team
authorizes it.
