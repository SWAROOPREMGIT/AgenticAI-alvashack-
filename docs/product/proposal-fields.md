# Proposal Field List

**Owner:** Lahari (product and governance)
**Status:** v1.0 — contract input for the freeze in Step 1.
**Note:** Where this document conflicts with the illustrative examples in
`docs/api-contract.md` v0.1, this document wins. Naveen updates the OpenAPI
contract during Step 1.

## 1. Conventions

- JSON uses `snake_case`.
- `*_ref` values are opaque identifiers. Display names are resolved from the
  database at render time and are never stored inside a proposal payload or
  evidence object.
- Component scores are decimals `0.0`–`1.0`. Total scores and risk scores are
  integers `0`–`100`. Confidence is `0.0`–`1.0`.
- Timestamps are ISO 8601 UTC. Local display is a frontend concern.
- Language codes are `en`, `kn`, and `hi`.
- Every proposal must have non-empty `evidence` and a human-readable
  `explanation`. A proposal without evidence is invalid.
- Unknown fields are rejected at the API boundary.

## 2. Common envelope

Every proposal type shares this envelope.

| Field | Type | Required | Notes |
|---|---|---|---|
| `id` | string | yes | Opaque proposal id |
| `type` | enum | yes | See type list below |
| `status` | enum | yes | `pending`, `approved`, `edited`, `rejected`, `executed` |
| `title` | string | yes | ≤ 120 characters |
| `summary` | string | yes | ≤ 280 characters |
| `explanation` | string | yes | ≤ 600 characters; cites evidence values |
| `evidence` | object | yes | Type-specific; see each section |
| `priority` | enum | yes | `critical`, `high`, `medium`, `low` |
| `confidence` | number | yes | 0.0–1.0 |
| `assigned_role` | enum | yes | `admin`, `coordinator`, `counselor`, `teacher` |
| `created_at` | timestamp | yes | UTC |
| `created_by` | string | yes | System actor id or import id |
| `decided_by` | string or null | no | Staff user id |
| `decided_at` | timestamp or null | no | UTC |
| `decision_note` | string or null | no | Required for reject |
| `original_payload` | object | yes | Immutable snapshot at creation |
| `edited_payload` | object or null | no | Staff-edited version |
| `execution` | object or null | no | Mock send or applied change |
| `redaction` | object | yes | See redaction section |
| `source_refs` | array | yes | `[{kind, id}]` |
| `version` | integer | yes | Starts at 1; increments on edit |

### 2.1 Type list

`attendance_warning`, `substitution`, `resource_clash`, `parent_message`,
`parent_query_triage`, `digest_item`.

### 2.2 Decision actions

| Action | Allowed from | Effect |
|---|---|---|
| `approve` | `pending` | `approved`; audit event |
| `edit` | `pending` | `edited`; stores edited payload and original |
| `reject` | `pending` | `rejected`; reason required |
| `execute` | `approved` or `edited` | `executed`; mock send or applied change |

Invalid transitions return `409 invalid_transition` and write no partial audit
row.

### 2.3 Priority mapping

The envelope uses one priority scale for every type. Type-specific values map
as follows:

| Envelope priority | Attendance | Substitution | Clash | Query triage | Parent message |
|---|---|---|---|---|---|
| `critical` | risk `critical` | Starts within 2 hours, or `no_candidate` | `critical` | `P0` | Linked item is critical |
| `high` | risk `elevated` | Same school day | `high` | `P1` | Linked item is high |
| `medium` | risk `watch` | Future day | `medium` | `P2` | Linked item is medium |
| `low` | No warning | Optional cover | Informational | `P3` | Routine update |

The type-specific `priority` (for example `P0`–`P3`) stays in the payload for
domain display; the envelope `priority` is the value used for sorting and RBAC.

### 2.4 Redaction object

| Field | Type | Notes |
|---|---|---|
| `applied` | boolean | True when the LLM context was redacted |
| `categories` | array | For example `["person_name", "phone", "student_id"]` |
| `provider` | string | `mock` or the configured provider |
| `model` | string or null | Model identifier when a hosted provider is used |
| `translation_status` | enum or null | `native_reviewed`, `reviewed`, `draft`, `machine` |

## 3. `attendance_warning`

**Purpose:** Surface a student whose attendance pattern needs support.

