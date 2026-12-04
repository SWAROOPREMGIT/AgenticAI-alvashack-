# Rules and Thresholds

**Owner:** Lahari (product and governance)
**Status:** v1.0 — contract input for the freeze in Step 1.
**Scope:** Synthetic school data used by the demo. All values are configurable
constants; changing one requires a product update, a test, and a note in the
contribution log.

## 1. Conventions

- Only school days count (Monday–Friday, excluding declared holidays).
- Rates are decimals from `0.0` to `1.0`.
- Component scores are `0.0`–`1.0`; total scores are integers `0`–`100`.
- A "late" arrival is more than 10 minutes after the lesson start.
- "Unexcused" means absent without an approved reason. Excused absences are
  excluded from unexcused counts but shown in the evidence.
- A missing attendance row is **not** an absence. Only explicit `absent`
  statuses count.
- Minimum evidence: 10 scheduled school days in the window. Below that, return
  `insufficient_data` and create no warning.

## 2. Attendance early warning

### 2.1 Evaluation window

| Parameter | Value |
|---|---|
| Window | Trailing 15 school days |
| Trend split | Last 5 school days vs the previous 10 |
| Minimum scheduled days | 10 |
| Duplicate suppression | One active warning per student per 7 calendar days, unless the level escalates |

### 2.2 Evidence fields

| Field | Definition |
|---|---|
| `scheduled_days` | School days in the window with a timetable obligation |
| `absent_days` | Days explicitly marked absent |
| `excused_days` | Absent days with an approved reason |
| `unexcused_days` | `absent_days - excused_days` (never below zero) |
| `late_days` | Days marked late |
| `absence_rate` | `absent_days / scheduled_days` |
| `unexcused_rate` | `unexcused_days / scheduled_days` |
| `current_consecutive` | Absences in the current unbroken run, ending on the latest school day |
| `longest_consecutive` | Longest unbroken absence run in the window |
| `recent_rate` | Absence rate over the last 5 school days |
| `prior_rate` | Absence rate over the previous 10 school days |
| `trend_delta` | `recent_rate - prior_rate` (positive means worsening) |

### 2.3 Risk score

```text
absence_component     = min(1, absence_rate / 0.40)
consecutive_component = min(1, current_consecutive / 5)
trend_component       = clamp((trend_delta + 0.10) / 0.30, 0, 1)
late_component        = min(1, late_days / 5)

score = round(100 * (
    0.45 * absence_component +
    0.25 * consecutive_component +
    0.20 * trend_component +
    0.10 * late_component
))
```

The score is deterministic and must be reproducible in tests.

### 2.4 Risk levels

| Level | Rule (any one) |
|---|---|
| `critical` | score ≥ 70, or `current_consecutive` ≥ 10, or `unexcused_rate` ≥ 0.30 |
| `elevated` | score ≥ 45, or `current_consecutive` ≥ 5, or `unexcused_rate` ≥ 0.20 |
| `watch` | score ≥ 25, or `current_consecutive` ≥ 3, or `absence_rate` ≥ 0.15 |
| `none` | None of the above |

Rules:

- Critical overrides elevated, which overrides watch.
- If all absences are excused, cap the level at `watch` and state that in the
  explanation.
- If a student has fewer than 10 scheduled days, return `insufficient_data`.

### 2.5 Suggested interventions

| Level | Suggested actions (ordered) |
|---|---|
| `watch` | Teacher check-in within 2 school days; monitor for 5 school days |
| `elevated` | Counselor review within 1 school day; optional parent message draft; attendance follow-up plan |
| `critical` | Counselor contact same day; admin notification; parent message draft; re-entry meeting offer |

Every intervention includes an `owner_role`, a `due_in_school_days`, and a
`rationale` tied to the evidence.

### 2.6 Safety and edge cases

- Never state a diagnosis or assume a cause for absence.
- A medical flag suppresses the parent-message suggestion but keeps the
  counselor review.
- Family or transport issues may be recorded as context, not as conclusions.
- No parent message is sent automatically; it is a separate pending proposal.
- If attendance data is incomplete, show `insufficient_data`; do not guess.

## 3. Substitution ranking

### 3.1 Eligibility gates

A candidate is eligible only if all are true:

1. Free in the affected slot (no overlapping timetable commitment).
2. Not absent or on approved leave that day.
3. Projected weekly load does not exceed the cap (default 30 periods).
4. Qualified for the subject, or approved as a general substitute.
5. Taking the slot creates no room or staff clash.

Candidates who fail a gate are excluded and the reason is stored in the
candidate's `eligibility` object.

### 3.2 Score

```text
free_period_score       = 1.0 if free (gate), else excluded
subject_match_score     = 1.0 exact subject
                          0.6 related subject or same department
                          0.3 approved general substitute
                          0.0 unqualified (excluded unless policy allows)
workload_fairness_score = 1 - clamp(projected_weekly_periods / max_weekly_periods, 0, 1)

total = round(100 * (
    0.40 * free_period_score +
    0.35 * subject_match_score +
    0.25 * workload_fairness_score
))
```

- `projected_weekly_periods` includes approved substitutions and the slot being
  filled.
- The free-period component is constant for eligible candidates by design; it
  proves the gate and keeps the explanation complete.
- Return at most 5 candidates, sorted by total score.
- Tie-breakers, in order: higher subject match, lower projected load, lower
  staff reference in lexical order.
- If no candidate is eligible, return a `no_candidate` proposal assigned to the
  coordinator for manual review. Do not relax qualifications silently.
