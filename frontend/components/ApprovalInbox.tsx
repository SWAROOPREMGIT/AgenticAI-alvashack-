"use client";

import { useMemo, useState } from "react";
import type {
  Proposal,
  ProposalPayload,
  ProposalType,
  StaffAccount,
} from "../lib/types";
import {
  canDecideProposal,
  formatLanguage,
  formatPriority,
  formatProposalType,
  formatRole,
  formatShortTime,
  formatStatus,
  priorityTextClass,
  statusTextClass,
} from "../lib/format";
import { LockIcon, SearchIcon } from "./Icons";

interface ApprovalInboxProps {
  proposals: Proposal[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  currentUser: StaffAccount;
  onApprove: (id: string, note: string) => void;
  onEdit: (id: string, updatedPayload: ProposalPayload, note: string) => void;
  onReject: (id: string, reason: string) => void;
  onExecute: (id: string) => void;
  onOpenNewDraft: () => void;
}

type StatusFilter = "pending" | "ready" | "completed" | "all";

export function ApprovalInbox({
  proposals,
  selectedId,
  onSelect,
  currentUser,
  onApprove,
  onEdit,
  onReject,
  onExecute,
  onOpenNewDraft,
}: ApprovalInboxProps) {
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [typeFilter, setTypeFilter] = useState<ProposalType | "all">("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [showRedacted, setShowRedacted] = useState(false);

  const [actionMode, setActionMode] = useState<"none" | "edit" | "reject">(
    "none",
  );
  const [decisionNote, setDecisionNote] = useState("");
  const [rejectReason, setRejectReason] = useState("");
  const [rejectError, setRejectError] = useState("");

  const [editCandidateRef, setEditCandidateRef] = useState("");
  const [editClashOption, setEditClashOption] = useState("");
  const [editMsgSubject, setEditMsgSubject] = useState("");
  const [editMsgBody, setEditMsgBody] = useState("");
  const [editStaffNote, setEditStaffNote] = useState("");

  const filtered = useMemo(() => {
    return proposals.filter((p) => {
      if (statusFilter === "pending" && p.status !== "pending") return false;
      if (
        statusFilter === "ready" &&
        p.status !== "approved" &&
        p.status !== "edited"
      ) {
        return false;
      }
      if (
        statusFilter === "completed" &&
        p.status !== "executed" &&
        p.status !== "rejected"
      ) {
        return false;
      }
      if (typeFilter !== "all" && p.type !== typeFilter) return false;
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        const hay = `${p.id} ${p.title} ${p.summary} ${p.explanation}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [proposals, statusFilter, typeFilter, searchQuery]);

  const activeProposal = useMemo(() => {
    const found = filtered.find((p) => p.id === selectedId);
    return found ?? filtered[0] ?? null;
  }, [filtered, selectedId]);

  const activePayload = activeProposal
    ? (activeProposal.edited_payload ?? activeProposal.original_payload)
    : null;

  const isAuthorized = activeProposal
    ? canDecideProposal(currentUser.role, activeProposal.assigned_role)
    : false;

  const pendingCount = proposals.filter((p) => p.status === "pending").length;
  const readyCount = proposals.filter(
    (p) => p.status === "approved" || p.status === "edited",
  ).length;

  function handleSelectProposal(id: string) {
    onSelect(id);
    setActionMode("none");
    setDecisionNote("");
    setRejectReason("");
    setRejectError("");
    setShowRedacted(false);
  }

  function startEditMode() {
    if (!activeProposal || !activePayload) return;
    setActionMode("edit");
    setRejectError("");
    if (activePayload.kind === "substitution") {
      setEditCandidateRef(activePayload.recommended_staff_ref ?? "");
      setEditStaffNote(activePayload.staff_note);
    } else if (activePayload.kind === "resource_clash") {
      setEditClashOption(activePayload.recommended_option);
      setEditStaffNote(activePayload.staff_note);
    } else if (activePayload.kind === "parent_message") {
      setEditMsgSubject(activePayload.subject);
      setEditMsgBody(activePayload.body);
    } else if (activePayload.kind === "attendance_warning") {
      setEditStaffNote(activePayload.staff_note);
    } else if (activePayload.kind === "parent_query_triage") {
      setEditMsgBody(activePayload.suggested_response_body ?? "");
    }
  }

  function submitEdit() {
    if (!activeProposal || !activePayload) return;
    let updated: ProposalPayload = activePayload;

    if (activePayload.kind === "substitution") {
      updated = {
        ...activePayload,
        recommended_staff_ref:
          editCandidateRef || activePayload.recommended_staff_ref,
        staff_note: editStaffNote.trim(),
      };
    } else if (activePayload.kind === "resource_clash") {
      updated = {
        ...activePayload,
        recommended_option: editClashOption || activePayload.recommended_option,
        staff_note: editStaffNote.trim(),
      };
    } else if (activePayload.kind === "parent_message") {
      if (
        activePayload.send_channel === "mock_sms" &&
        editMsgBody.trim().length > 320
      ) {
        return;
      }
      updated = {
        ...activePayload,
        subject: editMsgSubject.trim() || activePayload.subject,
        body: editMsgBody.trim() || activePayload.body,
      };
    } else if (activePayload.kind === "attendance_warning") {
      updated = {
        ...activePayload,
        staff_note: editStaffNote.trim(),
      };
    } else if (activePayload.kind === "parent_query_triage") {
      updated = {
        ...activePayload,
        suggested_response_body: editMsgBody.trim(),
      };
    }

    onEdit(activeProposal.id, updated, decisionNote.trim());
    setActionMode("none");
    setDecisionNote("");
  }

  function submitReject() {
    if (!activeProposal) return;
    if (rejectReason.trim().length < 6) {
      setRejectError(
        "Please provide a short reason (at least 6 characters) for the audit log.",
      );
      return;
    }
    onReject(activeProposal.id, rejectReason.trim());
    setActionMode("none");
    setRejectReason("");
    setRejectError("");
  }

  const smsLimitExceeded =
    actionMode === "edit" &&
    activePayload?.kind === "parent_message" &&
    activePayload.send_channel === "mock_sms" &&
    editMsgBody.trim().length > 320;

  return (
    <div className="flex flex-col gap-6">
      {/* Search and filter toolbar */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div
          role="tablist"
          aria-label="Proposal status filter"
          className="inline-flex w-fit items-center gap-1 rounded-lg border border-zinc-200 bg-white p-1 dark:border-zinc-800 dark:bg-[#202B33]"
        >
          {(
            [
              { key: "all", label: `All (${proposals.length})` },
              { key: "pending", label: `Pending (${pendingCount})` },
              { key: "ready", label: `Ready (${readyCount})` },
              { key: "completed", label: "Completed" },
            ] as const
          ).map((tab) => (
            <button
              key={tab.key}
              role="tab"
              aria-selected={statusFilter === tab.key}
              type="button"
              onClick={() => setStatusFilter(tab.key)}
              className={`rounded-md px-3 py-1.5 text-xs font-medium whitespace-nowrap shrink-0 transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600 ${
                statusFilter === tab.key
                  ? "bg-[#FBB03B] text-[#182026] font-semibold hover:bg-[#F59E0B]"
                  : "text-zinc-600 hover:text-zinc-950 dark:text-zinc-400 dark:hover:text-zinc-100"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <div className="relative">
            <SearchIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-400" />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search proposals, rooms, students..."
              aria-label="Search proposals"
              className="h-10 w-full rounded-lg border border-zinc-200 bg-white pl-9 pr-3 text-sm text-zinc-950 placeholder:text-zinc-400 focus:border-blue-600 focus:outline-none dark:border-zinc-800 dark:bg-[#202B33] dark:text-zinc-100 dark:placeholder:text-zinc-500 sm:w-64"
            />
          </div>

          <select
            aria-label="Filter by proposal type"
            value={typeFilter}
            onChange={(e) =>
              setTypeFilter(e.target.value as ProposalType | "all")
            }
            className="h-10 rounded-lg border border-zinc-200 bg-white px-3 text-sm text-zinc-800 focus:border-blue-600 focus:outline-none dark:border-zinc-800 dark:bg-[#202B33] dark:text-zinc-100"
          >
            <option value="all">All categories</option>
            <option value="resource_clash">Resource Clash</option>
            <option value="substitution">Substitution</option>
            <option value="attendance_warning">Attendance Warning</option>
            <option value="parent_message">Parent Message</option>
            <option value="parent_query_triage">Query Triage</option>
          </select>
        </div>
      </div>

      {/* Empty state */}
      {filtered.length === 0 ? (
        <div className="flex flex-col items-start gap-3 rounded-2xl border border-zinc-200 bg-white p-8 dark:border-zinc-800 dark:bg-[#202B33]">
          <h2 className="font-display text-xl font-semibold text-zinc-950 dark:text-zinc-50">
            No matching proposals
          </h2>
          <p className="max-w-md text-sm text-zinc-600 dark:text-zinc-400">
            Clear your search query or filter selection to inspect active operational items, or compose a new parent draft for review.
          </p>
          <div className="flex items-center gap-3 pt-1">
            <button
              type="button"
              onClick={() => {
                setStatusFilter("all");
                setTypeFilter("all");
                setSearchQuery("");
              }}
              className="rounded-lg border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-800 whitespace-nowrap shrink-0 transition-colors hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-200 dark:hover:bg-zinc-800"
            >
              Reset filters
            </button>
            <button
              type="button"
              onClick={onOpenNewDraft}
              className="rounded-full bg-[#FBB03B] px-5 py-2 text-sm font-semibold text-[#182026] whitespace-nowrap shrink-0 transition-colors hover:bg-[#F59E0B]"
            >
              Compose parent draft
            </button>
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-1 items-start gap-8 lg:grid-cols-12">
          {/* Left Queue Rail (4 columns) */}
          <div
            aria-label="Proposal queue"
            className="divide-y divide-zinc-200 overflow-hidden rounded-2xl border border-zinc-200 bg-white dark:divide-[#2F3D47] dark:border-[#2F3D47] dark:bg-[#202B33] lg:col-span-4"
          >
            {filtered.map((item) => {
              const selected = activeProposal?.id === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => handleSelectProposal(item.id)}
                  className={`flex w-full flex-col gap-1.5 px-5 py-4 text-left transition-colors focus-visible:outline-2 focus-visible:outline-inset focus-visible:outline-blue-600 ${
                    selected
                      ? "bg-[#00AEFF]/10 dark:bg-[#00AEFF]/12"
                      : "hover:bg-zinc-50 dark:hover:bg-zinc-800/40"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 text-xs text-zinc-500 dark:text-zinc-400">
                    <div className="flex items-center gap-1.5 truncate">
                      <span className={priorityTextClass(item.priority)}>
                        {formatPriority(item.priority)}
                      </span>
                      <span aria-hidden="true">·</span>
                      <span>{formatProposalType(item.type)}</span>
                    </div>
                    <span className="font-mono text-[11px] tabular-nums shrink-0">
                      {formatShortTime(item.created_at)}
                    </span>
                  </div>

                  <p
                    className={`text-sm font-semibold leading-snug ${
                      selected
                        ? "text-blue-950 dark:text-blue-100"
                        : "text-zinc-950 dark:text-zinc-100"
                    }`}
                  >
                    {item.title}
                  </p>

                  <div className="mt-1 flex items-center gap-2 text-xs text-zinc-500 dark:text-zinc-400">
                    <span className={`font-medium ${statusTextClass(item.status)}`}>
                      {formatStatus(item.status)}
                    </span>
                    <span aria-hidden="true">·</span>
                    <span>{formatRole(item.assigned_role)}</span>
                    <span aria-hidden="true">·</span>
                    <span className="font-mono tabular-nums">
                      {Math.round(item.confidence * 100)}%
                    </span>
                  </div>
                </button>
              );
            })}
          </div>

          {/* Right Dossier Inspector (8 columns) */}
          {activeProposal && activePayload && (
            <section
              aria-label="Proposal review dossier"
              className="flex flex-col divide-y divide-zinc-200 rounded-2xl border border-zinc-200 bg-white dark:divide-[#2F3D47] dark:border-[#2F3D47] dark:bg-[#202B33] lg:col-span-8"
            >
              {/* Dossier Header */}
              <div className="flex flex-col gap-3 p-6 sm:p-7">
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-zinc-500 dark:text-zinc-400">
                  <span className="font-mono tabular-nums text-zinc-700 dark:text-zinc-300">
                    {activeProposal.id}
                  </span>
                  <span aria-hidden="true">/</span>
                  <span>{formatProposalType(activeProposal.type)}</span>
                  <span aria-hidden="true">·</span>
                  <span className={priorityTextClass(activeProposal.priority)}>
                    {formatPriority(activeProposal.priority)} priority
                  </span>
                  <span aria-hidden="true">·</span>
                  <span className={`font-medium ${statusTextClass(activeProposal.status)}`}>
                    {formatStatus(activeProposal.status)}
                  </span>
                  {activeProposal.version > 1 && (
                    <>
                      <span aria-hidden="true">·</span>
                      <span className="font-mono tabular-nums">
                        Revision {activeProposal.version}
                      </span>
                    </>
                  )}
                </div>

                <h2 className="font-display text-2xl font-semibold leading-snug text-zinc-950 text-balance dark:text-zinc-50">
                  {activeProposal.title}
                </h2>

                <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-xs text-zinc-500 dark:text-zinc-400">
                  <span>
                    Owner:{" "}
                    <strong className="font-medium text-zinc-900 dark:text-zinc-200">
                      {formatRole(activeProposal.assigned_role)}
                    </strong>
                  </span>
                  <span>
                    Confidence:{" "}
                    <strong className="font-mono font-medium tabular-nums text-zinc-900 dark:text-zinc-200">
                      {Math.round(activeProposal.confidence * 100)}%
                    </strong>
                  </span>
                  <span>
                    Created:{" "}
                    <strong className="font-mono font-medium tabular-nums text-zinc-900 dark:text-zinc-200">
                      {formatShortTime(activeProposal.created_at)}
                    </strong>
                  </span>
                </div>
              </div>

              {/* Explanation & Structured Evidence */}
              <div className="flex flex-col gap-5 p-6 sm:p-7">
                <div className="flex flex-col gap-1.5">
                  <h3 className="text-xs font-semibold tracking-wide text-zinc-500 dark:text-zinc-400">
                    Why this was suggested
                  </h3>
                  <p className="text-sm leading-relaxed text-zinc-800 dark:text-zinc-200">
                    {activeProposal.explanation}
                  </p>
                </div>

                {activePayload.kind === "resource_clash" && (
                  <div className="flex flex-col gap-5">
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead>
                          <tr className="border-b border-zinc-200 text-zinc-500 dark:border-zinc-800 dark:text-zinc-400">
                            <th className="py-2.5 pr-4 font-medium">Slot</th>
                            <th className="py-2.5 pr-4 font-medium">Class</th>
                            <th className="py-2.5 pr-4 font-medium">Subject</th>
                            <th className="py-2.5 pr-4 font-medium">Teacher</th>
                            <th className="py-2.5 text-right font-medium">Window</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800/60">
                          {activePayload.overlaps.map((slot) => (
                            <tr key={slot.slot_ref}>
                              <td className="py-3 pr-4 font-mono tabular-nums text-zinc-500 dark:text-zinc-400">
                                {slot.slot_ref}
                              </td>
                              <td className="py-3 pr-4 font-medium text-zinc-950 dark:text-zinc-100">
                                {slot.class_label}
                              </td>
                              <td className="py-3 pr-4 text-zinc-700 dark:text-zinc-300">
                                {slot.subject}
                              </td>
                              <td className="py-3 pr-4 text-zinc-700 dark:text-zinc-300">
                                {slot.teacher_label}
                              </td>
                              <td className="py-3 text-right font-mono tabular-nums text-zinc-800 dark:text-zinc-200">
                                {slot.start}–{slot.end}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>

                    <div className="flex flex-col gap-2">
                      <p className="text-xs font-medium text-zinc-500 dark:text-zinc-400">
                        Resolution options · {activePayload.affected_students} students affected
                      </p>
                      <div className="divide-y divide-zinc-200 border-y border-zinc-200 dark:divide-zinc-800 dark:border-zinc-800">
                        {activePayload.resolution_options.map((opt) => {
                          const isSelected =
                            opt.code === activePayload.recommended_option;
                          return (
                            <div
                              key={opt.code}
                              className={`py-4 transition-colors ${
                                isSelected ? "bg-blue-50/40 px-3 dark:bg-blue-950/20" : "px-1"
                              }`}
                            >
                              <div className="flex items-center justify-between gap-2">
                                <span className="text-sm font-semibold text-zinc-950 dark:text-zinc-100">
                                  {opt.title}
                                </span>
                                {isSelected && (
                                  <span className="text-xs font-medium text-[#0284C7] dark:text-[#38BDF8]">
                                    Selected plan
                                  </span>
                                )}
                              </div>
                              <p className="mt-1 text-xs leading-relaxed text-zinc-600 dark:text-zinc-400">
                                {opt.description}
                              </p>
                              <p className="mt-1 text-xs text-zinc-500 dark:text-zinc-500">
                                Impact: {opt.impact}
                              </p>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  </div>
                )}

                {activePayload.kind === "substitution" && (
                  <div className="flex flex-col gap-4">
                    <div className="flex flex-wrap gap-x-6 gap-y-1 text-xs text-zinc-500 dark:text-zinc-400">
                      <span>
                        Slot:{" "}
                        <strong className="font-medium text-zinc-950 dark:text-zinc-100">
                          {activePayload.slot.class_label} · {activePayload.slot.subject}
                        </strong>
                      </span>
                      <span>
                        Time:{" "}
                        <strong className="font-mono tabular-nums font-medium text-zinc-950 dark:text-zinc-100">
                          Period {activePayload.slot.period} ({activePayload.slot.start}–{activePayload.slot.end})
                        </strong>
                      </span>
                      <span>
                        Absent:{" "}
                        <strong className="font-medium text-zinc-950 dark:text-zinc-100">
                          {activePayload.absent_staff_label}
                        </strong>
                      </span>
                    </div>

                    <div className="divide-y divide-zinc-200 border-y border-zinc-200 dark:divide-zinc-800 dark:border-zinc-800">
                      {activePayload.candidates.map((cand) => {
                        const chosen =
                          cand.staff_ref === activePayload.recommended_staff_ref;
                        return (
                          <div
                            key={cand.staff_ref}
                            className={`flex flex-col gap-2 py-3.5 sm:flex-row sm:items-center sm:justify-between ${
                              chosen ? "bg-blue-50/40 px-3 dark:bg-blue-950/20" : "px-1"
                            }`}
                          >
                            <div className="flex flex-col gap-0.5">
                              <div className="flex items-center gap-2 text-sm">
                                <span className="font-mono text-xs tabular-nums text-zinc-400">
                                  #{cand.rank}
                                </span>
                                <span className="font-semibold text-zinc-950 dark:text-zinc-100">
                                  {cand.staff_label}
                                </span>
                                {chosen && (
                                  <span className="text-xs font-medium text-[#0284C7] dark:text-[#38BDF8]">
                                    Selected
                                  </span>
                                )}
                              </div>
                              <p className="text-xs text-zinc-500 dark:text-zinc-400">
                                {cand.subjects.join(", ")} · Load{" "}
                                <span className="font-mono tabular-nums">
                                  {cand.projected_weekly_periods}/{cand.max_weekly_periods}
                                </span>{" "}
                                · Subject fit{" "}
                                <span className="font-mono tabular-nums">
                                  {Math.round(cand.components.subject_match * 100)}%
                                </span>
                              </p>
                            </div>

                            <div className="flex items-center gap-3 sm:w-44">
                              <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800">
                                <div
                                  className="h-full rounded-full bg-[#00AEFF]"
                                  style={{ width: `${cand.score}%` }}
                                />
                              </div>
                              <span className="w-12 text-right font-mono text-xs font-semibold tabular-nums text-zinc-950 dark:text-zinc-100">
                                {cand.score}/100
                              </span>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}

                {activePayload.kind === "attendance_warning" && (
                  <div className="flex flex-col gap-5">
                    <div className="grid grid-cols-2 gap-4 border-y border-zinc-200 py-4 dark:border-zinc-800 sm:grid-cols-4">
                      <div>
                        <p className="text-xs text-zinc-500 dark:text-zinc-400">
                          Absence rate
                        </p>
                        <p className="mt-1 font-mono text-xl font-semibold tabular-nums text-rose-700 dark:text-rose-400">
                          {(activePayload.metrics.absence_rate * 100).toFixed(1)}%
                        </p>
                      </div>
                      <div>
                        <p className="text-xs text-zinc-500 dark:text-zinc-400">
                          Absent / window
                        </p>
                        <p className="mt-1 font-mono text-xl font-semibold tabular-nums text-zinc-950 dark:text-zinc-100">
                          {activePayload.metrics.absent_days}/{activePayload.metrics.scheduled_days}d
                        </p>
                      </div>
                      <div>
                        <p className="text-xs text-zinc-500 dark:text-zinc-400">
                          Consecutive
                        </p>
                        <p className="mt-1 font-mono text-xl font-semibold tabular-nums text-zinc-950 dark:text-zinc-100">
                          {activePayload.metrics.current_consecutive} days
                        </p>
                      </div>
                      <div>
                        <p className="text-xs text-zinc-500 dark:text-zinc-400">
                          Risk score
                        </p>
                        <div className="mt-1.5 flex items-center gap-2">
                          <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800">
                            <div
                              className="h-full rounded-full bg-rose-600 dark:bg-rose-500"
                              style={{ width: `${activePayload.risk.score}%` }}
                            />
                          </div>
                          <span className="font-mono text-sm font-semibold tabular-nums text-zinc-950 dark:text-zinc-100">
                            {activePayload.risk.score}
                          </span>
                        </div>
                      </div>
                    </div>

                    <div className="flex flex-col gap-2">
                      <p className="text-xs font-medium text-zinc-500 dark:text-zinc-400">
                        Proposed follow-up actions
                      </p>
                      <ul className="divide-y divide-zinc-200 border-y border-zinc-200 dark:divide-zinc-800 dark:border-zinc-800">
                        {activePayload.suggested_interventions.map((inv) => (
                          <li key={inv.code} className="py-3.5 text-sm">
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-semibold text-zinc-950 dark:text-zinc-100">
                                {inv.title}
                              </span>
                              <span className="font-mono text-xs tabular-nums text-zinc-500 dark:text-zinc-400">
                                Due in {inv.due_in_school_days} school day
                              </span>
                            </div>
                            <p className="mt-1 text-xs leading-relaxed text-zinc-600 dark:text-zinc-400">
                              {inv.rationale}
                            </p>
                          </li>
                        ))}
                      </ul>
                    </div>
                  </div>
                )}

                {activePayload.kind === "parent_message" && (
                  <div className="flex flex-col gap-3 rounded-xl border border-zinc-200 bg-zinc-50 p-5 dark:border-zinc-800 dark:bg-[#182026]">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-zinc-500 dark:text-zinc-400">
                      <span>
                        To:{" "}
                        <strong className="font-medium text-zinc-900 dark:text-zinc-200">
                          {activePayload.guardian_label}
                        </strong>{" "}
                        ({activePayload.student_label})
                      </span>
                      <span>
                        {formatLanguage(activePayload.language)} ·{" "}
                        {activePayload.translation_status.replace("_", " ")} ·{" "}
                        <span className="font-mono tabular-nums">
                          {activePayload.body.length} chars
                        </span>
                      </span>
                    </div>
                    <p className="text-sm font-semibold text-zinc-950 dark:text-zinc-100">
                      {activePayload.subject}
                    </p>
                    <p className="whitespace-pre-wrap text-sm leading-relaxed text-zinc-700 dark:text-zinc-300">
                      {activePayload.body}
                    </p>
                    {activePayload.translation_status === "draft" && (
                      <p className="text-xs font-medium text-amber-700 dark:text-amber-400">
                        Translation status is draft — native verification is recommended before sending.
                      </p>
                    )}
                  </div>
                )}

                {activePayload.kind === "parent_query_triage" && (
                  <div className="flex flex-col gap-3.5">
                    <div className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-zinc-500 dark:text-zinc-400">
                      <span>
                        Category:{" "}
                        <strong className="font-medium text-zinc-950 dark:text-zinc-100">
                          {activePayload.category}
                        </strong>
                      </span>
                      <span>
                        Priority:{" "}
                        <strong className="font-mono font-medium text-zinc-950 dark:text-zinc-100">
                          {activePayload.priority_code}
                        </strong>
                      </span>
                      <span>
                        Language:{" "}
                        <strong className="font-medium text-zinc-950 dark:text-zinc-100">
                          {formatLanguage(activePayload.language)}
                        </strong>
                      </span>
                      <span>
                        SLA Due:{" "}
                        <strong className="font-mono tabular-nums font-medium text-zinc-950 dark:text-zinc-100">
                          {formatShortTime(activePayload.sla_due_at)}
                        </strong>
                      </span>
                    </div>

                    <div className="rounded-xl border border-zinc-200 bg-zinc-50 p-4 text-sm dark:border-zinc-800 dark:bg-[#182026]">
                      <p className="text-xs font-medium text-zinc-500 dark:text-zinc-400">
                        Redacted parent inquiry ({activePayload.channel})
                      </p>
                      <p className="mt-1.5 text-zinc-800 dark:text-zinc-200">
                        {activePayload.redacted_excerpt}
                      </p>
                    </div>

                    {activePayload.suggested_response_body && (
                      <div className="rounded-xl border border-zinc-200 p-4 text-sm dark:border-zinc-800">
                        <p className="text-xs font-medium text-zinc-500 dark:text-zinc-400">
                          Drafted reply for approval
                        </p>
                        <p className="mt-1.5 leading-relaxed text-zinc-800 dark:text-zinc-200">
                          {activePayload.suggested_response_body}
                        </p>
                      </div>
                    )}
                  </div>
                )}

                {"staff_note" in activePayload && activePayload.staff_note && (
                  <p className="text-xs text-zinc-500 dark:text-zinc-400">
                    Staff note:{" "}
                    <span className="font-medium text-zinc-900 dark:text-zinc-200">
                      {activePayload.staff_note}
                    </span>
                  </p>
                )}
              </div>

              {/* PII Redaction Inspection Strip */}
              <div className="flex flex-col gap-2.5 px-6 py-4 sm:px-7">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="flex items-center gap-2 text-zinc-600 dark:text-zinc-400">
                    <LockIcon className="h-3.5 w-3.5 text-[#0284C7] dark:text-[#38BDF8]" />
                    <span>
                      PII redacted before drafting ({activeProposal.redaction.categories.join(", ")})
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => setShowRedacted((prev) => !prev)}
                    className="font-medium text-blue-600 underline-offset-4 hover:underline dark:text-blue-400"
                  >
                    {showRedacted ? "Hide redacted prompt" : "Inspect redacted context"}
                  </button>
                </div>

                {showRedacted && (
                  <pre className="overflow-x-auto rounded-xl border border-zinc-200 bg-zinc-50 p-3.5 font-mono text-xs leading-relaxed text-zinc-700 dark:border-zinc-800 dark:bg-[#182026] dark:text-zinc-300">
                    {activeProposal.redaction.redacted_preview}
                  </pre>
                )}
              </div>

              {/* Execution / Rejection Outcome */}
              {activeProposal.execution && (
                <div className="flex flex-col gap-1 px-6 py-4 text-xs text-zinc-500 dark:text-zinc-400 sm:px-7">
                  <p className="font-semibold text-emerald-700 dark:text-emerald-400">
                    Executed via {activeProposal.execution.channel}
                  </p>
                  <p className="text-zinc-800 dark:text-zinc-200">
                    {activeProposal.execution.outcome}
                  </p>
                  <p className="font-mono tabular-nums">
                    Artifact {activeProposal.execution.artifact_id} ·{" "}
                    {activeProposal.execution.executed_by} ·{" "}
                    {formatShortTime(activeProposal.execution.executed_at)}
                  </p>
                </div>
              )}

              {activeProposal.status === "rejected" &&
                activeProposal.decision_note && (
                  <div className="flex flex-col gap-1 px-6 py-4 text-xs sm:px-7">
                    <p className="font-semibold text-rose-700 dark:text-rose-400">
                      Rejected by {activeProposal.decided_by}
                    </p>
                    <p className="text-zinc-700 dark:text-zinc-300">
                      Reason: {activeProposal.decision_note}
                    </p>
                  </div>
                )}

              {/* Human Decision Bar */}
              <div className="flex flex-col gap-4 p-6 sm:p-7">
                {!isAuthorized &&
                (activeProposal.status === "pending" ||
                  activeProposal.status === "approved" ||
                  activeProposal.status === "edited") ? (
                  <p className="text-xs leading-relaxed text-zinc-600 dark:text-zinc-400">
                    Role restriction: signed in as{" "}
                    <strong className="font-medium text-zinc-950 dark:text-zinc-100">
                      {formatRole(currentUser.role)}
                    </strong>
                    . Switch to{" "}
                    <strong className="font-medium text-zinc-950 dark:text-zinc-100">
                      {formatRole(activeProposal.assigned_role)}
                    </strong>{" "}
                    or{" "}
                    <strong className="font-medium text-zinc-950 dark:text-zinc-100">
                      Admin
                    </strong>{" "}
                    in the sidebar role selector to decide this item.
                  </p>
                ) : activeProposal.status === "pending" ? (
                  <>
                    {actionMode === "none" && (
                      <div className="flex flex-col gap-3">
                        <input
                          type="text"
                          value={decisionNote}
                          onChange={(e) => setDecisionNote(e.target.value)}
                          placeholder="Optional decision note for the audit log..."
                          aria-label="Optional decision note"
                          className="h-10 w-full rounded-lg border border-zinc-200 bg-zinc-50 px-3 text-sm text-zinc-950 placeholder:text-zinc-400 focus:border-[#00AEFF] focus:bg-white focus:outline-none dark:border-[#2F3D47] dark:bg-[#182026] dark:text-zinc-100 dark:focus:bg-[#182026]"
                        />
                        <div className="flex flex-wrap items-center gap-2.5">
                          <button
                            type="button"
                            onClick={() => {
                              onApprove(activeProposal.id, decisionNote.trim());
                              setDecisionNote("");
                            }}
                            className="rounded-full bg-[#FBB03B] px-5 py-2 text-sm font-semibold text-[#182026] whitespace-nowrap shrink-0 transition-colors hover:bg-[#F59E0B] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#FBB03B]"
                          >
                            Approve proposal
                          </button>
                          <button
                            type="button"
                            onClick={startEditMode}
                            className="rounded-lg border border-zinc-300 bg-white px-4 py-2 text-sm font-medium text-zinc-800 whitespace-nowrap shrink-0 transition-colors hover:bg-zinc-100 dark:border-zinc-700 dark:bg-transparent dark:text-zinc-200 dark:hover:bg-zinc-800"
                          >
                            Edit before approval
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setActionMode("reject");
                              setRejectError("");
                            }}
                            className="rounded-lg border border-rose-200 bg-white px-4 py-2 text-sm font-medium text-rose-700 whitespace-nowrap shrink-0 transition-colors hover:bg-rose-50 dark:border-rose-500/30 dark:bg-transparent dark:text-rose-400 dark:hover:bg-rose-950/40"
                          >
                            Reject
                          </button>
                        </div>
                      </div>
                    )}

                    {actionMode === "edit" && (
                      <div className="flex flex-col gap-3">
                        <p className="text-xs font-semibold text-zinc-950 dark:text-zinc-100">
                          Edit proposal payload (original snapshot stays preserved in audit log)
                        </p>

                        {activePayload.kind === "substitution" && (
                          <div className="flex flex-col gap-2">
                            <label className="text-xs text-zinc-600 dark:text-zinc-400">
                              Select cover teacher
                            </label>
                            <select
                              value={editCandidateRef}
                              onChange={(e) => setEditCandidateRef(e.target.value)}
                              className="h-10 rounded-lg border border-zinc-200 bg-zinc-50 px-3 text-sm text-zinc-950 dark:border-zinc-700 dark:bg-[#182026] dark:text-zinc-100"
                            >
                              {activePayload.candidates.map((c) => (
                                <option key={c.staff_ref} value={c.staff_ref}>
                                  #{c.rank} {c.staff_label} — Score {c.score}/100 ({c.projected_weekly_periods}/{c.max_weekly_periods} load)
                                </option>
                              ))}
                            </select>
                            <input
                              type="text"
                              value={editStaffNote}
                              onChange={(e) => setEditStaffNote(e.target.value)}
                              placeholder="Handover note for covering teacher..."
                              className="h-10 rounded-lg border border-zinc-200 bg-zinc-50 px-3 text-sm text-zinc-950 dark:border-zinc-700 dark:bg-[#182026] dark:text-zinc-100"
                            />
                          </div>
                        )}

                        {activePayload.kind === "resource_clash" && (
                          <div className="flex flex-col gap-2">
                            <label className="text-xs text-zinc-600 dark:text-zinc-400">
                              Choose resolution plan
                            </label>
                            <select
                              value={editClashOption}
                              onChange={(e) => setEditClashOption(e.target.value)}
                              className="h-10 rounded-lg border border-zinc-200 bg-zinc-50 px-3 text-sm text-zinc-950 dark:border-zinc-700 dark:bg-[#182026] dark:text-zinc-100"
                            >
                              {activePayload.resolution_options.map((o) => (
                                <option key={o.code} value={o.code}>
                                  {o.title}
                                </option>
                              ))}
                            </select>
                            <input
                              type="text"
                              value={editStaffNote}
                              onChange={(e) => setEditStaffNote(e.target.value)}
                              placeholder="Coordinator instructions..."
                              className="h-10 rounded-lg border border-zinc-200 bg-zinc-50 px-3 text-sm text-zinc-950 dark:border-zinc-700 dark:bg-[#182026] dark:text-zinc-100"
                            />
                          </div>
                        )}

                        {activePayload.kind === "parent_message" && (
                          <div className="flex flex-col gap-2">
                            <input
                              type="text"
                              value={editMsgSubject}
                              onChange={(e) => setEditMsgSubject(e.target.value)}
                              aria-label="Message subject"
                              className="h-10 rounded-lg border border-zinc-200 bg-zinc-50 px-3 text-sm text-zinc-950 dark:border-zinc-700 dark:bg-[#182026] dark:text-zinc-100"
                            />
                            <textarea
                              rows={4}
                              value={editMsgBody}
                              onChange={(e) => setEditMsgBody(e.target.value)}
                              aria-label="Message body"
                              className="rounded-lg border border-zinc-200 bg-zinc-50 p-3 text-sm text-zinc-950 dark:border-zinc-700 dark:bg-[#182026] dark:text-zinc-100"
                            />
                            <div className="flex items-center justify-between text-xs">
                              <span
                                className={
                                  smsLimitExceeded
                                    ? "font-medium text-rose-700 dark:text-rose-400"
                                    : "text-zinc-500 dark:text-zinc-400"
                                }
                              >
                                {smsLimitExceeded
                                  ? "SMS drafts cannot exceed 320 characters."
                                  : "Verified against SMS length guidelines."}
                              </span>
                              <span className="font-mono tabular-nums text-zinc-500 dark:text-zinc-400">
                                {editMsgBody.trim().length}/320
                              </span>
                            </div>
                          </div>
                        )}

                        {activePayload.kind === "attendance_warning" && (
                          <textarea
                            rows={3}
                            value={editStaffNote}
                            onChange={(e) => setEditStaffNote(e.target.value)}
                            placeholder="Add counselor context or adjust intervention timing..."
                            className="rounded-lg border border-zinc-200 bg-zinc-50 p-3 text-sm text-zinc-950 dark:border-zinc-700 dark:bg-[#182026] dark:text-zinc-100"
                          />
                        )}

                        {activePayload.kind === "parent_query_triage" && (
                          <textarea
                            rows={3}
                            value={editMsgBody}
                            onChange={(e) => setEditMsgBody(e.target.value)}
                            placeholder="Edit drafted parent reply..."
                            className="rounded-lg border border-zinc-200 bg-zinc-50 p-3 text-sm text-zinc-950 dark:border-zinc-700 dark:bg-[#182026] dark:text-zinc-100"
                          />
                        )}

                        <div className="flex items-center gap-2.5">
                          <button
                            type="button"
                            disabled={smsLimitExceeded}
                            onClick={submitEdit}
                            className="rounded-full bg-[#FBB03B] px-5 py-2 text-sm font-semibold text-[#182026] whitespace-nowrap shrink-0 transition-colors hover:bg-[#F59E0B] disabled:cursor-not-allowed disabled:opacity-50"
                          >
                            Save edited proposal
                          </button>
                          <button
                            type="button"
                            onClick={() => setActionMode("none")}
                            className="rounded-lg border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-700 whitespace-nowrap shrink-0 hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-300 dark:hover:bg-zinc-800"
                          >
                            Cancel
                          </button>
                        </div>
                      </div>
                    )}

                    {actionMode === "reject" && (
                      <div className="flex flex-col gap-3">
                        <label
                          htmlFor="reject-reason-input"
                          className="text-xs font-semibold text-zinc-950 dark:text-zinc-100"
                        >
                          Rejection reason (required for audit log)
                        </label>
                        <textarea
                          id="reject-reason-input"
                          rows={2}
                          value={rejectReason}
                          onChange={(e) => {
                            setRejectReason(e.target.value);
                            if (rejectError) setRejectError("");
                          }}
                          placeholder="Explain why this suggestion is being declined..."
                          className="rounded-lg border border-zinc-200 bg-zinc-50 p-3 text-sm text-zinc-950 dark:border-zinc-700 dark:bg-[#182026] dark:text-zinc-100"
                        />
                        {rejectError && (
                          <p className="text-xs font-medium text-rose-700 dark:text-rose-400">
                            {rejectError}
                          </p>
                        )}
                        <div className="flex items-center gap-2.5">
                          <button
                            type="button"
                            onClick={submitReject}
                            className="rounded-lg bg-rose-600 px-4 py-2 text-sm font-medium text-white whitespace-nowrap shrink-0 transition-colors hover:bg-rose-700"
                          >
                            Confirm rejection
                          </button>
                          <button
                            type="button"
                            onClick={() => setActionMode("none")}
                            className="rounded-lg border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-700 whitespace-nowrap shrink-0 hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-300 dark:hover:bg-zinc-800"
                          >
                            Cancel
                          </button>
                        </div>
                      </div>
                    )}
                  </>
                ) : activeProposal.status === "approved" ||
                  activeProposal.status === "edited" ? (
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <p className="text-xs text-zinc-600 dark:text-zinc-400">
                      Human decision recorded by{" "}
                      <strong className="font-medium text-zinc-950 dark:text-zinc-100">
                        {activeProposal.decided_by}
                      </strong>
                      . Ready to apply via mock channel.
                    </p>
                    <button
                      type="button"
                      onClick={() => onExecute(activeProposal.id)}
                      className="rounded-full bg-[#FBB03B] px-5 py-2 text-sm font-semibold text-[#182026] whitespace-nowrap shrink-0 transition-colors hover:bg-[#F59E0B]"
                    >
                      Execute via mock channel
                    </button>
                  </div>
                ) : (
                  <p className="text-xs text-zinc-500 dark:text-zinc-400">
                    This proposal has reached a terminal state and is locked in the audit log.
                  </p>
                )}
              </div>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