### 3.1 Payload

| Field | Type | Required | Notes |
|---|---|---|---|
| `student_ref` | string | yes | Opaque student id |
| `class_ref` | string | yes | Opaque class id |
| `window` | object | yes | `{start, end, school_days}` |
| `metrics` | object | yes | See evidence fields in `rules-and-thresholds.md` |
| `risk` | object | yes | `{score, level, signals[]}` |
| `suggested_interventions` | array | yes | At least one |
| `parent_draft_required` | boolean | yes | False when a medical flag suppresses contact |
| `suppression_reason` | string or null | no | For example `medical_leave` |

Each intervention: `{code, title, owner_role, due_in_school_days, rationale}`.

### 3.2 Evidence

```json
{
  "window": { "start": "2026-11-10", "end": "2026-12-04", "school_days": 15 },
  "metrics": {
    "scheduled_days": 15,
    "absent_days": 4,
    "excused_days": 0,
    "unexcused_days": 4,
    "late_days": 2,
    "absence_rate": 0.267,
    "unexcused_rate": 0.267,
    "current_consecutive": 2,
    "longest_consecutive": 2,
    "recent_rate": 0.4,
    "prior_rate": 0.2,
    "trend_delta": 0.2
  },
  "thresholds": [
    { "metric": "absence_rate", "observed": 0.267, "threshold": 0.25, "level": "elevated" }
  ],
  "signals": ["declining_trend", "elevated_absence_rate"]
}
```

### 3.3 Explanation requirements

Must include: window length, absence rate, threshold crossed, and current
consecutive absences. Example: "Absent on 4 of 15 school days (27%) with 2
consecutive absences; the elevated threshold is 25%."

### 3.4 Decisions

- **Approve:** create the listed follow-up actions assigned to their owner roles.
- **Edit:** staff can change interventions, due dates, or the note; the original
  stays available.
- **Reject:** reason required; no follow-up actions are created.

### 3.5 Edge states

- `insufficient_data`: no proposal is created; return an informational result.
- All absences excused: level capped at `watch`; include `all_excused: true`.
- Duplicate within 7 days: suppress unless the level escalates.

## 4. `substitution`

**Purpose:** Recommend a ranked cover teacher for an uncovered lesson.

### 4.1 Payload

| Field | Type | Required | Notes |
|---|---|---|---|
| `slot` | object | yes | `{id, class_ref, subject, date, start, end, room_ref}` |
| `absent_staff_ref` | string | yes | Opaque staff id |
| `candidates` | array | yes | Up to 5, ranked |
| `recommended_staff_ref` | string or null | yes | Null when no candidate is eligible |
| `no_candidate_reason` | string or null | yes | Set when the list is empty |
| `low_confidence` | boolean | yes | True when best score < 50 |

Each candidate:

```json
{
  "staff_ref": "stf_...",
  "score": 87,
  "components": {
    "free_period": 1.0,
    "subject_match": 1.0,
    "workload_fairness": 0.5
  },
  "projected_weekly_periods": 15,
  "max_weekly_periods": 30,
  "eligibility": {
    "free": true,
    "qualified": true,
    "within_load": true,
    "no_clash": true
  },
  "rank": 1
}
```

### 4.2 Evidence

Top candidates with component scores, the gate results, and the overlap check
result for the slot. Do not include staff personal contact details.

### 4.3 Explanation requirements

State that the top candidate is free, the subject match level, the projected
weekly load against the cap, and one trade-off if relevant.

### 4.4 Decisions

- **Approve:** assign the recommended candidate to the slot.
- **Edit:** choose another eligible candidate or add a note.
- **Reject:** reason required; the slot remains uncovered and returns to the
  coordinator queue.

### 4.5 Edge states

- No eligible candidate: `recommended_staff_ref = null`, `no_candidate_reason`
  set, assigned to `coordinator`.
- Score < 50: keep the proposal with `low_confidence = true`.
- Candidate becomes unavailable after creation: mark the proposal `stale` in the
  UI and require regeneration before approval.

## 5. `resource_clash`

**Purpose:** Resolve a room, resource, or staff double-booking.

### 5.1 Payload

