# Product Inputs — Step 0

**Owner:** Lahari
**Status:** Ready for contract freeze. All four gate decisions are confirmed
(section 4); workstream sign-off remains.
**Purpose:** Give Naveen, Premswaroop, and Dhaatri concrete, testable inputs
before the API contract is frozen in Step 1.

## 1. Documents

| Document | What it freezes |
|---|---|
| [rules-and-thresholds.md](rules-and-thresholds.md) | Attendance windows and risk levels, substitution gates and weights, digest weights, clash severity, message limits, triage thresholds, effort baselines |
| [triage-taxonomy.md](triage-taxonomy.md) | Parent query categories, priorities, owners, escalation, confidence handling, safety overrides |
| [tone-guide.md](tone-guide.md) | English, Kannada, and Hindi voice, structure, phrasing, samples, glossary, review checklist |
| [proposal-fields.md](proposal-fields.md) | Common envelope, six proposal types, evidence schemas, decision actions, edge states, LLM allowlist |

## 2. Key decisions already fixed

- Attendance window: 15 school days; minimum 10 scheduled days.
- Attendance risk score weights: 45% absence, 25% consecutive, 20% trend,
  10% lates.
- Attendance levels: watch ≥ 25, elevated ≥ 45, critical ≥ 70, with override
  rules for consecutive absences and unexcused rate.
- Substitution: eligibility gates first, then 40% free period, 35% subject
  match, 25% workload fairness.
- Digest: today's top 10 plus up to 5 next-day preview items; weights
  35/25/20/10/10 for urgency, impact, time sensitivity, confidence, effort.
- Digest items are a computed view; dismissal is an audit event.
- Weekly teaching load cap: 30 periods.
- P0 SLA school hours: 8:00–16:00 local; after-hours P0 still escalates.
- Clash severity: critical today within 4 hours; high today/tomorrow or two or
  more classes; medium otherwise.
- Parent messages: one concern, 60–120 words, maximum 900 characters, 320 for
  SMS, grade 6–8 reading level.
- Triage: suggest at confidence ≥ 0.75, flag review at 0.60–0.74, `UNCLEAR`
  below 0.60; P0 never auto-drafted.
- Six proposal types with a shared envelope and one approval workflow.

## 3. Handoff by workstream

**Naveen (Step 1):**
- Use `proposal-fields.md` for the OpenAPI v1 schemas.
- Encode enums exactly as written.
- Implement `409 invalid_transition` for invalid decisions.
- Audit every decision with before/after state.
- Expose the digest as `{date, today: [], preview: []}`; ranks reset per group.
- Do not persist digest items; record dismissals as audit events.
- Use 30 periods as the weekly load cap in seed data and scoring.

**Premswaroop (Step 2):**
- Implement the formulas in `rules-and-thresholds.md` as pure functions.
- Keep scores deterministic and expose every component in evidence.
- Use the LLM allowlist in `proposal-fields.md` section 9.
- Add leak tests for every redaction category in `docs/privacy.md`.

**Dhaatri (Step 3):**
- Every screen must render `explanation` and `evidence`.
- Show `translation_status` warnings for unreviewed Kannada and Hindi.
- Handle `insufficient_data`, `no_candidate`, `low_confidence`, `stale`, and
  `needs_human_review`.
- Do not hide a decision behind a single click; confirm approve, edit, and
  reject.

**Lahari (Step 4):**
- Turn the tone-guide samples into templates with ids and versions.
- Convert the QA scenarios into acceptance tests.
- Verify privacy documentation against the implemented redaction.
- Rehearse the demo against the seeded dataset.

## 4. Confirmed gate decisions

| Decision | Confirmed value |
|---|---|
| Weekly teaching-period cap | 30 periods |
| Digest scope | Today plus up to 5 next-day preview items, ranked separately |
| P0 SLA school hours | 8:00–16:00 local; after-hours P0 still escalates immediately |
| Digest persistence | Computed view; dismissal recorded as an audit event |

## 5. Gate checklist — Contract inputs ready

- [x] Thresholds and formulas documented.
- [x] Triage categories, priorities, owners, and escalation documented.
- [x] EN/KN/HI tone guide with samples and glossary.
- [x] Field list and evidence schema for all six proposal types.
- [x] Edge and empty states named.
- [x] LLM context allowlist defined.
- [x] Four gate decisions confirmed by the team.
- [ ] Naveen, Premswaroop, and Dhaatri sign off on the frozen contract.

## 6. Known limitations

- Kannada and Hindi content is product-authored and not yet native-reviewed.
  Drafts must be labelled `translation_status: draft` until review is recorded.
- Effort baselines are planning assumptions, not measured outcomes.
- The taxonomy is tuned for synthetic demo queries, not production volume.
- Attachments and real messaging integrations are out of scope.
