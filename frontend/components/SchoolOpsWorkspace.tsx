"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import type {
  AuditEvent,
  BotMessage,
  DigestEntry,
  ParentMessagePayload,
  Proposal,
  ProposalPayload,
  StaffAccount,
  TimetableEntry,
  WorkspaceView,
} from "../lib/types";
import {
  INITIAL_AUDIT_EVENTS,
  INITIAL_DIGEST,
  INITIAL_PROPOSALS,
  INITIAL_TIMETABLE,
  STAFF_ACCOUNTS,
} from "../lib/seed-data";
import { formatRole } from "../lib/format";
import { ApprovalInbox } from "./ApprovalInbox";
import { AiBotPanel } from "./AiBotPanel";
import { DailyDigestView } from "./DailyDigestView";
import { TimetableClashView } from "./TimetableClashView";
import { ParentCommsView } from "./ParentCommsView";
import { AuditLogView } from "./AuditLogView";
import {
  BotIcon,
  CalendarGridIcon,
  DigestIcon,
  GradCapIcon,
  InboxIcon,
  MenuIcon,
  MessageIcon,
  MoonIcon,
  ShieldAuditIcon,
  SunIcon,
} from "./Icons";

const VIEW_LABELS: Record<WorkspaceView, string> = {
  inbox: "Approval Inbox",
  assistant: "AI Bot",
  digest: "Daily Digest",
  timetable: "Timetable",
  communications: "Parent Messages",
  audit: "Audit Log",
};