- If the best score is below 50, keep the proposal but flag `low_confidence`.

### 3.3 Explanation requirements

The explanation must name the top candidate and state:

- that they are free in that period;
- the subject match level;
- their projected weekly load against the cap;
- any trade-off the coordinator should know about.

## 4. Daily digest ranking

### 4.1 Weights

| Component | Weight | Definition |
|---|---|---|
| Urgency | 35 | Severity of the underlying item |
| Impact | 25 | Students and classes affected |
| Time sensitivity | 20 | How soon a decision is needed |
| Confidence | 10 | Completeness of evidence |
| Effort | 10 | Inverse of estimated staff minutes |

```text
digest_score = round(100 * (
    0.35 * urgency +
    0.25 * impact +
    0.20 * time_sensitivity +
    0.10 * confidence +
    0.10 * effort
))
```

### 4.2 Component values

| Component | Value |
|---|---|
| Urgency | Safeguarding P0 = 1.0; critical = 1.0; high/alert = 0.85; elevated/P1 = 0.75; medium/P2 = 0.5; watch/P3 = 0.4; low = 0.2 |
| Impact | `min(1, affected_students / 30)` or `min(1, affected_classes / 5)`; safeguarding = 1.0 |
| Time sensitivity | Due today = 1.0; tomorrow = 0.7; this week = 0.4; later = 0.1; a clash starting within 2 hours = 1.0 |
| Confidence | All required evidence present = 1.0; partial = 0.7; low = 0.4 |
| Effort | ≤5 min = 1.0; ≤15 min = 0.7; ≤30 min = 0.4; ≤60 min = 0.2; >60 min = 0.1 |

### 4.3 Selection rules

- Top 10 items for the selected school day.
- Up to 5 preview items for the next school day, labelled `preview`.
- Preview items are ranked separately and do not displace the top 10 for today.
- If an item would appear in both groups, keep it only in today's group.
- Exclude items already approved, edited, rejected, or executed.
- De-duplicate by `(type, entity_id)`; keep the highest-scoring item.
- Tie-break: urgency descending, due time ascending, creation time ascending,
  id ascending.
- Show the two strongest reasons for each item, not a generic label.

## 5. Resource and room clashes

- Overlap test: `start < other.end AND end > other.start`.
- Back-to-back bookings are not a clash.
- Clash kinds: `room`, `resource`, `staff`.
- Severity:
  - `critical`: today and starts within 4 hours;
  - `high`: today or tomorrow, or two or more classes affected;
  - `medium`: all other confirmed clashes.
- Resolution options are ranked:
  1. move to a free suitable room in the same period;
  2. move the lesson to another free period the same day;
  3. reassign an eligible staff member;
  4. merge or cancel with coordinator approval.
- The recommended option must show its impact on classes, students, and staff.

## 6. Parent message limits

| Rule | Value |
|---|---|
| Language | `en`, `kn`, `hi` |
| Length | 60–120 words; maximum 900 characters |
| SMS variant | Maximum 320 characters |
| Reading level | Grade 6–8 equivalent |
| Concerns per message | Exactly one |
| Students referenced | Only the subject student |
| Send behavior | Mock channel only; requires approval |

Required structure: greeting, factual observation, why it matters, one clear
request, offer of support, closing with a contact route.

Prohibited: diagnoses, medication details, discipline sanctions, legal threats,
comparisons with other students, labels such as "at risk" or "errant", other
students' names, staff personal phone numbers.

## 7. Parent query triage thresholds

| Rule | Value |
|---|---|
| Suggest category | Confidence ≥ 0.75 |
| Suggest but flag review | Confidence 0.60–0.74 |
| Unclear | Confidence < 0.60 |
| P0 response target | 15 minutes during school hours; immediate escalation after hours |
| P1 response target | Same school day |
| P2 response target | Within 24 hours |
| P3 response target | Within 3 school days |

No auto-send for any category. P0 is always human-handled. See
`triage-taxonomy.md` for categories and routing.

## 8. Administrative effort metrics

Baseline minutes are planning assumptions, not measured facts:

| Task | Baseline minutes |
|---|---|
| Attendance review and follow-up | 6 |
| Substitution search and confirmation | 8 |
| Clash investigation and resolution | 10 |
| Parent message drafting | 12 |
| Parent query triage | 4 |

Rules:

- Count a task as completed only when it reaches `approved`, `edited`, or
  `executed`.
- Rejected items count as zero minutes saved but still record review time.
- Display the baseline assumptions next to any total.
- Never present the result as a measured percentage improvement.
- Report counts and estimated minutes, not invented productivity claims.

## 9. Change control

1. Update this document with the new value and rationale.
2. Add or update a test that proves the behavior.
3. Note the change in the owner's contribution log.
4. Re-run the affected workstream's tests before the contract freeze.

## 10. Confirmed decisions

- Weekly teaching-period cap: **30 periods**.
- Digest scope: **selected school day plus up to 5 next-day preview items**.
- P0 school-hours window: **8:00–16:00 local**; after-hours P0 still escalates
  immediately.
- Digest persistence: **computed view**; dismissal is recorded as an audit
  event.
- Excused absences: count in the overall absence rate, do not trigger the
  unexcused override, and cap an all-excused student at `watch`.

## 11. Deferred, non-blocking decisions

- Whether the demo shows a separate safeguarding queue.
- Whether the digest preview is visible on the same screen or behind a tab.
- Exact wording for the after-hours P0 escalation notice.
