"use client";

import { useState } from "react";
import type { TimetableEntry } from "../lib/types";
import { ArrowRightIcon } from "./Icons";

interface TimetableClashViewProps {
  entries: TimetableEntry[];
  onOpenProposal: (proposalId: string) => void;
}

const PERIODS = [
  { period: 1, time: "08:30–09:15" },
  { period: 2, time: "09:20–10:05" },
  { period: 3, time: "10:15–11:00" },
  { period: 4, time: "11:15–12:00" },
  { period: 5, time: "13:00–13:45" },
];

const CLASSES = [
  { ref: "CLS-08A", label: "Grade 8A" },
  { ref: "CLS-08B", label: "Grade 8B" },
  { ref: "CLS-09A", label: "Grade 9A" },
];

const ROOMS = [
  { ref: "RM-08A", label: "Room 8A", capacity: 36, resource: "Projector" },
  { ref: "RM-08B", label: "Room 8B", capacity: 36, resource: "Projector" },
  { ref: "RM-09A", label: "Room 9A", capacity: 38, resource: "Projector" },
  { ref: "RM-LAB", label: "Science Lab", capacity: 30, resource: "Lab benches" },
  { ref: "RM-COMP", label: "Computer Lab", capacity: 30, resource: "30 terminals" },
  { ref: "RM-LIB", label: "Library", capacity: 40, resource: "Reading hall" },
];

