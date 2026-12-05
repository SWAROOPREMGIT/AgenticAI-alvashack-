"use client";

import { useMemo, useState } from "react";
import type { AuditEvent } from "../lib/types";
import { formatFullTimestamp, formatRole } from "../lib/format";
import { DownloadIcon, SearchIcon } from "./Icons";

interface AuditLogViewProps {
  events: AuditEvent[];
}

function formatActionLabel(action: AuditEvent["action"]): string {
  switch (action) {
    case "proposal_created":
      return "Proposal created";
    case "proposal_approved":
      return "Approved";
    case "proposal_edited":
      return "Edited";
    case "proposal_rejected":
      return "Rejected";
    case "proposal_executed":
      return "Executed (mock)";
    case "digest_dismissed":
      return "Digest dismissed";
    case "digest_snoozed":
      return "Digest snoozed";
    case "draft_submitted":
      return "Draft submitted";
  }
}

function actionColorClass(action: AuditEvent["action"]): string {
  switch (action) {
    case "proposal_approved":
    case "proposal_executed":
      return "text-emerald-700 dark:text-emerald-400";
    case "proposal_edited":
    case "draft_submitted":
      return "text-[#0284C7] dark:text-[#38BDF8]";
    case "proposal_rejected":
    case "digest_dismissed":
      return "text-rose-700 dark:text-rose-400";
    default:
      return "text-zinc-700 dark:text-zinc-300";
  }
}

export function AuditLogView({ events }: AuditLogViewProps) {
  const [search, setSearch] = useState("");
  const [actionFilter, setActionFilter] = useState<string>("all");
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const filtered = useMemo(() => {
    return events.filter((ev) => {
      if (actionFilter !== "all" && ev.action !== actionFilter) return false;
      if (search.trim()) {
        const q = search.toLowerCase();
        const hay = `${ev.id} ${ev.entity_id} ${ev.actor_name} ${ev.summary}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [events, search, actionFilter]);

  function exportCsv() {
    const header = [
      "id",
      "timestamp",
      "actor_name",
      "actor_role",
      "action",
      "entity_id",
      "summary",
    ];
    const rows = filtered.map((e) => [
      e.id,
      e.timestamp,
      e.actor_name,
      e.actor_role,
      e.action,
      e.entity_id,
      `"${e.summary.replaceAll('"', '""')}"`,
    ]);
    const csv = [header.join(","), ...rows.map((r) => r.join(","))].join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "school-ops-audit-log.csv";
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <h2 className="font-display text-2xl font-semibold text-zinc-950 dark:text-zinc-50">
            Append-Only Audit Trail
          </h2>
          <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
            Immutable governance ledger of every suggestion, human edit, approval, rejection, and mock send ({events.length} entries).
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <SearchIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-400" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter actor, ID, or summary..."
              aria-label="Search audit events"
              className="h-10 w-56 rounded-lg border border-zinc-200 bg-white pl-9 pr-3 text-sm text-zinc-950 placeholder:text-zinc-400 focus:border-blue-600 focus:outline-none dark:border-zinc-800 dark:bg-[#202B33] dark:text-zinc-100"
            />
          </div>

          <select
            aria-label="Filter by audit action"
            value={actionFilter}
            onChange={(e) => setActionFilter(e.target.value)}
            className="h-10 rounded-lg border border-zinc-200 bg-white px-3 text-sm text-zinc-800 focus:border-blue-600 focus:outline-none dark:border-zinc-800 dark:bg-[#202B33] dark:text-zinc-100"
          >
            <option value="all">All actions</option>
            <option value="proposal_approved">Approved</option>
            <option value="proposal_edited">Edited</option>
            <option value="proposal_rejected">Rejected</option>
            <option value="proposal_executed">Executed</option>
            <option value="draft_submitted">Draft submitted</option>
            <option value="digest_dismissed">Digest dismissed</option>
          </select>

          <button
            type="button"
            onClick={exportCsv}
            className="inline-flex h-10 items-center gap-1.5 rounded-lg border border-zinc-300 bg-white px-3.5 text-xs font-medium text-zinc-800 whitespace-nowrap shrink-0 transition-colors hover:bg-zinc-100 dark:border-zinc-700 dark:bg-[#202B33] dark:text-zinc-200 dark:hover:bg-zinc-800"
          >
            <DownloadIcon className="h-3.5 w-3.5" />
            <span>Export CSV</span>
          </button>
        </div>
      </div>

      <div className="overflow-x-auto rounded-2xl border border-zinc-200 bg-white dark:border-[#2F3D47] dark:bg-[#202B33]">
        <table className="w-full min-w-[740px] border-collapse text-left text-xs">
          <thead>
            <tr className="border-b border-zinc-200 text-zinc-500 dark:border-zinc-800 dark:text-zinc-400">
              <th className="px-5 py-3.5 font-medium">Timestamp</th>
              <th className="px-5 py-3.5 font-medium">Actor</th>
              <th className="px-5 py-3.5 font-medium">Action</th>
              <th className="px-5 py-3.5 font-medium">Entity</th>
              <th className="px-5 py-3.5 font-medium">Summary</th>
              <th className="px-5 py-3.5 text-right font-medium">Snapshot</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800/70">
            {filtered.map((ev) => {
              const isOpen = expandedId === ev.id;
              const hasDiff = Boolean(ev.before_snapshot || ev.after_snapshot);
              return (
                <tr
                  key={ev.id}
                  className="align-top transition-colors hover:bg-zinc-50/70 dark:hover:bg-zinc-800/30"
                >
                  <td className="px-5 py-3.5 font-mono tabular-nums whitespace-nowrap text-zinc-500 dark:text-zinc-400">
                    {formatFullTimestamp(ev.timestamp)}
                  </td>
                  <td className="px-5 py-3.5 whitespace-nowrap">
                    <p className="font-medium text-zinc-950 dark:text-zinc-100">
                      {ev.actor_name}
                    </p>
                    <p className="text-zinc-500 dark:text-zinc-400">
                      {formatRole(ev.actor_role)}
                    </p>
                  </td>
                  <td
                    className={`px-5 py-3.5 font-medium whitespace-nowrap ${actionColorClass(ev.action)}`}
                  >
                    {formatActionLabel(ev.action)}
                  </td>
                  <td className="px-5 py-3.5 font-mono tabular-nums whitespace-nowrap text-zinc-700 dark:text-zinc-300">
                    {ev.entity_id}
                  </td>
                  <td className="px-5 py-3.5 text-zinc-700 dark:text-zinc-300">
                    <p className="leading-relaxed">{ev.summary}</p>
                    {isOpen && hasDiff && (
                      <div className="mt-2 space-y-1 rounded-lg border border-zinc-200 bg-zinc-50 p-3 font-mono text-[11px] dark:border-zinc-800 dark:bg-[#182026]">
                        {ev.before_snapshot && (
                          <p className="text-zinc-500 dark:text-zinc-400">
                            Before: {ev.before_snapshot}
                          </p>
                        )}
                        {ev.after_snapshot && (
                          <p className="text-zinc-900 dark:text-zinc-200">
                            After: {ev.after_snapshot}
                          </p>
                        )}
                      </div>
                    )}
                  </td>
                  <td className="px-5 py-3.5 text-right whitespace-nowrap">
                    {hasDiff ? (
                      <button
                        type="button"
                        onClick={() => setExpandedId(isOpen ? null : ev.id)}
                        className="font-medium text-[#0284C7] hover:underline dark:text-[#38BDF8]"
                      >
                        {isOpen ? "Hide" : "Inspect"}
                      </button>
                    ) : (
                      <span className="text-zinc-400">—</span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
