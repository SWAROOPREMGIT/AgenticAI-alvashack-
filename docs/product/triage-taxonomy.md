# Parent Query Triage Taxonomy

**Owner:** Lahari (product and governance)
**Status:** v1.0 — contract input for the freeze in Step 1.

The triage system classifies an incoming parent or guardian query, suggests an
owner and priority, and records why. It never sends an automatic reply and never
closes a query without a staff decision.

## 1. Required fields for every query

| Field | Description |
|---|---|
| `query_ref` | Opaque identifier |
| `language` | `en`, `kn`, or `hi` |
| `channel` | `email`, `sms`, `app`, or `in_person` |
| `received_at` | ISO 8601 UTC timestamp |
| `body_redacted` | Text with PII replaced, safe for model input |
| `category` | One code from the table below, or `UNCLEAR` |
| `subcategory` | Short free-text label from the taxonomy |
| `priority` | `P0`, `P1`, `P2`, or `P3` |
| `confidence` | 0.0–1.0 |
| `rationale` | Why the category and priority were chosen |
| `suggested_owner_role` | `counselor`, `teacher`, `coordinator`, or `admin` |
| `needs_human_review` | True when confidence < 0.75 or a safety signal exists |
| `escalation` | `{required, to_role, reason}` |
| `sla_due_at` | ISO 8601 UTC timestamp |
| `status_suggestion` | `pending`, `approved`, `edited`, or `rejected` |

## 2. Categories

| Code | Definition | Default owner | Default priority | Examples |
|---|---|---|---|---|
| `SAFEGUARDING` | Abuse, neglect, self-harm, threats, or immediate danger to a child | `counselor` (escalate to `admin`) | `P0` | "My child is being hurt at home"; "She said she wants to hurt herself" |
| `HEALTH_SAFETY` | Medical event, injury, allergy, hygiene, or campus safety | `counselor` | `P0` or `P1` | "He fell in the playground"; "There is no drinking water" |
| `ATTENDANCE` | Absence, late arrival, attendance records, leave requests | `counselor` | `P1` | "She was absent because of fever"; "Why is the register marked absent?" |
| `ACADEMIC` | Grades, exams, homework, promotion, learning progress | `teacher` | `P2` | "Can we review the maths test?"; "He is struggling with reading" |
| `BEHAVIOUR` | Classroom incidents, bullying, discipline, peer conflict | `counselor` | `P1` | "Another student is teasing her"; "He was sent out of class" |
| `SPECIAL_NEEDS` | Accommodations, therapy, learning support, accessibility | `counselor` | `P1` | "She needs extra time in exams"; "The stairs are difficult for him" |
| `FEES` | Fee payments, receipts, concessions, scholarships | `admin` | `P2` | "I paid last week but received a reminder"; "How do I apply for a concession?" |
| `TRANSPORT` | Bus routes, pickup, drop-off, transport safety | `coordinator` | `P1` | "The bus did not arrive today"; "Can pickup move to 4 pm?" |
| `EVENTS` | Trips, meetings, schedules, celebrations, closures | `coordinator` | `P3` | "What time is the parent meeting?"; "Is school open on Friday?" |
| `COMPLAINT` | Complaint about staff, service, or a school process | `admin` | `P1` | "The teacher shouted at my child"; "No one answered the office phone" |
| `GENERAL` | Requests that fit no other category | `admin` | `P3` | "Please share the school calendar"; "Who do I contact about uniforms?" |
| `UNCLEAR` | Not enough context to classify safely | `admin` | `P2` | "Please call me"; "Regarding yesterday" |

## 3. Priority rules

| Priority | Meaning | Response target |
|---|---|---|
| `P0` | Immediate risk to safety or wellbeing | 15 minutes during school hours; escalate immediately after hours |
| `P1` | Urgent, needs a decision today | Same school day |
| `P2` | Needs a response within a day | 24 hours |
| `P3` | Routine | 3 school days |

Rules:

- Any safeguarding keyword or credible safety signal forces `P0` and
  `needs_human_review = true`.
- Safety signals override sentiment and length.
- A deadline mentioned by the parent ("today", "tomorrow", "before the exam")
  raises priority by one level, capped at `P1`.
- A repeat query from the same guardian within 48 hours raises priority by one
  level, capped at `P1`.
- Negative sentiment alone does not raise priority.
- A query that mentions legal action or a regulator goes to `admin` with
  `needs_human_review = true`.

## 4. Routing matrix

