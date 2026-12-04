# API Contract

**Status:** Draft v0.1 for the initial scaffold. No endpoints beyond `/health`
are implemented yet. This document defines the interfaces that Tasks 1–3 build
against.

**Change process:** Any change to a request or response shape requires agreement
from Naveen (platform), Premswaroop (intelligence), and Dhaatri (frontend).
Record the change and its reason in the pull request or handoff.

Detailed proposal schemas, thresholds, and content rules are defined in
`docs/product/`. Where an illustrative example here conflicts with those inputs,
the product input wins until v1 is frozen.

## 1. Conventions

- Base path: `/api/v1`
- Content type: `application/json` except CSV uploads
  (`multipart/form-data`)
- Authentication: `Authorization: Bearer <jwt>`
- Timestamps: ISO 8601 UTC, for example `2026-12-04T09:30:00Z`
- Identifiers: opaque strings
- Pagination: `?page=1&page_size=25`, maximum page size 100
- Filtering and sorting: documented per endpoint
- Money and scores: numbers, not formatted strings

## 2. Error format

```json
{
  "error": {
    "code": "forbidden",
    "message": "You do not have permission to approve this item.",
    "details": null,
    "request_id": "..."
  }
}
```

Stable codes include: `unauthorized`, `forbidden`, `not_found`, `validation_error`,
`invalid_transition`, `conflict`, `rate_limited`, `internal_error`.

Status usage:

| Status | Meaning |
|---|---|
| 200 | Success |
| 201 | Created |
| 204 | Deleted or no content |
| 400 | Malformed request |
| 401 | Missing or invalid token |
| 403 | Authenticated but not permitted |
| 404 | Resource not found |
| 409 | Invalid state transition or duplicate |
| 422 | Field validation failed |
| 500 | Unexpected server error |

## 3. Roles

| Role | Typical permissions |
|---|---|
| `admin` | Manage users, imports, settings, all approvals |
| `coordinator` | Timetable, substitutions, resources, digest, approvals |
| `counselor` | Attendance warnings, intervention approvals, parent drafts |
| `teacher` | View own schedule, respond to substitution requests |

Role checks are enforced on the server. The frontend may hide controls, but
hiding is not authorization.

## 4. Authentication

### `POST /api/v1/auth/login`

Request:

```json
{ "email": "coordinator@example.edu", "password": "demo-password" }
```

Response `200`:

```json
{
  "access_token": "...",
  "token_type": "bearer",
  "expires_in": 3600,
  "user": {
    "id": "usr_...",
    "name": "Demo Coordinator",
    "email": "coordinator@example.edu",
    "role": "coordinator"
  }
}
```

### `GET /api/v1/auth/me`

Returns the current user profile and role.

## 5. Approvals

### `GET /api/v1/approvals`

Query parameters: `status`, `type`, `assigned_to`, `created_after`,
`created_before`, `page`, `page_size`, `sort`.

Response `200`:

```json
{
  "items": [
    {
      "id": "sug_...",
      "type": "attendance_warning",
      "status": "pending",
      "title": "Attendance risk: Grade 8 - Student A",
      "summary": "4 absences in 15 school days, with a declining trend.",
      "explanation": "Absent on 4 of 15 school days (27%) with 2 consecutive absences; the elevated threshold is 25%.",
      "evidence": {
        "window_days": 15,
        "absences": 4,
        "absence_rate": 0.267,
        "threshold": 0.25,
        "signals": ["elevated_absence_rate", "declining_trend"]
      },
      "created_at": "2026-12-04T08:00:00Z",
      "decided_at": null,
      "decided_by": null
    }
  ],
  "page": 1,
  "page_size": 25,
  "total": 12
}
```

### `GET /api/v1/approvals/{id}`

Returns the full suggestion, including original payload, edited payload,
evidence, explanation, audit summary, and linked message drafts.

### `POST /api/v1/approvals/{id}/approve`

Request:

```json
{ "note": "Approved for counselor follow-up." }
```

Response `200` with the updated suggestion.

### `POST /api/v1/approvals/{id}/edit`

Request:

```json
{
  "payload": { "message_body": "Edited text approved by staff." },
  "note": "Shortened for clarity."
}
```

Response `200` with `status: "edited"`, the new payload, and the original
payload preserved.

### `POST /api/v1/approvals/{id}/reject`

Request:

```json
{ "reason": "Student's guardian already contacted." }
```

Response `200` with `status: "rejected"`.

### `POST /api/v1/approvals/{id}/execute`

Executes an approved or edited suggestion through the mock channel. Returns
`409` if the item is not approved or edited. Response includes the execution
record and audit event id.

