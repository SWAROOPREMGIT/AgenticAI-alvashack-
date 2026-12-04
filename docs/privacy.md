# Privacy and Data Protection Baseline

**Status:** Baseline policy for the scaffold. Controls described here are
requirements for Tasks 1, 2, and 4 and must be verified against the
implementation before the project is declared finished.

## 1. Principles

1. **Synthetic data only.** The repository and demo use generated student,
   staff, and parent records. No real school data is collected or processed.
2. **Data minimization.** Collect only the fields required for a feature.
3. **Human oversight.** No outbound message or schedule change without a
   recorded staff decision.
4. **Redact before model calls.** PII is removed or tokenized before any request
   leaves the application.
5. **Traceability.** Every decision and execution is recorded in an append-only
   audit log.
6. **Least privilege.** Roles receive only the access needed for their duties.

## 2. Data inventory

| Data | Classification | Purpose | Storage |
|---|---|---|---|
| Student name | Personal data (synthetic) | Identification in staff workflows | Database, seed files |
| Student identifier | Personal data (synthetic) | Joining attendance and timetable records | Database |
| Guardian contact | Personal data (synthetic) | Parent communication drafts | Database |
| Attendance status | Sensitive operational data (synthetic) | Early-warning detection | Database |
| Staff name and subjects | Personal data (synthetic) | Substitution ranking | Database |
| Timetable and rooms | Operational data | Clash detection and digest | Database |
| Parent query text | Personal data (synthetic) | Triage and response drafting | Database |
| Audit events | Operational and accountability data | Oversight and traceability | Append-only table |
| Credentials | Secret | Authentication | Hashed passwords only |

No special-category data (health, religion, caste, biometrics) is required for
the demo. Do not add such fields without explicit approval and a documented
safeguard.

## 3. Data flow and redaction boundary

```text
CSV import → validation → database
database → suggestion builder → PII redaction → LLM provider
LLM response → token restoration → validation → pending suggestion
staff decision → audit event → mock send record
```

The redaction boundary is mandatory:

- Raw names, phone numbers, email addresses, addresses, and student or staff
  identifiers are replaced with stable tokens before serialization.
- Token mapping stays in application memory or a local protected store and is
  never sent to the provider.
- The restored response is validated and stored locally.
- A leak test inspects the outbound payload and fails if any raw PII value is
  present.

## 4. PII categories and treatment

| Category | Example | Treatment before LLM |
|---|---|---|
| Person name | Student or guardian name | Replace with `[PERSON_1]` |
| Phone number | `+91...` | Replace with `[PHONE_1]` |
| Email address | `name@example.edu` | Replace with `[EMAIL_1]` |
| Student/staff ID | `STU-1042` | Replace with `[STUDENT_ID_1]` / `[STAFF_ID_1]` |
| Address | Street or locality | Replace with `[ADDRESS_1]` |
| Free-text note | Attendance note | Review for embedded identifiers before sending |

Redaction must cover structured fields and free-text notes. Regex-only detection
is insufficient by itself; the implementation must document its limits and test
known edge cases.

## 5. Access control

Planned role matrix:

| Capability | Admin | Coordinator | Counselor | Teacher |
|---|---|---|---|---|
| View approvals | Yes | Yes | Yes | Own items only |
| Approve substitutions | Yes | Yes | No | No |
| Approve attendance interventions | Yes | Yes | Yes | No |
| View parent drafts | Yes | Yes | Yes | No |
| Send parent messages (mock) | Yes | Yes | Yes | No |
| View audit log | Yes | Yes | Limited | No |
| Manage users and imports | Yes | No | No | No |

Server-side enforcement is required. UI hiding is not a security control. The
final matrix must be verified by tests in Task 1 and recorded in Task 4's QA log.

## 6. Retention and deletion

- Demo data persists only for the life of the development environment.
- A documented reset command must rebuild synthetic data from scratch.
- Audit events are retained for the demo and are not edited or deleted through
  the application.
- No production retention schedule exists because no production deployment is
  approved.
- If real data is ever introduced, retention, deletion, and consent rules must be
  defined and approved first.

## 7. Audit requirements

Each audit event records:

- actor id, name, and role;
- entity type and id;
- action and timestamp;
- previous and new state where applicable;
- request correlation id when available.

Audit events must not contain passwords, tokens, API keys, or unnecessary PII.
The audit log is append-only and read-only through the API.

## 8. Threat model (baseline)

| Threat | Impact | Planned mitigation | Verification |
|---|---|---|---|
| PII leaks to LLM provider | Privacy breach | Tokenization before calls; no raw notes | Leak tests in Task 2 |
| Unauthorized approval | Incorrect action | Server-side RBAC; audit of actor | RBAC tests in Task 1 |
| Forged or replayed decision | Loss of accountability | State machine validation; immutable events | Transition tests |
| Prompt injection in imported text | Misleading draft | Treat model output as untrusted; validate and constrain | Content tests |
| Secret committed to repository | Credential compromise | `.gitignore`, `.env.example`, review | Repository scan |
| Over-broad role access | Data exposure | Least-privilege matrix | Access tests |
| Audit tampering | Lost traceability | Append-only model and API | API tests |
| CSV injection or malformed rows | Data corruption | Row validation; reject invalid input | Import tests |
| Cross-site data exposure | Session compromise | CORS allowlist; token expiry | Configuration review |

## 9. Model-provider rules

- The default provider is the offline mock; no network call is made by default.
- A hosted provider is enabled only through environment variables and explicit
  team approval.
- Send only redacted text and the minimum context needed for the task.
- Do not send complete database rows or full CSV files.
- Log provider failures without logging prompt contents that may contain PII.
- Record which provider was used for a generated draft when a hosted provider is
  enabled.

## 10. Human oversight policy

- Every suggestion is `pending` until a staff member acts.
- The interface must show the explanation and evidence used for the suggestion.
- Rejection reasons are stored when provided.
- No bulk auto-approval is permitted in the demo.
- The system must never describe a suggestion as a confirmed fact; wording must
  make clear that a human decided.

## 11. Open items

- Confirm whether any hosted LLM will be used during judging.
- Define review ownership for Kannada and Hindi translations.
- Verify redaction coverage against real-world note formats, not only seeds.
- Confirm deletion/reset procedure for the demo environment.
- Revisit the role matrix with the final feature set.
