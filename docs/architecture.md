# Architecture

**Status:** Initial design for the scaffold. Feature implementation must follow
this document or record an approved change.

## 1. Context

School operations are spread across attendance registers, timetable files,
substitution calls, resource bookings, and parent messaging groups. Staff spend
time reconciling these sources, and students who need support can be missed.

School Ops Copilot consolidates the operational signals and turns them into a
reviewable queue. The system proposes; a human decides. The product is judged on
reduced administrative effort, useful interventions, visible human oversight,
and privacy.

## 2. Goals and non-goals

**Goals**

- Detect attendance risk, substitution needs, resource clashes, and parent
  queries from a small, well-defined dataset.
- Explain every suggestion with evidence.
- Require an explicit approve, edit, or reject decision before execution.
- Keep a complete, append-only audit trail of decisions.
- Redact PII before any model call.
- Run offline with synthetic data for a reliable demo.

**Non-goals**

- A full student information system or gradebook.
- Real message delivery, payments, or integrations with live school systems.
- Autonomous actions without human approval.
- Model-based decisions about student discipline or academic ability.
- Multi-tenant hosting, billing, or large-scale ingestion.

## 3. System context

```mermaid
flowchart LR
    Staff[School staff] -->|review and decide| Web[Next.js frontend]
    Web -->|REST /api/v1| API[FastAPI backend]
    API --> DB[(SQLite / Postgres)]
    API --> Redact[PII redaction]
    Redact --> LLM[LLM provider or mock]
    API --> Channel[Mock send channel]
    CSV[Synthetic CSV files] --> API
    API --> Audit[(Audit events)]
```

## 4. Components

### Frontend (`frontend/`)

- Next.js App Router with role-aware navigation.
- Server components by default; client components for the inbox interactions.
- API access isolated in `frontend/lib/`.
- Views: login, Approval Inbox, item detail, daily digest, clashes, attendance
  warnings, parent communication, audit log, and user administration.

### Backend (`backend/app/`)

- FastAPI application exposing `/api/v1`.
- Pydantic schemas at the boundary; service modules for domain logic.
- SQLAlchemy models and session management.
- Modules planned by workstream:
  - platform: auth, users, roles, schools, students, staff, timetable,
    attendance, approvals, audit, imports;
  - intelligence: redaction, provider adapters, risk scoring, substitution
    ranking, explanations, drafting, triage, effort metrics.

### Database

- SQLite for local development and demos through `DATABASE_URL`.
- SQLAlchemy types restricted to portable constructs so PostgreSQL can be used
  by changing the URL.
- Timestamps stored in UTC; audit events are append-only.

### AI layer

- A provider interface with two implementations: deterministic mock (default)
  and optional OpenAI-compatible HTTP provider.
- Redaction runs before serialization to the provider.
- Deterministic scoring decides flags and rankings; the model only helps draft
  language and summaries.
- All model output is treated as untrusted text and validated before display or
  storage.

## 5. Core flow: from signal to audited decision

```mermaid
sequenceDiagram
    participant Importer
    participant API
    participant Engine
    participant Redactor
    participant LLM
    participant Staff
    participant Audit

    Importer->>API: Upload attendance and timetable CSV
    API->>Engine: Build suggestions
    Engine->>Engine: Score and rank deterministically
    Engine->>Redactor: Prepare context without raw PII
    Redactor->>LLM: Redacted prompt (or mock)
    LLM-->>Engine: Draft text and explanation
    Engine->>API: Store pending suggestion with evidence
    Staff->>API: Approve, edit, or reject
    API->>Audit: Append decision event
    API->>Engine: On approval, record mock send or applied change
```

Key properties:

1. A suggestion is stored once and referenced by the audit trail.
2. An edit records the edited content and the original content.
3. A rejection records a reason when provided.
4. Approval does not bypass validation; invalid states return 409.
5. Execution uses the mock channel and is itself audited.

## 6. Approval state machine

