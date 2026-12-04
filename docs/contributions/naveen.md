# Contribution Log — Naveen

**Workstream:** Backend and platform
**Branch:** `feature/task-1-platform`
**Owned areas:** Database schema, authentication and RBAC, approval workflow,
audit log, REST APIs, synthetic data, deployment.

## Individual contributions

| Date | Task | Branch | Commit | Tests and results | Notes |
|---|---|---|---|---|---|
| 2026-12-04 | Task 1 — platform spine | `feature/task-1-platform` | `583fe55` | `ruff check .` passed; `ruff format --check .` passed; `pytest` 48 passed | Schema, auth, RBAC, approval engine, audit, CSV import, seed, tests |
| 2026-12-05 | Task 1 — TOTP two-factor auth | `feature/task-1-2fa` | `5fd341b` | `ruff check .` passed; `ruff format --check .` passed; `pytest` 65 passed | TOTP 2FA enrollment, verification, recovery codes, lockout, admin reset |

### What was implemented

**Database schema (`backend/app/models/`)**

- `users`, `students`, `staff`, `classes`, `rooms`, `timetable_slots`,
  `attendance_records`, `suggestions`, `message_drafts`, `audit_events`,
  `imports`, `executions`.
- Opaque prefixed identifiers (`usr_`, `sug_`, `aud_`, …).
- Portable column types only. `UtcDateTime` stores UTC and returns
  timezone-aware values, so the same models work on SQLite and PostgreSQL.
- `CHECK` constraints on roles, statuses, weekdays, languages, and import kinds.

**Authentication and RBAC (`app/core/security.py`, `app/core/roles.py`)**

- PBKDF2-HMAC-SHA256 password hashing with per-password salt and 600,000
  iterations.
- Signed JWT access tokens (HS256, 60-minute default), `sub` + `role` claims,
  token/account role mismatch rejected.
- `get_current_user` and `require_roles` dependencies. Every protected route
  enforces authorization on the server.
- Login uses a constant-time comparison and a dummy hash for unknown emails to
  avoid account enumeration.
- Production startup fails if the bundled development secret is still in use.

**Approval workflow (`app/services/approvals.py`)**

- One shared state machine for every suggestion type:
  `pending → approved | edited | rejected → executed`.
- Only `pending` items can be decided; only `approved`/`edited` items can be
  executed. Invalid transitions return `409 invalid_transition` and write no
  audit event.
- Edits preserve `original_payload` and store `edited_payload`.
- Execution writes an `executions` row, marks linked message drafts `sent`, and
  records the audit event id in the response.
- Decision rights per suggestion type follow `docs/privacy.md` section 5.

**Audit log (`app/models/audit.py`, `app/services/audit.py`)**

- Append-only model: ORM `before_update` and `before_delete` listeners raise.
- API exposes only `GET /api/v1/audit`; no create, update, or delete route.
- Actor id, name, and role are snapshotted at write time.
- `GET /api/v1/audit` is admin/coordinator full; counselors see only their own
  events; teachers are refused.

**CSV import (`app/services/imports.py`)**

- Attendance and timetable imports validate the header, every row, foreign
  identifiers, dates, times, statuses, and same-day overlaps for room, class,
  and staff.
- Imports are atomic: one bad row writes nothing and returns `422` with the row
  number, field, message, and import id. The rejected attempt is recorded.
- Attendance re-imports update an existing `(student, date)` row rather than
  duplicating it.
- Attendance dates outside the 366-day window or in the future are rejected.

**Synthetic data (`backend/app/seed.py`, `data/*.csv`)**

- Deterministic demo school anchored to `2026-12-04`: 4 users, 8 staff, 3
  classes, 6 rooms, 30 students, 90 timetable slots (including one deliberate
  room double-booking for the Task 2 clash view), 30 school days of attendance,
  2 attendance warnings, and 1 trilingual parent message draft.
- `python -m app.seed` drops and rebuilds the database and rewrites the CSV
  fixtures. Re-running it produces the same data.

**API (`backend/app/api/v1/`)**

- Implemented: auth, approvals, attendance records + import, timetable slots +
  import, rooms, audit, admin users/imports/seed, health.
- Shared JSON error envelope with `code`, `message`, `details`, `request_id`
  and an `X-Request-ID` response header.
- Pagination and filter validation on every list endpoint.
- `/api/v1/admin/seed` is development-only and can be disabled by config.

**Tests (`backend/tests/`)**

- 48 platform tests: auth, deactivated accounts, 401/403 paths, role matrix,
  approval transitions, audit immutability, CSV rejection and atomicity,
  timetable overlaps, import history, error envelope, pagination bounds, seed
  endpoint.
- 17 two-factor authentication tests (`test_2fa.py`): MFA challenge flow,
  TOTP verification, replay rejection, enrollment QR/recovery codes, one-time
  recovery consumption, password + code disable, lockout persistence on verify
  and confirm, admin 2FA reset + audit event, admin RBAC enforcement, admin
  `two_factor_required` create/update, and token purpose separation.

**Two-factor authentication (`app/services/two_factor.py`, `app/api/v1/auth.py`, `app/api/v1/admin.py`)**

- Fernet-encrypted TOTP secrets at rest (key derived from `SECRET_KEY`),
  30-second window with single-use step tracking to prevent replay.