| Field | Type | Required | Notes |
|---|---|---|---|
| `clash_kind` | enum | yes | `room`, `resource`, `staff` |
| `day` | date | yes | Local school day |
| `start` | time | yes | Local time |
| `end` | time | yes | Local time |
| `room_ref` | string or null | conditional | Required for room clashes |
| `resource_refs` | array | no | Shared equipment |
| `slot_refs` | array | yes | At least two overlapping slots |
| `class_refs` | array | yes | Affected classes |
| `affected_students` | integer | yes | Count, no identities |
| `severity` | enum | yes | `critical`, `high`, `medium` |
| `resolution_options` | array | yes | At least one |
| `recommended_option` | string or null | yes | Option code |

Each resolution option:
`{code, title, description, impact, requires}`. `impact` must state the effect
on classes, students, and staff.

### 5.2 Evidence

```json
{
  "overlaps": [
    { "slot_ref": "slot_a", "class_ref": "cls_a", "start": "10:00", "end": "10:45" },
    { "slot_ref": "slot_b", "class_ref": "cls_b", "start": "10:15", "end": "11:00" }
  ],
  "severity_reason": "starts within 4 hours",
  "free_room_check": true
}
```

### 5.3 Explanation requirements

Name the room or resource, the overlapping time, and the classes affected.

### 5.4 Decisions

- **Approve:** apply the recommended resolution to the timetable.
- **Edit:** choose another resolution option or adjust the proposed change.
- **Reject:** reason required; keep the clash visible in the digest.

### 5.5 Edge states

- Recurring clash: include `recurrence: {frequency, until}`.
- No free room: recommend a time move and explain the constraint.

## 6. `parent_message`

**Purpose:** Draft a parent-facing message for staff review.

### 6.1 Payload

| Field | Type | Required | Notes |
|---|---|---|---|
| `student_ref` | string | yes | Opaque student id |
| `language` | enum | yes | `en`, `kn`, `hi` |
| `intent` | enum | yes | `attendance_follow_up`, `meeting_request`, `fee_reminder`, `behaviour_discussion`, `academic_progress`, `health_follow_up`, `general_update` |
| `subject` | string | yes | ≤ 120 characters |
| `body` | string | yes | 60–120 words; ≤ 900 characters |
| `char_count` | integer | yes | Computed |
| `template_id` | string | yes | Template and version used |
| `translation_status` | enum | yes | `native_reviewed`, `reviewed`, `draft`, `machine` |
| `send_channel` | string | yes | `mock` |
| `linked_suggestion_id` | string or null | no | Source warning or clash |
| `context` | object | yes | Dates and counts used |

### 6.2 Evidence

The source facts (for example absence count and window), the template id and
version, the language, and the translation review status. No raw guardian
contact details.

### 6.3 Explanation requirements

State why the message is being proposed now and which source proposal it comes
from. Example: "Drafted because the attendance warning crossed the elevated
threshold and the parent requested Kannada communication."

### 6.4 Decisions

- **Approve:** send through the mock channel and record the artifact.
- **Edit:** change subject or body; re-validate length and required structure.
- **Reject:** reason required; no send record.

### 6.5 Edge states

- Unreviewed translation: `translation_status = draft`; UI must show a warning.
- SMS variant over 320 characters: block approval and require shortening.
- Missing parent contact: keep the draft but block sending.

## 7. `parent_query_triage`

**Purpose:** Classify an incoming parent query and suggest an owner.

### 7.1 Payload

| Field | Type | Required | Notes |
|---|---|---|---|
| `query_ref` | string | yes | Opaque query id |
| `language` | enum | yes | `en`, `kn`, `hi` |
| `channel` | enum | yes | `email`, `sms`, `app`, `in_person` |
| `category` | enum | yes | See `triage-taxonomy.md` |
| `subcategory` | string | no | Short label |
| `priority` | enum | yes | `P0`, `P1`, `P2`, `P3` |
| `suggested_owner_role` | enum | yes | `admin`, `coordinator`, `counselor`, `teacher` |
| `rationale` | string | yes | Why this category and priority |
| `needs_human_review` | boolean | yes | True when confidence < 0.75 or safety signal |
| `escalation` | object | yes | `{required, to_role, reason}` |
| `sla_due_at` | timestamp | yes | UTC |
| `alternatives` | array | no | `[{category, confidence}]` |
| `suggested_response_body` | string or null | no | Null for P0 and safeguarding |