```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> approved: approve
    pending --> edited: edit and approve
    pending --> rejected: reject
    approved --> executed: mock send or applied change
    edited --> executed: mock send or applied change
    rejected --> [*]
    executed --> [*]
```

Rules:

- Only `pending` items can be approved, edited, or rejected.
- `edited` stores both the original and the edited payload.
- `executed` is set only by the execution service after the approved content is
  recorded in the mock channel.
- Every transition appends an audit event with actor, timestamp, from-state,
  to-state, and a before/after snapshot.
- Invalid transitions return 409 and do not write partial audit rows.

## 7. Data model (planned)

| Entity | Purpose | Key fields |
|---|---|---|
| `users` | Staff accounts | id, name, email, password_hash, role, is_active |
| `students` | Synthetic students | id, name, class_id, guardian_contact, support_flags |
| `staff` | Teachers and counselors | id, name, subjects, max_weekly_load, user_id |
| `classes` | Class groups | id, name, grade, homeroom_staff_id |
| `rooms` | Physical spaces | id, name, capacity, resources |
| `timetable_slots` | Scheduled lessons | id, class_id, subject, staff_id, room_id, day, start, end |
| `attendance_records` | Daily attendance | id, student_id, date, status, note |
| `suggestions` | All approval items | id, type, status, title, summary, evidence_json, explanation, original_payload, edited_payload, created_by, decided_by, decided_at |
| `message_drafts` | Parent messages | id, suggestion_id, language, subject, body, send_status |
| `audit_events` | Append-only trail | id, actor_id, entity_type, entity_id, action, before_json, after_json, created_at |
| `imports` | CSV import history | id, kind, filename, accepted_rows, rejected_rows, errors_json, created_at |

Suggestion types: `attendance_warning`, `substitution`, `resource_clash`,
`parent_message`, `parent_query_triage`, `digest_item`.

## 8. API boundaries

The contract is defined in `docs/api-contract.md`. Main groups:

- `/auth` — login and current user.
- `/approvals` — list, detail, approve, edit, reject, execute.
- `/attendance` — records, warnings, risk detail.
- `/timetable` — slots, substitutions, ranking.
- `/resources` — rooms and clash detection.
- `/parents` — drafts, languages, triage.
- `/digest` — ranked daily digest.
- `/audit` — append-only log queries.
- `/admin` — users, roles, imports, seed status.

## 9. Security and privacy

- JWT access tokens with short expiry; passwords hashed with a modern algorithm.
- Role checks enforced server-side through dependencies.
- CORS limited to configured origins.
- No secrets in the repository; `.env.example` documents required variables.
- PII redaction before every LLM call, with automated leak tests.
- Audit events never contain secrets or raw credentials.
- Synthetic data only; no real school records.

See `docs/privacy.md` for the data inventory, redaction policy, retention, and
threat model.

## 10. Deployment

- Development: `uvicorn` on port 8000, `next dev` on port 3000, SQLite file.
- Demo: same topology, seeded synthetic data, mock LLM provider, mock send
  channel.
- Container packaging is prepared by Task 1. Hosting target is not confirmed.

## 11. Key decisions and trade-offs

| Decision | Rationale | Trade-off |
|---|---|---|
| Single approval workflow | Consistent oversight, one audit model, less duplicated logic | Suggestion-specific fields live in a JSON payload |
| SQLite default | Zero setup for a hackathon demo | Limited concurrency; Postgres path must be kept valid |
| Deterministic scoring plus LLM drafting | Testable, explainable, reliable without a key | Less "AI-first" than an end-to-end model |
| Mock provider default | Demo works offline and cannot leak data accidentally | Does not demonstrate live model quality unless configured |
| Mock send channel | Safe and auditable demo | No real delivery integration |
| Evidence JSON on suggestions | Flexible across feature types | Requires schema discipline and validation |

## 12. Open questions

- Confirmed deadline and available build hours.
- Hosting target and whether Postgres is available.
- Whether a hosted LLM key will be used during judging, and which provider.
- Who reviews Kannada and Hindi translations.
- Whether school branding or a specific grade structure is required.
- Final project name confirmation before reports are generated.