- Short-lived `mfa` challenge tokens (`purpose` claim checked on decode so
  access tokens and MFA tokens are not interchangeable).
- `GET /api/v1/auth/2fa/status`, `POST /api/v1/auth/2fa/enroll` (returns
  `otpauth://` URI + PNG QR data URI), `POST /api/v1/auth/2fa/confirm`
  (generates 8 one-time SHA-256 hashed recovery codes),
  `POST /api/v1/auth/2fa/verify`, and `POST /api/v1/auth/2fa/disable`.
- Lockout after 5 failed attempts (`429 too_many_attempts`) across verify,
  confirm, and disable.
- Admin device reset (`POST /api/v1/admin/users/{id}/2fa/reset`) and optional
  `two_factor_required` flag on `POST/PATCH /api/v1/admin/users`, all
  recorded in the audit log (`two_factor_enrolled`, `two_factor_disabled`,
  `two_factor_reset`).
- Seeded `teacher@example.edu` account pre-enrolled with synthetic demo secret
  `JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP`.

## Commands and actual results

```powershell
cd backend
.\.venv\Scripts\python -m ruff check .
# All checks passed!

.\.venv\Scripts\python -m ruff format --check .
# 56 files already formatted

.\.venv\Scripts\python -m pytest
# 65 passed, 1 warning

.\.venv\Scripts\python -m app.seed
# Seeded synthetic demo dataset:
#   users: 4, staff: 8, classes: 3, rooms: 6, students: 30,
#   school_days: 30, suggestions: 3
#   csv files: staff.csv, rooms.csv, classes.csv, students.csv,
#              timetable.csv, attendance.csv
```

Python 3.14.5 was used locally. `pyproject.toml` still requires Python 3.11+.

## Shared work

The initial repository scaffold, architecture notes, API contract draft, and
documentation structure were created as a shared team baseline before task work
began. They are not attributed to this member individually.

Files outside `backend/app/` that this task changed, with the reason:

| File | Change | Why |
|---|---|---|
| `backend/pyproject.toml` | Added `pyjwt`, `python-multipart`, `email-validator`, `pyotp`, `qrcode[pil]`, `cryptography` | JWT auth, CSV upload parsing, email validation, TOTP 2FA & QR rendering |
| `.env.example` | Added `SECRET_KEY`, `ACCESS_TOKEN_EXPIRE_MINUTES`, and TOTP 2FA settings | Required by auth and TOTP 2FA layers |
| `README.md` | Added the seed step, demo accounts, demo TOTP secret, 2FA endpoints, and API status | Task 1 run instructions |
| `data/README.md` | Documented generated files, formats, validation, atomicity, and demo teacher TOTP secret | Task 1 data contract |
| `data/*.csv` | Generated fixtures | Reproducible demo data |

These are root/documentation changes, so they need acknowledgement from the
other workstream owners at the next handoff.

## Handoff and remaining work

**Delivered:** the platform spine Tasks 2 and 3 build on: schema, seed data,
auth, RBAC, the shared approval workflow, the append-only audit trail, CSV
import, and the platform REST endpoints.

**Not implemented by Task 1, by design (owner in brackets):**

- Attendance warning generation and scoring (Premswaroop, Task 2). The seed
  contains warning *records* with evidence; the scoring service is Task 2.
- Substitution candidate ranking (Premswaroop, Task 2).
- Resource clash detection and resolution options (Premswaroop, Task 2).
- Parent draft generation, query triage, digest ranking (Premswaroop, Task 2).
- Intelligence-backed endpoints from `docs/api-contract.md`:
  `/attendance/warnings`, `/substitutions/*`, `/resources/clashes`,
  `/parents/*`, `/digest`.
- Frontend screens (Dhaatri, Task 3).

**Decisions that need team agreement:**

1. **Imports are admin-only.** This follows the `docs/privacy.md` role matrix
   ("Manage users and imports: admin"). If coordinators should upload timetables
   in the demo, the matrix and this route must change together.
2. **Additive draft field.** `message_drafts.translation_review_status`
   (`unreviewed` / `reviewed`) was added so Task 4 can report translation review
   status honestly. It is not in `docs/api-contract.md` yet and no endpoint
   exposes it until Task 2's draft endpoints exist.
3. **Audit snapshot naming.** The database uses `before` / `after` columns to
   match the API contract; `docs/architecture.md` calls them `before_json` /
   `after_json`. No contract change was made.
4. **Seed endpoint resets data.** `POST /api/v1/admin/seed` drops and recreates
   tables. It is development-only and config-gated, but the team should confirm
   it is acceptable for the demo.
5. **Musti** remains deferred and unconfigured per `AGENTS.md` section 13.
6. **Two-factor authentication endpoints and login fields.** `POST /auth/login`
   adds `mfa_required`, `mfa_token`, and `enrollment_required` alongside the
   `/auth/2fa/*` and `/admin/users/{id}/2fa/reset` routes. `docs/api-contract.md`
   will be updated once Premswaroop and Dhaatri review the shape.

**Known limitations:**

- No database migrations. Schema changes require reseeding during development.
- The seed anchors to a fixed date (`2026-12-04`); the digest will need that
  date, not the wall clock, for a reproducible demo.
- `suggestions.evidence` is validated by convention, not by a JSON schema.
- The frontend still shows the default Next.js page.