export function SchoolOpsWorkspace() {
  const [activeView, setActiveView] = useState<WorkspaceView>("inbox");
  const [currentUser, setCurrentUser] = useState<StaffAccount>(STAFF_ACCOUNTS[0]);
  const [proposals, setProposals] = useState<Proposal[]>(INITIAL_PROPOSALS);
  const [selectedProposalId, setSelectedProposalId] = useState<string | null>(
    INITIAL_PROPOSALS[0]?.id ?? null,
  );
  const [digest, setDigest] = useState<DigestEntry[]>(INITIAL_DIGEST);
  const [timetable, setTimetable] = useState<TimetableEntry[]>(INITIAL_TIMETABLE);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>(INITIAL_AUDIT_EVENTS);

  const [botMessages, setBotMessages] = useState<BotMessage[]>([]);
  const [botDrawerOpen, setBotDrawerOpen] = useState(false);
  const [queuedBotPrompt, setQueuedBotPrompt] = useState<string | null>(null);

  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const isDark = useSyncExternalStore(
    (onStoreChange) => {
      window.addEventListener("school-ops-theme-change", onStoreChange);
      window.addEventListener("storage", onStoreChange);
      return () => {
        window.removeEventListener("school-ops-theme-change", onStoreChange);
        window.removeEventListener("storage", onStoreChange);
      };
    },
    () => window.localStorage.getItem("school-ops-theme") !== "light",
    () => true,
  );
  const [toastMessage, setToastMessage] = useState<string | null>(null);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", isDark);
  }, [isDark]);

  function toggleTheme() {
    const next = !isDark;
    window.localStorage.setItem("school-ops-theme", next ? "dark" : "light");
    window.dispatchEvent(new Event("school-ops-theme-change"));
  }

  function showNotice(msg: string) {
    setToastMessage(msg);
  }

  useEffect(() => {
    if (!toastMessage) return;
    const timer = window.setTimeout(() => setToastMessage(null), 4000);
    return () => window.clearTimeout(timer);
  }, [toastMessage]);

  function appendAudit(entry: Omit<AuditEvent, "id" | "timestamp">) {
    setAuditEvents((prev) => [
      {
        ...entry,
        id: `AUD-${1001 + prev.length}`,
        timestamp: new Date().toISOString(),
      },
      ...prev,
    ]);
  }

  function launchBotWithPrompt(prompt?: string) {
    if (prompt) {
      setQueuedBotPrompt(prompt);
    }
    if (activeView === "assistant") return;
    setBotDrawerOpen(true);
  }

  function handleApprove(id: string, note: string) {
    const now = new Date().toISOString();
    setProposals((prev) =>
      prev.map((p) =>
        p.id === id
          ? {
              ...p,
              status: "approved",
              decided_by: currentUser.name,
              decided_at: now,
              decision_note: note || null,
            }
          : p,
      ),
    );
    appendAudit({
      actor_name: currentUser.name,
      actor_role: currentUser.role,
      action: "proposal_approved",
      entity_type: "proposal",
      entity_id: id,
      summary: note
        ? `Approved proposal with note: ${note}`
        : "Approved proposal for mock channel execution.",
      before_snapshot: "status=pending",
      after_snapshot: `status=approved | decided_by=${currentUser.name}`,
    });
    showNotice(`${id} approved. Ready to execute via mock channel.`);
  }

  function handleEdit(id: string, updatedPayload: ProposalPayload, note: string) {
    const now = new Date().toISOString();
    let beforeSummary = "status=pending | version=1";
    let afterSummary = "status=edited | version=2";

    setProposals((prev) =>
      prev.map((p) => {
        if (p.id !== id) return p;
        beforeSummary = `status=${p.status} | version=${p.version}`;
        afterSummary = `status=edited | version=${p.version + 1}`;
        return {
          ...p,
          status: "edited",
          decided_by: currentUser.name,
          decided_at: now,
          decision_note: note || "Edited payload prior to execution.",
          edited_payload: updatedPayload,
          version: p.version + 1,
        };
      }),
    );

    appendAudit({
      actor_name: currentUser.name,
      actor_role: currentUser.role,
      action: "proposal_edited",
      entity_type: "proposal",
      entity_id: id,
      summary: `Edited proposal payload and preserved immutable original snapshot.${note ? ` Note: ${note}` : ""}`,
      before_snapshot: beforeSummary,
      after_snapshot: afterSummary,
    });
    showNotice(`${id} saved with edits. Original payload preserved in audit log.`);
  }

  function handleReject(id: string, reason: string) {
    const now = new Date().toISOString();
    setProposals((prev) =>
      prev.map((p) =>
        p.id === id
          ? {
              ...p,
              status: "rejected",
              decided_by: currentUser.name,
              decided_at: now,
              decision_note: reason,
            }
          : p,
      ),
    );
    appendAudit({
      actor_name: currentUser.name,
      actor_role: currentUser.role,
      action: "proposal_rejected",
      entity_type: "proposal",
      entity_id: id,
      summary: `Rejected proposal. Reason: ${reason}`,
      before_snapshot: "status=pending",
      after_snapshot: `status=rejected | reason="${reason}"`,
    });
    showNotice(`${id} rejected and recorded in audit trail.`);
  }

  function handleExecute(id: string) {
    const target = proposals.find((p) => p.id === id);
    if (!target) return;
    const payload = target.edited_payload ?? target.original_payload;
    const now = new Date().toISOString();
    const artifactId = `EXEC-2026-${String(89 + auditEvents.length).padStart(3, "0")}`;

    let channel = "mock_channel";
    let outcome = "Applied approved action via mock execution channel.";

    if (payload.kind === "resource_clash") {
      channel = "timetable_update + mock_notice";
      const chosen = payload.resolution_options.find(
        (o) => o.code === payload.recommended_option,
      );
      outcome = chosen
        ? `Applied "${chosen.title}" and updated Friday Period 3 room allocation.`
        : "Resolved room clash on timetable.";

      setTimetable((prev) =>
        prev.map((slot) => {
          if (slot.id === "SLT-FRI-P3-8A") {
            return {
              ...slot,
              status: "scheduled",
              note: "Room clash resolved — confirmed in RM-LAB",
            };
          }
          if (slot.id === "SLT-FRI-P3-9A") {
            return {
              ...slot,
              room_ref:
                payload.recommended_option === "MOVE_9A_TO_COMP"
                  ? "RM-COMP"
                  : slot.room_ref,
              room_label:
                payload.recommended_option === "MOVE_9A_TO_COMP"
                  ? "Computer Lab"
                  : slot.room_label,
              status: "scheduled",
              note:
                payload.recommended_option === "MOVE_9A_TO_COMP"
                  ? "Relocated to RM-COMP via approved resolution"
                  : "Rescheduled via approved resolution",
            };
          }
          return slot;
        }),
      );
    } else if (payload.kind === "substitution") {
      channel = "timetable_update + mock_notice";
      const chosenCand = payload.candidates.find(
        (c) => c.staff_ref === payload.recommended_staff_ref,
      );
      outcome = chosenCand
        ? `Assigned ${chosenCand.staff_label} to ${payload.slot.class_label} ${payload.slot.subject} Period ${payload.slot.period}.`
        : "Assigned approved cover teacher.";

      setTimetable((prev) =>
        prev.map((slot) =>
          slot.id === payload.slot.id
            ? {
                ...slot,
                staff_ref: chosenCand?.staff_ref ?? slot.staff_ref,
                staff_label: chosenCand
                  ? `${chosenCand.staff_label} (Cover)`
                  : slot.staff_label,
                status: "covered",
                note: `Covering for ${payload.absent_staff_label}`,
              }
            : slot,
        ),
      );
    } else if (payload.kind === "parent_message") {
      channel = payload.send_channel;
      outcome = `Recorded ${payload.language.toUpperCase()} message to ${payload.guardian_label} via ${payload.send_channel} (no external SMS/email sent).`;
    } else if (payload.kind === "attendance_warning") {
      channel = "intervention_tracker";
      outcome = `Created ${payload.suggested_interventions.length} follow-up interventions for ${payload.student_label}.`;
    } else if (payload.kind === "parent_query_triage") {
      channel = "mock_reply_queue";
      outcome = `Assigned ${payload.query_ref} to ${formatRole(payload.suggested_owner_role)} and queued approved reply.`;
    }

    setProposals((prev) =>
      prev.map((p) =>
        p.id === id
          ? {
              ...p,
              status: "executed",
              execution: {
                executed_at: now,
                executed_by: currentUser.name,
                channel,
                outcome,
                artifact_id: artifactId,
              },
            }
          : p,
      ),
    );

    appendAudit({
      actor_name: currentUser.name,
      actor_role: currentUser.role,
      action: "proposal_executed",
      entity_type: "proposal",
      entity_id: id,
      summary: outcome,
      before_snapshot: `status=${target.status}`,
      after_snapshot: `status=executed | channel=${channel} | artifact=${artifactId}`,
    });

    showNotice(`${id} executed (${artifactId}). Timetable and audit log updated.`);
  }

  function handleDismissDigest(digestId: string, reason: string) {
    setDigest((prev) =>
      prev.map((d) =>
        d.id === digestId
          ? { ...d, status: "dismissed", dismiss_reason: reason }
          : d,
      ),
    );
    appendAudit({
      actor_name: currentUser.name,
      actor_role: currentUser.role,
      action: "digest_dismissed",
      entity_type: "digest",
      entity_id: digestId,
      summary: `Dismissed digest item. Reason: ${reason}`,
      before_snapshot: "status=active",
      after_snapshot: `status=dismissed | reason="${reason}"`,
    });
    showNotice(`Digest item ${digestId} dismissed and logged.`);
  }

  function handleSnoozeDigest(digestId: string) {
    const until = new Date(Date.now() + 2 * 60 * 60 * 1000).toISOString();
    setDigest((prev) =>
      prev.map((d) =>
        d.id === digestId
          ? { ...d, status: "snoozed", snoozed_until: until }
          : d,
      ),
    );
    appendAudit({
      actor_name: currentUser.name,
      actor_role: currentUser.role,
      action: "digest_snoozed",
      entity_type: "digest",
      entity_id: digestId,
      summary: "Snoozed digest item for 2 hours.",
      before_snapshot: "status=active",
      after_snapshot: `status=snoozed | until=${until}`,
    });
    showNotice(`Digest item ${digestId} snoozed for 2 hours.`);
  }

  function handleSubmitParentDraft(
    payload: ParentMessagePayload,
    redactedPreview: string,
  ) {
    const newId = `PROP-2026-0${46 + proposals.length}`;
    const newProposal: Proposal = {
      id: newId,
      type: "parent_message",
      status: "pending",
      title: `${payload.language.toUpperCase()} parent draft for ${payload.guardian_label} (${payload.student_label})`,
      summary: `${payload.subject} — routed to Counselor approval queue before mock delivery.`,
      explanation: `Staff-initiated communication drafted via ${payload.template_id} (${payload.translation_status.replace("_", " ")}). All student and guardian identifiers were tokenized prior to drafting and restored locally for review.`,
      priority: payload.intent === "attendance_follow_up" ? "high" : "medium",
      confidence: 0.93,
      assigned_role: "counselor",
      created_at: new Date().toISOString(),
      created_by: currentUser.email,
      decided_by: null,
      decided_at: null,
      decision_note: null,
      original_payload: payload,
      edited_payload: null,
      execution: null,
      version: 1,
      redaction: {
        applied: true,
        categories: ["student_name", "guardian_name", "guardian_phone"],
        provider: "offline_mock",
        model: null,
        translation_status: payload.translation_status,
        redacted_preview: redactedPreview,
      },
    };

    setProposals((prev) => [newProposal, ...prev]);
    setSelectedProposalId(newId);
    setActiveView("inbox");

    appendAudit({
      actor_name: currentUser.name,
      actor_role: currentUser.role,
      action: "draft_submitted",
      entity_type: "proposal",
      entity_id: newId,
      summary: `Submitted ${payload.language.toUpperCase()} parent message draft (${payload.template_id}) to Approval Inbox.`,
      after_snapshot: `status=pending | channel=${payload.send_channel} | assigned_role=counselor`,
    });

    showNotice(`Draft ${newId} added to Approval Inbox for human review.`);
  }

  function handleOpenProposal(proposalId: string) {
    setSelectedProposalId(proposalId);
    setActiveView("inbox");
  }

  function handleResetDemo() {
    setProposals(INITIAL_PROPOSALS);
    setSelectedProposalId(INITIAL_PROPOSALS[0]?.id ?? null);
    setDigest(INITIAL_DIGEST);
    setTimetable(INITIAL_TIMETABLE);
    setAuditEvents(INITIAL_AUDIT_EVENTS);
    setBotMessages([]);
    showNotice("Synthetic demo workspace restored to initial state.");
  }

  const pendingCount = proposals.filter((p) => p.status === "pending").length;
  const openScheduleIssues = timetable.filter(
    (t) => t.status === "clash" || t.status === "uncovered",
  ).length;
  const executedCount = proposals.filter((p) => p.status === "executed").length;
  const activeDigestCount = digest.filter((d) => d.status === "active").length;

  const navItems: Array<{
    key: WorkspaceView;
    label: string;
    count?: number;
    icon: React.ComponentType<React.SVGProps<SVGSVGElement>>;
  }> = [
    { key: "inbox", label: "Approval Inbox", count: pendingCount, icon: InboxIcon },
    { key: "assistant", label: "AI Bot", icon: BotIcon },
    { key: "digest", label: "Daily Digest", count: activeDigestCount, icon: DigestIcon },
    {
      key: "timetable",
      label: "Timetable",
      count: openScheduleIssues,
      icon: CalendarGridIcon,
    },
    { key: "communications", label: "Parent Messages", icon: MessageIcon },
    { key: "audit", label: "Audit Log", count: auditEvents.length, icon: ShieldAuditIcon },
  ];

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between bg-white px-4 py-5 dark:bg-[#1E272E]">
      <div className="flex flex-col gap-7">
        {/* Edu School inspired Brand Wordmark */}
        <button
          type="button"
          onClick={() => {
            setActiveView("inbox");
            setMobileNavOpen(false);
          }}
          className="flex items-center gap-2.5 px-2 text-left focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#FBB03B]"
        >
          <GradCapIcon className="h-6 w-6 shrink-0 text-[#FBB03B]" />
          <span className="font-display text-lg font-bold tracking-tight text-[#1C252C] whitespace-nowrap dark:text-white">
            School Ops
          </span>
        </button>

        {/* Minimal Sidebar Navigation */}
        <nav aria-label="Workspace sidebar" className="flex flex-col gap-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = activeView === item.key;
            return (
              <button
                key={item.key}
                type="button"
                onClick={() => {
                  setActiveView(item.key);
                  setMobileNavOpen(false);
                  if (item.key === "assistant") {
                    setBotDrawerOpen(false);
                  }
                }}
                className={`flex h-10 items-center justify-between rounded-xl px-3 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FBB03B] ${
                  active
                    ? "bg-[#FBB03B]/15 text-[#B45309] dark:bg-[#FBB03B]/12 dark:text-[#FBB03B]"
                    : "text-slate-600 hover:bg-slate-100 hover:text-[#1C252C] dark:text-slate-300 dark:hover:bg-[#27333D] dark:hover:text-white"
                }`}
              >
                <span className="flex items-center gap-2.5 truncate">
                  <Icon className="h-4 w-4 shrink-0" />
                  <span className="truncate">{item.label}</span>
                </span>
                {typeof item.count === "number" && (
                  <span
                    className={`font-mono text-xs tabular-nums ${
                      active
                        ? "text-[#B45309] dark:text-[#FBB03B]"
                        : "text-slate-400 dark:text-slate-500"
                    }`}
                  >
                    {item.count}
                  </span>
                )}
              </button>
            );
          })}
        </nav>
      </div>

      {/* Sidebar Bottom Controls */}
      <div className="flex flex-col gap-3 border-t border-slate-200 pt-4 dark:border-[#2F3D47]">
        <div className="flex flex-col gap-1.5 px-1">
          <label
            htmlFor="sidebar-role-select"
            className="text-xs font-medium text-slate-500 dark:text-slate-400"
          >
            Staff role
          </label>
          <select
            id="sidebar-role-select"
            value={currentUser.id}
            onChange={(e) => {
              const found = STAFF_ACCOUNTS.find((a) => a.id === e.target.value);
              if (found) {
                setCurrentUser(found);
                showNotice(
                  `Switched role to ${found.name} (${formatRole(found.role)}).`,
                );
              }
            }}
            className="h-9 rounded-lg border border-slate-200 bg-slate-50 px-2.5 text-xs font-medium text-[#1C252C] focus:border-[#FBB03B] focus:outline-none dark:border-[#2F3D47] dark:bg-[#182026] dark:text-slate-100"
          >
            {STAFF_ACCOUNTS.map((acct) => (
              <option key={acct.id} value={acct.id}>
                {acct.name} ({formatRole(acct.role)})
              </option>
            ))}
          </select>
          <p className="text-[11px] text-slate-500 dark:text-slate-400">
            {currentUser.title}
          </p>
        </div>

        <button
          type="button"
          onClick={handleResetDemo}
          className="px-1 text-left text-xs font-medium text-slate-500 transition-colors hover:text-[#1C252C] dark:text-slate-400 dark:hover:text-white"
        >
          Reset demo data
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#F6F8FA] text-[#1C252C] dark:bg-[#182026] dark:text-[#EEF2F6]">
      {/* Desktop Sidebar */}
      <aside className="hidden w-60 shrink-0 border-r border-slate-200 dark:border-[#2F3D47] lg:block">
        <div className="sticky top-0 h-screen">{sidebarContent}</div>
      </aside>

      {/* Mobile Sidebar Drawer */}
      {mobileNavOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/50"
            onClick={() => setMobileNavOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 w-64 max-w-[82vw] border-r border-slate-200 shadow-2xl dark:border-[#2F3D47]">
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main Content Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Clean Minimal Top Header */}
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-slate-200 bg-white/95 px-5 backdrop-blur-xs dark:border-[#2F3D47] dark:bg-[#1E272E]/95 sm:px-8">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open sidebar navigation"
              className="flex h-9 w-9 items-center justify-center rounded-lg text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-[#27333D] lg:hidden"
            >
              <MenuIcon className="h-5 w-5" />
            </button>
            <div className="flex min-w-0 items-center gap-2 text-sm">
              <span className="hidden text-slate-400 dark:text-slate-500 sm:inline">
                School Ops
              </span>
              <span
                className="hidden text-slate-300 dark:text-slate-600 sm:inline"
                aria-hidden="true"
              >
                /
              </span>
              <h1 className="font-display truncate font-semibold text-[#1C252C] dark:text-white">
                {VIEW_LABELS[activeView]}
              </h1>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2.5">
            {activeView !== "assistant" && (
              <button
                type="button"
                onClick={() => setBotDrawerOpen((prev) => !prev)}
                className="inline-flex h-9 items-center gap-1.5 rounded-full border border-[#00AEFF]/40 bg-[#00AEFF]/10 px-3.5 text-xs font-medium text-[#0284C7] whitespace-nowrap shrink-0 transition-colors hover:bg-[#00AEFF]/20 dark:text-[#38BDF8]"
              >
                <BotIcon className="h-3.5 w-3.5" />
                <span>AI Bot</span>
              </button>
            )}

            <button
              type="button"
              onClick={toggleTheme}
              aria-label={isDark ? "Switch to light theme" : "Switch to dark theme"}
              className="flex h-9 w-9 items-center justify-center rounded-full border border-slate-200 text-slate-600 transition-colors hover:bg-slate-100 hover:text-[#1C252C] dark:border-[#2F3D47] dark:text-slate-300 dark:hover:bg-[#27333D] dark:hover:text-white"
            >
              {isDark ? <SunIcon className="h-4 w-4" /> : <MoonIcon className="h-4 w-4" />}
            </button>

            <button
              type="button"
              onClick={() => setActiveView("communications")}
              className="h-9 rounded-full bg-[#FBB03B] px-4 text-xs font-semibold text-[#182026] whitespace-nowrap shrink-0 transition-colors hover:bg-[#F59E0B] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FBB03B]"
            >
              New Draft
            </button>
          </div>
        </header>

        {/* Main Scroll Viewport */}
        <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-6 px-5 py-6 sm:px-8">
          {/* Action toast */}
          {toastMessage && (
            <div
              role="status"
              aria-live="polite"
              className="flex items-center justify-between gap-4 rounded-xl border border-[#00AEFF]/30 bg-[#00AEFF]/10 px-4 py-2.5 text-xs font-medium text-[#0369A1] dark:text-[#7DD3FC]"
            >
              <span>{toastMessage}</span>
              <button
                type="button"
                onClick={() => setToastMessage(null)}
                className="underline-offset-2 hover:underline"
              >
                Dismiss
              </button>
            </div>
          )}

          {/* Edu-School Inspired Compact Minimal Hero Banner (shown on Inbox overview) */}
          {activeView === "inbox" && (
            <section
              aria-label="Workspace welcome banner"
              className="relative overflow-hidden rounded-2xl border border-[#2F3D47] bg-[#1F2A32] px-6 py-7 text-white sm:px-8 sm:py-8"
            >
              {/* Subtle architectural facade lines + warm amber & sky-blue organic shapes */}
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -bottom-16 -left-16 h-48 w-48 rounded-full bg-[#FBB03B]/20 blur-2xl"
              />
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -right-12 -top-12 h-56 w-56 rounded-full bg-[#00AEFF]/20 blur-2xl"
              />

              <div className="relative flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between">
                <div className="flex max-w-xl flex-col gap-3">
                  <h2 className="font-display text-3xl leading-[1.15] tracking-tight text-balance sm:text-4xl">
                    <span className="font-bold text-white">Your School Deserves</span>{" "}
                    <span className="font-light text-slate-200">Calm Operations</span>
                  </h2>
                  <p className="text-sm leading-relaxed text-slate-300">
                    Detect attendance risks, resolve room clashes, rank substitute cover, and draft multilingual parent updates — every action reviewed by staff.
                  </p>
                  <div className="flex flex-wrap items-center gap-3 pt-1">
                    <button
                      type="button"
                      onClick={() => launchBotWithPrompt()}
                      className="inline-flex h-10 items-center gap-2 rounded-full bg-[#FBB03B] px-5 text-xs font-semibold text-[#182026] whitespace-nowrap shrink-0 transition-colors hover:bg-[#F59E0B]"
                    >
                      <BotIcon className="h-4 w-4" />
                      <span>Ask AI Bot</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => setActiveView("timetable")}
                      className="h-10 rounded-full border border-slate-500/60 px-5 text-xs font-medium text-slate-100 whitespace-nowrap shrink-0 transition-colors hover:border-slate-300 hover:bg-white/5"
                    >
                      View Timetable ({openScheduleIssues} issues)
                    </button>
                  </div>
                </div>

                {/* Sky-cyan AI Bot Quick-Ask callout echoing the reference image's blue motif */}
                <div className="flex flex-col gap-2.5 rounded-2xl border border-[#00AEFF]/30 bg-[#182229]/90 p-4 lg:w-80">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-display font-semibold text-[#38BDF8]">
                      AI Copilot Quick Ask
                    </span>
                    <span className="font-mono text-[11px] tabular-nums text-slate-400">
                      {pendingCount} pending
                    </span>
                  </div>
                  <p className="text-xs leading-relaxed text-slate-300">
                    Need a fast morning brief or cover recommendation before approving?
                  </p>
                  <button
                    type="button"
                    onClick={() =>
                      launchBotWithPrompt(
                        "Summarize today's urgent actions in priority order",
                      )
                    }
                    className="w-full rounded-xl bg-[#00AEFF] px-3.5 py-2 text-xs font-semibold text-[#0F172A] transition-colors hover:bg-[#38BDF8]"
                  >
                    Summarize today&apos;s priorities
                  </button>
                </div>
              </div>
            </section>
          )}

          {/* Clean Single-Row Operational Metrics Strip */}
          {activeView !== "assistant" && (
            <section
              aria-label="Daily metrics"
              className="grid grid-cols-2 divide-x divide-slate-200 rounded-2xl border border-slate-200 bg-white dark:divide-[#2F3D47] dark:border-[#2F3D47] dark:bg-[#202B33] lg:grid-cols-4"
            >
              <div className="px-5 py-4">
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Pending review
                </p>
                <p className="mt-1 font-display text-2xl font-bold tabular-nums text-[#B45309] dark:text-[#FBB03B]">
                  {pendingCount}
                </p>
              </div>

              <div className="px-5 py-4">
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Schedule issues
                </p>
                <p className="mt-1 font-display text-2xl font-bold tabular-nums text-[#0284C7] dark:text-[#38BDF8]">
                  {openScheduleIssues}
                </p>
              </div>

              <div className="border-t border-slate-200 px-5 py-4 dark:border-[#2F3D47] lg:border-t-0">
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Executed actions
                </p>
                <p className="mt-1 font-display text-2xl font-bold tabular-nums text-emerald-700 dark:text-emerald-400">
                  {executedCount}
                </p>
              </div>

              <div className="border-t border-slate-200 px-5 py-4 dark:border-[#2F3D47] lg:border-t-0">
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Audit log entries
                </p>
                <p className="mt-1 font-display text-2xl font-bold tabular-nums text-[#1C252C] dark:text-white">
                  {auditEvents.length}
                </p>
              </div>
            </section>
          )}

          {/* Active Workspace View */}
          {activeView === "inbox" && (
            <ApprovalInbox
              proposals={proposals}
              selectedId={selectedProposalId}
              onSelect={setSelectedProposalId}
              currentUser={currentUser}
              onApprove={handleApprove}
              onEdit={handleEdit}
              onReject={handleReject}
              onExecute={handleExecute}
              onOpenNewDraft={() => setActiveView("communications")}
            />
          )}

          {activeView === "assistant" && (
            <AiBotPanel
              proposals={proposals}
              timetable={timetable}
              currentUser={currentUser}
              messages={botMessages}
              onMessagesChange={setBotMessages}
              initialPrompt={queuedBotPrompt}
              onConsumeInitialPrompt={() => setQueuedBotPrompt(null)}
              variant="page"
            />
          )}

          {activeView === "digest" && (
            <DailyDigestView
              digest={digest}
              proposals={proposals}
              onOpenProposal={handleOpenProposal}
              onDismiss={handleDismissDigest}
              onSnooze={handleSnoozeDigest}
            />
          )}

          {activeView === "timetable" && (
            <TimetableClashView
              entries={timetable}
              onOpenProposal={handleOpenProposal}
            />
          )}

          {activeView === "communications" && (
            <ParentCommsView onSubmitDraft={handleSubmitParentDraft} />
          )}

          {activeView === "audit" && <AuditLogView events={auditEvents} />}
        </main>
      </div>

      {/* Slide-Over AI Bot Drawer (accessible from any screen) */}
      {botDrawerOpen && activeView !== "assistant" && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <div
            className="fixed inset-0 bg-black/45"
            onClick={() => setBotDrawerOpen(false)}
            aria-hidden="true"
          />
          <aside
            aria-label="AI Bot Drawer"
            className="relative z-10 h-full w-full max-w-md border-l border-slate-200 shadow-2xl dark:border-[#2F3D47]"
          >
            <AiBotPanel
              proposals={proposals}
              timetable={timetable}
              currentUser={currentUser}
              messages={botMessages}
              onMessagesChange={setBotMessages}
              initialPrompt={queuedBotPrompt}
              onConsumeInitialPrompt={() => setQueuedBotPrompt(null)}
              variant="drawer"
              onCloseDrawer={() => setBotDrawerOpen(false)}
            />
          </aside>
        </div>
      )}
    </div>
  );
}
