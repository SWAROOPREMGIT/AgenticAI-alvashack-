import type {
  LanguageCode,
  PriorityLevel,
  ProposalStatus,
  ProposalType,
  StaffRole,
} from "./types";

export function formatProposalType(type: ProposalType): string {
  switch (type) {
    case "attendance_warning":
      return "Attendance Warning";
    case "substitution":
      return "Substitution";
    case "resource_clash":
      return "Resource Clash";
    case "parent_message":
      return "Parent Message";
    case "parent_query_triage":
      return "Query Triage";
  }
}

export function formatRole(role: StaffRole | "system"): string {
  switch (role) {
    case "admin":
      return "Admin";
    case "coordinator":
      return "Coordinator";
    case "counselor":
      return "Counselor";
    case "teacher":
      return "Teacher";
    case "system":
      return "System";
  }
}

export function formatLanguage(lang: LanguageCode): string {
  switch (lang) {
    case "en":
      return "English";
    case "kn":
      return "Kannada";
    case "hi":
      return "Hindi";
  }
}

export function formatStatus(status: ProposalStatus): string {
  switch (status) {
    case "pending":
      return "Pending review";
    case "approved":
      return "Approved";
    case "edited":
      return "Edited";
    case "rejected":
      return "Rejected";
    case "executed":
      return "Executed";
  }
}

export function statusTextClass(status: ProposalStatus): string {
  switch (status) {
    case "pending":
      return "text-amber-600 dark:text-[#FBB03B]";
    case "approved":
    case "executed":
      return "text-emerald-700 dark:text-emerald-400";
    case "edited":
      return "text-sky-700 dark:text-[#38BDF8]";
    case "rejected":
      return "text-rose-700 dark:text-rose-400";
  }
}

export function priorityTextClass(priority: PriorityLevel): string {
  switch (priority) {
    case "critical":
      return "text-rose-700 dark:text-rose-400 font-semibold";
    case "high":
      return "text-amber-600 dark:text-[#FBB03B] font-medium";
    case "medium":
      return "text-slate-700 dark:text-slate-300 font-medium";
    case "low":
      return "text-slate-500 dark:text-slate-400";
  }
}

export function formatPriority(priority: PriorityLevel): string {
  switch (priority) {
    case "critical":
      return "Critical";
    case "high":
      return "High";
    case "medium":
      return "Medium";
    case "low":
      return "Low";
  }
}

export function formatShortTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleTimeString("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "UTC",
  }) + " UTC";
}

export function formatFullTimestamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return (
    date.toLocaleDateString("en-GB", {
      day: "2-digit",
      month: "short",
      timeZone: "UTC",
    }) +
    " · " +
    date.toLocaleTimeString("en-GB", {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      timeZone: "UTC",
    }) +
    " UTC"
  );
}

export function canDecideProposal(
  userRole: StaffRole,
  assignedRole: StaffRole,
): boolean {
  return userRole === "admin" || userRole === assignedRole;
}