| Category | Primary owner | Escalation |
|---|---|---|
| `SAFEGUARDING` | `counselor` | `admin` immediately, then principal or designated safeguarding lead |
| `HEALTH_SAFETY` | `counselor` | `admin` for campus-wide issues |
| `ATTENDANCE` | `counselor` | `coordinator` if timetable records are disputed |
| `ACADEMIC` | `teacher` | `coordinator` for cross-class issues |
| `BEHAVIOUR` | `counselor` | `admin` for repeated or violent incidents |
| `SPECIAL_NEEDS` | `counselor` | `admin` for resource or policy decisions |
| `FEES` | `admin` | None in the demo |
| `TRANSPORT` | `coordinator` | `admin` for safety incidents |
| `EVENTS` | `coordinator` | None |
| `COMPLAINT` | `admin` | None in the demo |
| `GENERAL` | `admin` | None |
| `UNCLEAR` | `admin` | None until reviewed |

## 5. Confidence handling

| Confidence | Behavior |
|---|---|
| ≥ 0.75 | Suggest category, owner, and priority |
| 0.60–0.74 | Suggest, set `needs_human_review = true`, show alternatives |
| < 0.60 | Return `UNCLEAR`, set `needs_human_review = true` |

The model must return a rationale. A missing or empty rationale forces
`needs_human_review = true`.

## 6. Trilingual examples

| Language | Query | Category | Priority |
|---|---|---|---|
| English | "My daughter has fever and will miss school today." | `ATTENDANCE` | `P1` |
| Kannada | "ನನ್ನ ಮಗಳಿಗೆ ಜ್ವರ ಇದೆ, ಇಂದು ಶಾಲೆಗೆ ಬರುವುದಿಲ್ಲ." | `ATTENDANCE` | `P1` |
| Hindi | "मेरी बेटी को बुखार है, आज स्कूल नहीं आएगी।" | `ATTENDANCE` | `P1` |
| English | "A bigger boy pushed my son in the bus and he is scared." | `BEHAVIOUR` or `SAFEGUARDING` if credible threat | `P0` review |
| Kannada | "ಬಸ್ನಲ್ಲಿ ದೊಡ್ಡ ಹುಡುಗ ನನ್ನ ಮಗನನ್ನು ತಳ್ಳಿದನು, ಅವನಿಗೆ ಭಯವಾಗಿದೆ." | `BEHAVIOUR` | `P1` |
| Hindi | "बस में एक बड़े लड़के ने मेरे बेटे को धक्का दिया, वह डर गया है।" | `BEHAVIOUR` | `P1` |
| English | "I paid the term fee on Monday but the app still shows pending." | `FEES` | `P2` |
| Kannada | "ಸೋಮವಾರ ಶುಲ್ಕ ಪಾವತಿಸಿದ್ದೇನೆ, ಆದರೆ ಆ್ಯಪ್ನಲ್ಲಿ ಬಾಕಿ ಎಂದು ತೋರಿಸುತ್ತಿದೆ." | `FEES` | `P2` |
| Hindi | "मैंने सोमवार को शुल्क भर दिया, लेकिन ऐप में बकाया दिख रहा है।" | `FEES` | `P2` |

Note: the Kannada and Hindi examples are product drafts and require
native-speaker review before they are used as evaluation data.

## 7. Safety overrides

The following always force human review and block any drafted reply:

- self-harm, suicide, abuse, neglect, violence, or threats;
- a child missing from school with an unknown reason;
- medical emergency or hospitalization;
- allegations against a staff member;
- requests for another student's personal information;
- legal action or media contact.

For these, the system suggests only: "Escalate to [role] now." It does not draft
a substantive response.

## 8. Allowed and prohibited actions

Allowed:

- suggest a category, priority, owner, and SLA;
- suggest a short acknowledgement for low-risk categories after staff approval;
- request missing information from the parent through a staff-approved draft.

Prohibited:

- auto-replying or auto-closing any query;
- promising a grade change, fee waiver, admission, or disciplinary outcome;
- giving medical or legal advice;
- sharing another student's information;
- naming a staff member in a complaint response before an investigation;
- using the model's category as final without a staff decision.

## 9. Data handling

- The classifier receives `body_redacted` and metadata only.
- Raw sender contact details stay in the database and are never sent to the
  provider.
- Store the matched signals and rationale, not hidden chain-of-thought.
- Attachments are out of scope for the demo; flag them for manual review.
- Queries from unknown senders are `needs_human_review = true`.

## 10. Demo scenarios to cover

1. Attendance query with a same-day absence note.
2. Fee receipt dispute routed to admin.
3. Transport delay with safety concern routed to coordinator and escalated.
4. Safeguarding message that must stop the automation and escalate.
5. Ambiguous one-line message that becomes `UNCLEAR`.

## 11. Confirmed and deferred decisions

Confirmed:

- P0 SLA window: 8:00–16:00 local school hours; after-hours P0 still escalates
  immediately.
- Escalation targets are roles, not named people.

Deferred defaults for v1 (non-blocking):

- `BEHAVIOUR` and `SAFEGUARDING` share the counselor queue, with a priority
  badge rather than a separate screen.
- Attachments are flagged for manual review and do not appear in the demo flow.