## 6. Attendance

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/v1/attendance/import` | Upload attendance CSV |
| `GET` | `/api/v1/attendance/records` | Query records by student, class, date range |
| `GET` | `/api/v1/attendance/warnings` | List generated warnings and status |
| `GET` | `/api/v1/attendance/warnings/{id}` | Warning detail with evidence |

CSV columns (v1): `student_external_id,date,status,note`. Allowed statuses:
`present`, `absent`, `late`, `excused`.

## 7. Timetable and substitutions

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/v1/timetable/import` | Upload timetable CSV |
| `GET` | `/api/v1/timetable/slots` | Query slots by day, class, staff, room |
| `GET` | `/api/v1/substitutions/{slot_id}/candidates` | Ranked candidates with score breakdown |
| `POST` | `/api/v1/substitutions/{slot_id}/suggest` | Create a substitution suggestion |

CSV columns (v1): `class_external_id,subject,staff_external_id,room_external_id,day,start_time,end_time`.

Ranking response example:

```json
{
  "slot_id": "slot_...",
  "candidates": [
    {
      "staff_id": "stf_...",
      "staff_name": "Teacher B",
      "total_score": 0.87,
      "components": {
        "free_period": 1.0,
        "subject_match": 0.8,
        "workload_fairness": 0.75
      },
      "explanation": "Free in this period, teaches the subject, and is below the weekly load cap."
    }
  ]
}
```

## 8. Resources

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/resources/rooms` | List rooms and capacities |
| `GET` | `/api/v1/resources/clashes` | Detect room or resource double-booking |
| `POST` | `/api/v1/resources/clashes/{id}/suggest` | Create a resolution suggestion |

## 9. Parent communication

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/v1/parents/drafts` | Create a draft in `en`, `kn`, or `hi` |
| `GET` | `/api/v1/parents/drafts/{id}` | Retrieve a draft and redaction status |
| `POST` | `/api/v1/parents/drafts/{id}/send` | Send through the mock channel |
| `POST` | `/api/v1/parents/queries` | Submit a parent query for triage |
| `GET` | `/api/v1/parents/queries` | List triaged queries by category and owner |

Draft request:

```json
{
  "student_id": "stu_...",
  "language": "kn",
  "intent": "attendance_follow_up",
  "context": { "absences": 6, "window_days": 21 }
}
```

Draft response includes `subject`, `body`, `language`, `redaction_applied: true`,
and `review_status` (`draft`, `approved`, `sent`).

## 10. Digest

### `GET /api/v1/digest?date=2026-12-04`

Returns a computed digest with a ranked `today` group and a ranked `preview`
group for the next school day. Today holds up to 10 items; preview holds up to
5. Ranks reset in each group.

```json
{
  "date": "2026-12-04",
  "today": [
    {
      "scope": "today",
      "rank": 1,
      "type": "resource_clash",
      "title": "Room 12 double-booked at 10:00",
      "score": 92,
      "components": {
        "urgency": 0.85,
        "impact": 0.4,
        "time_sensitivity": 1.0,
        "confidence": 1.0,
        "effort": 0.7
      },
      "reasons": ["affects two classes", "starts within two hours"],
      "linked_id": "sug_..."
    }
  ],
  "preview": [
    {
      "scope": "preview",
      "rank": 1,
      "type": "substitution",
      "title": "Uncovered Mathematics lesson tomorrow",
      "score": 71,
      "reasons": ["no teacher assigned", "decision needed before 16:00"],
      "linked_id": "sug_..."
    }
  ]
}
```

## 11. Audit

### `GET /api/v1/audit`

Query parameters: `actor_id`, `entity_type`, `entity_id`, `action`,
`created_after`, `created_before`, `page`, `page_size`.

Response `200`:

```json
{
  "items": [
    {
      "id": "aud_...",
      "actor": { "id": "usr_...", "name": "Demo Coordinator", "role": "coordinator" },
      "entity_type": "suggestion",
      "entity_id": "sug_...",
      "action": "approved",
      "before": { "status": "pending" },
      "after": { "status": "approved" },
      "created_at": "2026-12-04T09:30:00Z"
    }
  ],
  "page": 1,
  "page_size": 25,
  "total": 1
}
```

Audit records are read-only. No create, update, or delete endpoints are exposed.

## 12. Admin and operations

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/admin/users` | List users and roles |
| `POST` | `/api/v1/admin/users` | Create a user |
| `PATCH` | `/api/v1/admin/users/{id}` | Update role or active status |
| `GET` | `/api/v1/admin/imports` | Import history |
| `POST` | `/api/v1/admin/seed` | Rebuild synthetic demo data (development only) |

## 13. Health

`GET /health` returns service and database status. It is not versioned and
requires no authentication.
