"use client";

import { useState } from "react";
import type { DigestEntry, Proposal } from "../lib/types";
import {
  formatProposalType,
  formatShortTime,
  formatStatus,
  statusTextClass,
} from "../lib/format";
import { ArrowRightIcon } from "./Icons";

interface DailyDigestViewProps {
  digest: DigestEntry[];
  proposals: Proposal[];
  onOpenProposal: (proposalId: string) => void;
  onDismiss: (digestId: string, reason: string) => void;
  onSnooze: (digestId: string) => void;
}

export function DailyDigestView({
  digest,
  proposals,
  onOpenProposal,
  onDismiss,
  onSnooze,
}: DailyDigestViewProps) {
  const [scope, setScope] = useState<"today" | "preview">("today");
  const [dismissingId, setDismissingId] = useState<string | null>(null);
  const [dismissReason, setDismissReason] = useState("");
  const [dismissError, setDismissError] = useState("");

  const proposalMap = new Map(proposals.map((p) => [p.id, p]));

  const visibleItems = digest.filter(
    (entry) => entry.scope === scope && entry.status !== "dismissed",
  );

  const todayActiveCount = digest.filter(
    (d) => d.scope === "today" && d.status === "active",
  ).length;
  const previewActiveCount = digest.filter(
    (d) => d.scope === "preview" && d.status === "active",
  ).length;

  function confirmDismiss(digestId: string) {
    if (dismissReason.trim().length < 5) {
      setDismissError(
        "Add a brief dismissal reason (at least 5 characters) for the audit trail.",
      );
      return;
    }
    onDismiss(digestId, dismissReason.trim());
    setDismissingId(null);
    setDismissReason("");
    setDismissError("");
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="font-display text-2xl font-semibold text-zinc-950 dark:text-zinc-50">
            Ranked Operational Digest
          </h2>
          <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
            Deterministic daily priority queue computed from urgency, student impact, and deadline proximity.
          </p>
        </div>

        <div
          role="tablist"
          aria-label="Digest timeframe"
          className="inline-flex w-fit items-center gap-1 rounded-lg border border-zinc-200 bg-white p-1 dark:border-zinc-800 dark:bg-[#202B33]"
        >
          <button
            role="tab"
            type="button"
            aria-selected={scope === "today"}
            onClick={() => setScope("today")}
            className={`rounded-md px-3 py-1.5 text-xs font-medium whitespace-nowrap shrink-0 transition-colors ${
              scope === "today"
                ? "bg-[#FBB03B] text-[#182026] font-semibold"
                : "text-zinc-600 hover:text-zinc-950 dark:text-zinc-400 dark:hover:text-zinc-100"
            }`}
          >
            Today ({todayActiveCount})
          </button>
          <button
            role="tab"
            type="button"
            aria-selected={scope === "preview"}
            onClick={() => setScope("preview")}
            className={`rounded-md px-3 py-1.5 text-xs font-medium whitespace-nowrap shrink-0 transition-colors ${
              scope === "preview"
                ? "bg-[#FBB03B] text-[#182026] font-semibold"
                : "text-zinc-600 hover:text-zinc-950 dark:text-zinc-400 dark:hover:text-zinc-100"
            }`}
          >
            Next School Day ({previewActiveCount})
          </button>
        </div>
      </div>

      {visibleItems.length === 0 ? (
        <div className="rounded-2xl border border-zinc-200 bg-white p-8 dark:border-zinc-800 dark:bg-[#202B33]">
          <h3 className="font-display text-lg font-semibold text-zinc-950 dark:text-zinc-100">
            All digest items cleared for this window
          </h3>
          <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
            No active items remain in {scope === "today" ? "Today's queue" : "Next School Day preview"}. Dismissals are recorded in the Audit Log.
          </p>
        </div>
      ) : (
        <div className="divide-y divide-zinc-200 overflow-hidden rounded-2xl border border-zinc-200 bg-white dark:divide-[#2F3D47] dark:border-[#2F3D47] dark:bg-[#202B33]">
          {visibleItems.map((entry) => {
            const linked = proposalMap.get(entry.linked_id);
            const isDecided =
              linked?.status === "executed" || linked?.status === "rejected";
            const isDismissing = dismissingId === entry.id;

            return (
              <article
                key={entry.id}
                className="flex flex-col gap-4 p-6 transition-colors hover:bg-zinc-50/70 dark:hover:bg-zinc-800/30 sm:p-7"
              >
                <div className="flex flex-col gap-5 lg:flex-row lg:items-start lg:justify-between">
                  <div className="flex items-start gap-5">
                    <span className="font-display text-3xl font-semibold tabular-nums text-zinc-300 dark:text-zinc-700">
                      0{entry.rank}
                    </span>

                    <div className="flex flex-col gap-2">
                      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-zinc-500 dark:text-zinc-400">
                        <span>{formatProposalType(entry.linked_type)}</span>
                        <span aria-hidden="true">·</span>
                        <span className="font-mono tabular-nums text-zinc-800 dark:text-zinc-200">
                          Priority score {entry.score}/100
                        </span>
                        <span aria-hidden="true">·</span>
                        <span className="font-mono tabular-nums">
                          Due {formatShortTime(entry.due_at)}
                        </span>
                        {linked && (
                          <>
                            <span aria-hidden="true">·</span>
                            <span className={`font-medium ${statusTextClass(linked.status)}`}>
                              {formatStatus(linked.status)}
                            </span>
                          </>
                        )}
                        {entry.status === "snoozed" && (
                          <>
                            <span aria-hidden="true">·</span>
                            <span className="font-medium text-amber-700 dark:text-amber-400">
                              Snoozed 2h
                            </span>
                          </>
                        )}
                      </div>

                      <h3 className="font-display text-lg font-semibold text-zinc-950 dark:text-zinc-50">
                        {linked ? linked.title : entry.linked_id}
                      </h3>

                      <ul className="space-y-1 text-sm text-zinc-600 dark:text-zinc-300">
                        {entry.reasons.map((reason) => (
                          <li key={reason} className="leading-relaxed">
                            — {reason}
                          </li>
                        ))}
                      </ul>

                      <div className="mt-2 grid max-w-md grid-cols-3 gap-4 pt-1">
                        {(
                          [
                            ["Urgency", entry.components.urgency],
                            ["Impact", entry.components.impact],
                            ["Deadline", entry.components.time_sensitivity],
                          ] as const
                        ).map(([label, val]) => (
                          <div key={label} className="flex flex-col gap-1">
                            <div className="flex items-center justify-between text-[11px] text-zinc-500 dark:text-zinc-400">
                              <span>{label}</span>
                              <span className="font-mono tabular-nums">
                                {Math.round(val * 100)}%
                              </span>
                            </div>
                            <div className="h-1 overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800">
                              <div
                                className="h-full rounded-full bg-[#00AEFF]"
                                style={{ width: `${Math.round(val * 100)}%` }}
                              />
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>

                  <div className="flex shrink-0 flex-wrap items-center gap-2 lg:pl-4">
                    <button
                      type="button"
                      onClick={() => onOpenProposal(entry.linked_id)}
                      className="inline-flex items-center gap-1.5 rounded-full bg-[#FBB03B] px-4 py-2 text-xs font-semibold text-[#182026] whitespace-nowrap shrink-0 transition-colors hover:bg-[#F59E0B]"
                    >
                      <span>{isDecided ? "View record" : "Open proposal"}</span>
                      <ArrowRightIcon className="h-3.5 w-3.5" />
                    </button>
                    {entry.status !== "snoozed" && !isDecided && (
                      <button
                        type="button"
                        onClick={() => onSnooze(entry.id)}
                        className="rounded-lg border border-zinc-300 px-3 py-2 text-xs font-medium text-zinc-700 whitespace-nowrap shrink-0 transition-colors hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-300 dark:hover:bg-zinc-800"
                      >
                        Snooze 2h
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => {
                        setDismissingId(isDismissing ? null : entry.id);
                        setDismissReason("");
                        setDismissError("");
                      }}
                      className="rounded-lg border border-zinc-200 px-3 py-2 text-xs font-medium text-zinc-500 whitespace-nowrap shrink-0 transition-colors hover:bg-zinc-100 hover:text-zinc-900 dark:border-zinc-800 dark:text-zinc-400 dark:hover:bg-zinc-800 dark:hover:text-zinc-100"
                    >
                      Dismiss
                    </button>
                  </div>
                </div>

                {isDismissing && (
                  <div className="flex flex-col gap-2.5 border-t border-zinc-200 pt-4 dark:border-zinc-800">
                    <label
                      htmlFor={`dismiss-${entry.id}`}
                      className="text-xs font-medium text-zinc-800 dark:text-zinc-200"
                    >
                      Dismissal reason (written to append-only audit log)
                    </label>
                    <div className="flex flex-col gap-2 sm:flex-row">
                      <input
                        id={`dismiss-${entry.id}`}
                        type="text"
                        value={dismissReason}
                        onChange={(e) => {
                          setDismissReason(e.target.value);
                          if (dismissError) setDismissError("");
                        }}
                        placeholder="e.g., Resolved offline with department head"
                        className="h-9 flex-1 rounded-lg border border-zinc-200 bg-zinc-50 px-3 text-sm text-zinc-950 dark:border-zinc-700 dark:bg-[#182026] dark:text-zinc-100"
                      />
                      <button
                        type="button"
                        onClick={() => confirmDismiss(entry.id)}
                        className="rounded-lg bg-zinc-950 px-4 py-2 text-xs font-medium text-white whitespace-nowrap shrink-0 hover:bg-zinc-800 dark:bg-zinc-100 dark:text-zinc-950 dark:hover:bg-white"
                      >
                        Confirm dismissal
                      </button>
                    </div>
                    {dismissError && (
                      <p className="text-xs font-medium text-rose-700 dark:text-rose-400">
                        {dismissError}
                      </p>
                    )}
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