export function TimetableClashView({
  entries,
  onOpenProposal,
}: TimetableClashViewProps) {
  const [filterMode, setFilterMode] = useState<"all" | "issues">("all");

  const clashCount = entries.filter((e) => e.status === "clash").length;
  const uncoveredCount = entries.filter((e) => e.status === "uncovered").length;
  const coveredCount = entries.filter((e) => e.status === "covered").length;

  function findSlot(
    period: number,
    classRef: string,
  ): TimetableEntry | undefined {
    return entries.find((e) => e.period === period && e.class_ref === classRef);
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="font-display text-2xl font-semibold text-zinc-950 dark:text-zinc-50">
            Timetable & Resource Clashes
          </h2>
          <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
            Friday, December 4 ·{" "}
            <span className="font-mono tabular-nums text-rose-700 dark:text-rose-400">
              {clashCount > 0 ? `${clashCount} clashed slots` : "0 clashes"}
            </span>{" "}
            ·{" "}
            <span className="font-mono tabular-nums text-amber-700 dark:text-amber-400">
              {uncoveredCount} uncovered
            </span>{" "}
            ·{" "}
            <span className="font-mono tabular-nums text-emerald-700 dark:text-emerald-400">
              {coveredCount} covered
            </span>
          </p>
        </div>

        <div
          role="tablist"
          aria-label="Timetable filter"
          className="inline-flex w-fit items-center gap-1 rounded-lg border border-zinc-200 bg-white p-1 dark:border-zinc-800 dark:bg-[#202B33]"
        >
          <button
            role="tab"
            type="button"
            aria-selected={filterMode === "all"}
            onClick={() => setFilterMode("all")}
            className={`rounded-md px-3 py-1.5 text-xs font-medium whitespace-nowrap shrink-0 transition-colors ${
              filterMode === "all"
                ? "bg-[#FBB03B] text-[#182026] font-semibold"
                : "text-zinc-600 hover:text-zinc-950 dark:text-zinc-400 dark:hover:text-zinc-100"
            }`}
          >
            Full schedule
          </button>
          <button
            role="tab"
            type="button"
            aria-selected={filterMode === "issues"}
            onClick={() => setFilterMode("issues")}
            className={`rounded-md px-3 py-1.5 text-xs font-medium whitespace-nowrap shrink-0 transition-colors ${
              filterMode === "issues"
                ? "bg-[#FBB03B] text-[#182026] font-semibold"
                : "text-zinc-600 hover:text-zinc-950 dark:text-zinc-400 dark:hover:text-zinc-100"
            }`}
          >
            Highlight issues
          </button>
        </div>
      </div>

      {/* Period x Class Matrix */}
      <div className="overflow-x-auto rounded-2xl border border-zinc-200 bg-white dark:border-[#2F3D47] dark:bg-[#202B33]">
        <table className="w-full min-w-[740px] border-collapse text-left">
          <thead>
            <tr className="border-b border-zinc-200 text-xs text-zinc-500 dark:border-zinc-800 dark:text-zinc-400">
              <th className="w-36 px-5 py-3.5 font-medium">Period</th>
              {CLASSES.map((cls) => (
                <th key={cls.ref} className="px-5 py-3.5 font-medium">
                  {cls.label}{" "}
                  <span className="font-mono font-normal text-zinc-400 dark:text-zinc-500">
                    ({cls.ref})
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-200 dark:divide-[#2F3D47]">
            {PERIODS.map((p) => (
              <tr key={p.period}>
                <td className="align-top px-5 py-4">
                  <p className="text-sm font-semibold text-zinc-950 dark:text-zinc-100">
                    Period {p.period}
                  </p>
                  <p className="mt-0.5 font-mono text-xs tabular-nums text-zinc-500 dark:text-zinc-400">
                    {p.time}
                  </p>
                </td>
                {CLASSES.map((cls) => {
                  const slot = findSlot(p.period, cls.ref);
                  if (!slot) {
                    return (
                      <td
                        key={cls.ref}
                        className="px-5 py-4 text-xs text-zinc-400"
                      >
                        Free period
                      </td>
                    );
                  }

                  const isIssue =
                    slot.status === "clash" || slot.status === "uncovered";
                  const dimmed = filterMode === "issues" && !isIssue;

                  return (
                    <td
                      key={cls.ref}
                      className={`align-top border-l border-zinc-100 px-5 py-4 transition-opacity dark:border-zinc-800/70 ${
                        dimmed ? "opacity-30" : ""
                      } ${
                        slot.status === "clash"
                          ? "bg-rose-50/75 dark:bg-rose-950/25"
                          : slot.status === "uncovered"
                            ? "bg-amber-50/75 dark:bg-amber-950/25"
                            : slot.status === "covered"
                              ? "bg-emerald-50/50 dark:bg-emerald-950/20"
                              : ""
                      }`}
                    >
                      <div className="flex flex-col gap-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-sm font-semibold text-zinc-950 dark:text-zinc-100">
                            {slot.subject}
                          </span>
                          {slot.status === "clash" && (
                            <span className="text-xs font-semibold text-rose-700 dark:text-rose-400">
                              Room clash
                            </span>
                          )}
                          {slot.status === "uncovered" && (
                            <span className="text-xs font-semibold text-amber-700 dark:text-amber-400">
                              Uncovered
                            </span>
                          )}
                          {slot.status === "covered" && (
                            <span className="text-xs font-medium text-emerald-700 dark:text-emerald-400">
                              Covered
                            </span>
                          )}
                        </div>

                        <p className="text-xs text-zinc-600 dark:text-zinc-400">
                          {slot.staff_label} · {slot.room_label}
                        </p>

                        {slot.note && (
                          <p className="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">
                            {slot.note}
                          </p>
                        )}

                        {slot.linked_proposal_id && (
                          <button
                            type="button"
                            onClick={() =>
                              onOpenProposal(slot.linked_proposal_id!)
                            }
                            className="mt-1.5 inline-flex w-fit items-center gap-1 text-xs font-medium text-[#0284C7] hover:underline dark:text-[#38BDF8]"
                          >
                            <span>
                              {isIssue ? "Resolve in Inbox" : "Inspect approval"}
                            </span>
                            <ArrowRightIcon className="h-3 w-3" />
                          </button>
                        )}
                      </div>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Campus Room Inventory */}
      <section aria-label="Room inventory" className="flex flex-col gap-3">
        <h3 className="font-display text-lg font-semibold text-zinc-950 dark:text-zinc-100">
          Campus rooms & Period 3 occupancy
        </h3>
        <div className="overflow-x-auto rounded-2xl border border-zinc-200 bg-white dark:border-[#2F3D47] dark:bg-[#202B33]">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-zinc-200 text-zinc-500 dark:border-zinc-800 dark:text-zinc-400">
                <th className="px-5 py-3.5 font-medium">Room ID</th>
                <th className="px-5 py-3.5 font-medium">Name</th>
                <th className="px-5 py-3.5 font-medium">Equipment</th>
                <th className="px-5 py-3.5 text-right font-medium">Capacity</th>
                <th className="px-5 py-3.5 font-medium">Period 3 (10:15–11:00)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800/70">
              {ROOMS.map((room) => {
                const p3Bookings = entries.filter(
                  (e) => e.period === 3 && e.room_ref === room.ref,
                );
                const hasClash = p3Bookings.length > 1;
                return (
                  <tr key={room.ref}>
                    <td className="px-5 py-3.5 font-mono tabular-nums text-zinc-500 dark:text-zinc-400">
                      {room.ref}
                    </td>
                    <td className="px-5 py-3.5 font-medium text-zinc-950 dark:text-zinc-100">
                      {room.label}
                    </td>
                    <td className="px-5 py-3.5 text-zinc-600 dark:text-zinc-400">
                      {room.resource}
                    </td>
                    <td className="px-5 py-3.5 text-right font-mono tabular-nums text-zinc-700 dark:text-zinc-300">
                      {room.capacity} seats
                    </td>
                    <td className="px-5 py-3.5">
                      {hasClash ? (
                        <span className="font-medium text-rose-700 dark:text-rose-400">
                          Conflict ({p3Bookings.map((b) => b.class_label).join(" + ")})
                        </span>
                      ) : p3Bookings.length === 1 ? (
                        <span className="text-zinc-700 dark:text-zinc-300">
                          Booked · {p3Bookings[0].class_label} ({p3Bookings[0].subject})
                        </span>
                      ) : (
                        <span className="font-medium text-emerald-700 dark:text-emerald-400">
                          Available
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