### 7.2 Evidence

Matched signals from the redacted body, the category rule that fired, the
confidence, and the priority reason. Never store the full raw body in evidence.

### 7.3 Explanation requirements

State the category, the signals that led to it, and the priority rationale.

### 7.4 Decisions

- **Approve:** assign the query to the suggested owner at the stated priority.
- **Edit:** change category, owner, or priority; record the change.
- **Reject:** mark `UNCLEAR` and route to a human queue with a reason.

### 7.5 Edge states

- P0: no drafted response; escalation only.
- Confidence < 0.60: `UNCLEAR` and human review.
- Attachments: flag for manual review; do not classify content.

## 8. `digest_item`

**Purpose:** Rank today's items and preview the next school day for a single
review screen.

### 8.1 Payload

| Field | Type | Required | Notes |
|---|---|---|---|
| `date` | date | yes | The item's school day |
| `scope` | enum | yes | `today` or `preview` |
| `rank` | integer | yes | 1-based within its scope |
| `score` | integer | yes | 0–100 |
| `components` | object | yes | `{urgency, impact, time_sensitivity, confidence, effort}` |
| `reasons` | array | yes | Exactly two short reasons |
| `linked_type` | string | yes | Proposal type |
| `linked_id` | string | yes | Proposal id |
| `status` | enum | yes | `new`, `seen`, `done`, `dismissed` |
| `due_at` | timestamp or null | no | Decision deadline |

### 8.2 Evidence

The component values and a short reference to the linked proposal's evidence.
Do not duplicate the full payload.

`digest_item` is a computed view, not a persisted proposal. Dismissal is stored
as an audit event; the item disappears from the next computed response.

### 8.3 Explanation requirements

Two concrete reasons. Example: "Room clash starts in two hours; two classes are
affected."

### 8.4 Response grouping and decisions

The digest response groups items:

```json
{
  "date": "2026-12-04",
  "today": [{ "scope": "today", "rank": 1 }],
  "preview": [{ "scope": "preview", "rank": 1 }]
}
```

- `today` holds up to 10 items; `preview` holds up to 5 items for the next school
  day. Ranks reset in each group.
- The digest item is read-only except for:
  - **Open:** navigate to the linked proposal.
  - **Dismiss:** requires a reason and writes an audit event.
  - **Snooze:** requires an until timestamp; the item returns later.
- If the linked proposal is decided before the item is opened, mark the item
  `stale` in the UI and remove it from the active ranking.

## 9. LLM context allowlist

Only these fields may be sent to a model provider, after redaction:

| Type | Allowed context |
|---|---|
| `attendance_warning` | Window length, rates, counts, risk level, signal codes, intervention codes |
| `substitution` | Subject, day, time, candidate component scores, projected load, cap |
| `resource_clash` | Clash kind, time, room label, class count, student count, severity |
| `parent_message` | Intent, language, redacted facts, tone, template id |
| `parent_query_triage` | Redacted body, language, channel, allowed category list |
| `digest_item` | Redacted title, type, component scores, reasons |

Never send: student or staff names, guardian contacts, addresses, raw free-text
notes, passwords, tokens, or full database rows.

## 10. Contract freeze checklist

- [ ] Enums for type, status, priority, role, language, and category are final.
- [ ] Required and optional fields are agreed for all six types.
- [ ] Evidence schema is agreed for all six types.
- [ ] Decision actions and invalid-transition behavior are agreed.
- [ ] Empty and edge states are agreed (`insufficient_data`, `no_candidate`,
      `stale`, `needs_human_review`).
- [ ] Score scales and rounding rules are agreed.
- [ ] LLM context allowlist is agreed with Premswaroop.
- [ ] UI can render every field without requesting extra data.
- [ ] OpenAPI v1 reflects this document.
- [ ] Naveen, Premswaroop, and Dhaatri sign off before Step 1 implementation.

## 11. Confirmed and deferred decisions

Confirmed:

- `digest_item` is a computed view, not a persisted proposal.
- The digest response has `today` (up to 10) and `preview` (up to 5) groups.
- `stale` is a UI-derived flag, not a stored API status.

Deferred defaults for v1 (non-blocking):

- No delegation endpoint; staff can change the assigned role through an edit.
- Edit reasons are optional; rejection reasons are required.
