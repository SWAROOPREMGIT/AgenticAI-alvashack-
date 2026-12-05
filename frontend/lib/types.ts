export type StaffRole = "admin" | "coordinator" | "counselor" | "teacher";

export type ProposalType =
  | "attendance_warning"
  | "substitution"
  | "resource_clash"
  | "parent_message"
  | "parent_query_triage";

export type ProposalStatus =
  | "pending"
  | "approved"
  | "edited"
  | "rejected"
  | "executed";

export type PriorityLevel = "critical" | "high" | "medium" | "low";

export type LanguageCode = "en" | "kn" | "hi";

export type TranslationStatus =
  | "native_reviewed"
  | "reviewed"
  | "draft"
  | "machine";

export type WorkspaceView =
  | "inbox"
  | "assistant"
  | "digest"
  | "timetable"
  | "communications"
  | "audit";

export interface BotMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  timestamp: string;
  redacted?: boolean;
  isError?: boolean;
}

export interface StaffAccount {
  id: string;
  name: string;
  email: string;
  role: StaffRole;
  title: string;
  twoFactorEnabled: boolean;
}

export interface RedactionMeta {
  applied: boolean;
  categories: string[];
  provider: string;
  model: string | null;
  translation_status: TranslationStatus | null;
  redacted_preview: string;
}

export interface ExecutionRecord {
  executed_at: string;
  executed_by: string;
  channel: string;
  outcome: string;
  artifact_id: string;
}

export interface AttendanceIntervention {
  code: string;
  title: string;
  owner_role: StaffRole;
  due_in_school_days: number;
  rationale: string;
}

export interface AttendanceWarningPayload {
  kind: "attendance_warning";
  student_ref: string;
  student_label: string;
  class_ref: string;
  class_label: string;
  window: { start: string; end: string; school_days: number };
  metrics: {
    scheduled_days: number;
    absent_days: number;
    excused_days: number;
    unexcused_days: number;
    late_days: number;
    absence_rate: number;
    current_consecutive: number;
    trend_delta: number;
  };
  risk: {
    score: number;
    level: "critical" | "elevated" | "watch";
    signals: string[];
  };
  suggested_interventions: AttendanceIntervention[];
  parent_draft_required: boolean;
  suppression_reason: string | null;
  staff_note: string;
}

export interface SubstitutionCandidate {
  staff_ref: string;
  staff_label: string;
  subjects: string[];
  score: number;
  components: {
    free_period: number;
    subject_match: number;
    workload_fairness: number;
  };
  projected_weekly_periods: number;
  max_weekly_periods: number;
  rank: number;
}

export interface SubstitutionPayload {
  kind: "substitution";
  slot: {
    id: string;
    class_ref: string;
    class_label: string;
    subject: string;
    date: string;
    period: number;
    start: string;
    end: string;
    room_ref: string;
    room_label: string;
  };
  absent_staff_ref: string;
  absent_staff_label: string;
  candidates: SubstitutionCandidate[];
  recommended_staff_ref: string | null;
  low_confidence: boolean;
  staff_note: string;
}

export interface ClashResolutionOption {
  code: string;
  title: string;
  description: string;
  impact: string;
  requires: string;
}

export interface ResourceClashPayload {
  kind: "resource_clash";
  clash_kind: "room" | "resource" | "staff";
  day: string;
  period: number;
  start: string;
  end: string;
  room_ref: string;
  room_label: string;
  class_refs: string[];
  class_labels: string[];
  affected_students: number;
  severity: "critical" | "high" | "medium";
  overlaps: Array<{
    slot_ref: string;
    class_label: string;
    subject: string;
    teacher_label: string;
    start: string;
    end: string;
  }>;
  resolution_options: ClashResolutionOption[];
  recommended_option: string;
  staff_note: string;
}

export interface ParentMessagePayload {
  kind: "parent_message";
  student_ref: string;
  student_label: string;
  class_label: string;
  guardian_label: string;
  language: LanguageCode;
  intent:
    | "attendance_follow_up"
    | "meeting_request"
    | "academic_progress"
    | "health_follow_up"
    | "general_update";
  subject: string;
  body: string;
  template_id: string;
  translation_status: TranslationStatus;
  send_channel: "mock_sms" | "mock_email";
  linked_suggestion_id: string | null;
}

export interface ParentQueryTriagePayload {
  kind: "parent_query_triage";
  query_ref: string;
  student_label: string;
  class_label: string;
  language: LanguageCode;
  channel: "email" | "sms" | "app" | "in_person";
  category: string;
  priority_code: "P0" | "P1" | "P2" | "P3";
  suggested_owner_role: StaffRole;
  rationale: string;
  redacted_excerpt: string;
  needs_human_review: boolean;
  escalation: {
    required: boolean;
    to_role: StaffRole | null;
    reason: string | null;
  };
  sla_due_at: string;
  suggested_response_body: string | null;
}

export type ProposalPayload =
  | AttendanceWarningPayload
  | SubstitutionPayload
  | ResourceClashPayload
  | ParentMessagePayload
  | ParentQueryTriagePayload;

export interface Proposal {
  id: string;
  type: ProposalType;
  status: ProposalStatus;
  title: string;
  summary: string;
  explanation: string;
  priority: PriorityLevel;
  confidence: number;
  assigned_role: StaffRole;
  created_at: string;
  created_by: string;
  decided_by: string | null;
  decided_at: string | null;
  decision_note: string | null;
  original_payload: ProposalPayload;
  edited_payload: ProposalPayload | null;
  execution: ExecutionRecord | null;
  redaction: RedactionMeta;
  version: number;
}

export interface DigestEntry {
  id: string;
  date: string;
  scope: "today" | "preview";
  rank: number;
  score: number;
  components: {
    urgency: number;
    impact: number;
    time_sensitivity: number;
  };
  reasons: [string, string];
  linked_type: ProposalType;
  linked_id: string;
  status: "active" | "snoozed" | "dismissed";
  snoozed_until?: string;
  dismiss_reason?: string;
  due_at: string;
}

export interface TimetableEntry {
  id: string;
  day: string;
  period: number;
  time: string;
  class_ref: string;
  class_label: string;
  subject: string;
  staff_ref: string;
  staff_label: string;
  room_ref: string;
  room_label: string;
  status: "scheduled" | "clash" | "uncovered" | "covered";
  linked_proposal_id?: string;
  note?: string;
}

export interface AuditEvent {
  id: string;
  timestamp: string;
  actor_name: string;
  actor_role: StaffRole | "system";
  action:
    | "proposal_created"
    | "proposal_approved"
    | "proposal_edited"
    | "proposal_rejected"
    | "proposal_executed"
    | "digest_dismissed"
    | "digest_snoozed"
    | "draft_submitted";
  entity_type: "proposal" | "digest" | "communication";
  entity_id: string;
  summary: string;
  before_snapshot?: string;
  after_snapshot?: string;
}

export interface SyntheticStudent {
  id: string;
  name: string;
  classRef: string;
  classLabel: string;
  guardianName: string;
  guardianPhone: string;
  preferredLanguage: LanguageCode;
}
