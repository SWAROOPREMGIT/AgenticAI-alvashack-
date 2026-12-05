"use client";

import { useEffect, useRef, useState } from "react";
import type { BotMessage, Proposal, StaffAccount, TimetableEntry } from "../lib/types";
import { formatRole, formatShortTime } from "../lib/format";
import { BotIcon, CloseIcon, LockIcon, SendIcon } from "./Icons";

interface AiBotPanelProps {
  proposals: Proposal[];
  timetable: TimetableEntry[];
  currentUser: StaffAccount;
  messages: BotMessage[];
  onMessagesChange: React.Dispatch<React.SetStateAction<BotMessage[]>>;
  initialPrompt?: string | null;
  onConsumeInitialPrompt?: () => void;
  variant?: "page" | "drawer";
  onCloseDrawer?: () => void;
}

const STARTER_PROMPTS = [
  "Summarize today's urgent actions in priority order",
  "How should we resolve the Period 3 Science Lab room clash?",
  "Compare the substitute candidates for Grade 8B Mathematics",
  "Write a brief, supportive English attendance check-in template",
];

export function AiBotPanel({
  proposals,
  timetable,
  currentUser,
  messages,
  onMessagesChange,
  initialPrompt,
  onConsumeInitialPrompt,
  variant = "page",
  onCloseDrawer,
}: AiBotPanelProps) {
  const [input, setInput] = useState("");
  const [isSending, setIsSending] = useState(false);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const consumedRef = useRef<string | null>(null);

  const pendingProposals = proposals.filter((p) => p.status === "pending");
  const clashedSlots = timetable.filter((t) => t.status === "clash");
  const uncoveredSlots = timetable.filter((t) => t.status === "uncovered");

  function buildProposalSnapshot(p: Proposal) {
    const payload = p.edited_payload ?? p.original_payload;
    let details = "";
    if (payload.kind === "resource_clash") {
      const rec = payload.resolution_options.find(
        (o) => o.code === payload.recommended_option,
      );
      details = `Room: ${payload.room_label} (${payload.room_ref}), ${payload.start}-${payload.end}, affected=${payload.affected_students} students. Recommended: ${rec ? rec.title : payload.recommended_option}.`;
    } else if (payload.kind === "substitution") {
      const candList = payload.candidates
        .map(
          (c) =>
            `#${c.rank} ${c.staff_label} (score ${c.score}/100, load ${c.projected_weekly_periods}/${c.max_weekly_periods}, subject=${Math.round(c.components.subject_match * 100)}%, fairness=${Math.round(c.components.workload_fairness * 100)}%)`,
        )
        .join("; ");
      details = `${payload.slot.class_label} ${payload.slot.subject} Period ${payload.slot.period} (${payload.slot.start}-${payload.slot.end}), absent: ${payload.absent_staff_label}. Candidates: ${candList}.`;
    } else if (payload.kind === "attendance_warning") {
      details = `${payload.student_label} (${payload.class_label}): ${payload.metrics.absent_days}/${payload.metrics.scheduled_days} absent (${Math.round(payload.metrics.absence_rate * 1000) / 10}%), ${payload.metrics.current_consecutive} consecutive unexcused. Interventions: ${payload.suggested_interventions.map((i) => i.title).join("; ")}.`;
    } else if (payload.kind === "parent_message") {
      details = `Language: ${payload.language.toUpperCase()}, channel: ${payload.send_channel}, template: ${payload.template_id}, status: ${payload.translation_status}.`;
    } else if (payload.kind === "parent_query_triage") {
      details = `Query ${payload.query_ref} (${payload.language.toUpperCase()}), category: ${payload.category}, priority: ${payload.priority_code}, owner: ${formatRole(payload.suggested_owner_role)}.`;
    }

    return {
      id: p.id,
      type: p.type,
      status: p.status,
      priority: p.priority,
      assigned_role: p.assigned_role,
      title: p.title,
      summary: p.summary,
      explanation: p.explanation,
      details,
    };
  }

  function buildRedactedContext(): string {
    const lines = [
      `Pending proposals (${pendingProposals.length} of ${proposals.length} total):`,
      ...pendingProposals.map(
        (p) =>
          `- ${p.id} [${p.type}, ${p.priority} priority, owner=${p.assigned_role}]: ${p.title} — ${p.summary}`,
      ),
      `Open timetable issues: ${clashedSlots.length} clashed slots, ${uncoveredSlots.length} uncovered slots.`,
    ];
    return lines.join("\n");
  }

  async function sendMessage(text: string) {
    const trimmed = text.trim();
    if (!trimmed || isSending) return;

    const userMsg: BotMessage = {
      id: `msg-${Date.now()}-u`,
      role: "user",
      text: trimmed,
      timestamp: new Date().toISOString(),
    };

    const nextHistory = [...messages, userMsg];
    onMessagesChange(nextHistory);
    setInput("");
    setIsSending(true);

    try {
      const response = await fetch("/api/bot", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: trimmed,
          history: messages
            .filter((m) => !m.isError)
            .slice(-6)
            .map((m) => ({ role: m.role, text: m.text })),
          contextSummary: buildRedactedContext(),
          proposalsContext: proposals.map(buildProposalSnapshot),
          timetableIssues: [...clashedSlots, ...uncoveredSlots].map((t) => ({
            id: t.id,
            period: t.period,
            time: t.time,
            class_label: t.class_label,
            subject: t.subject,
            room_label: t.room_label,
            staff_label: t.staff_label,
            status: t.status,
            note: t.note ?? "",
            linked_proposal_id: t.linked_proposal_id ?? null,
          })),
          staffRole: formatRole(currentUser.role),
        }),
      });

      const data = (await response.json()) as {
        reply?: string;
        error?: string;
        redactedPromptSent?: boolean;
      };

      if (!response.ok || !data.reply) {
        onMessagesChange((prev) => [
          ...prev,
          {
            id: `msg-${Date.now()}-e`,
            role: "assistant",
            text:
              data.error ??
              "Could not reach the AI assistant right now. Please try again.",
            timestamp: new Date().toISOString(),
            isError: true,
          },
        ]);
      } else {
        onMessagesChange((prev) => [
          ...prev,
          {
            id: `msg-${Date.now()}-a`,
            role: "assistant",
            text: data.reply ?? "",
            timestamp: new Date().toISOString(),
            redacted: data.redactedPromptSent,
          },
        ]);
      }
    } catch {
      onMessagesChange((prev) => [
        ...prev,
        {
          id: `msg-${Date.now()}-net`,
          role: "assistant",
          text: "Network error while contacting the AI assistant endpoint. Please verify the server is running and try again.",
          timestamp: new Date().toISOString(),
          isError: true,
        },
      ]);
    } finally {
      setIsSending(false);
    }
  }

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isSending]);

  useEffect(() => {
    if (!initialPrompt) {
      consumedRef.current = null;
      return;
    }
    if (initialPrompt !== consumedRef.current && !isSending) {
      consumedRef.current = initialPrompt;
      onConsumeInitialPrompt?.();
      void sendMessage(initialPrompt);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialPrompt]);

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    void sendMessage(input);
  }

  const isDrawer = variant === "drawer";

  return (
    <div
      className={`flex flex-col ${
        isDrawer
          ? "h-full bg-white dark:bg-[#1E272E]"
          : "min-h-[620px] rounded-2xl border border-slate-200 bg-white dark:border-[#2F3D47] dark:bg-[#202B33]"
      }`}
    >
      {/* Header */}
      <div className="flex items-center justify-between gap-4 border-b border-slate-200 px-5 py-4 dark:border-[#2F3D47]">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#00AEFF]/15 text-[#0284C7] dark:bg-[#00AEFF]/20 dark:text-[#38BDF8]">
            <BotIcon className="h-5 w-5" />
          </div>
          <div>
            <h2 className="font-display text-base font-semibold text-[#1C252C] dark:text-white">
              School Ops AI Bot
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              PII-redacted guidance · Advisory only
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {messages.length > 0 && (
            <button
              type="button"
              onClick={() => onMessagesChange([])}
              className="rounded-lg px-2.5 py-1.5 text-xs font-medium text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-[#2A3741] dark:hover:text-white"
            >
              Clear
            </button>
          )}
          {isDrawer && onCloseDrawer && (
            <button
              type="button"
              onClick={onCloseDrawer}
              aria-label="Close AI Bot drawer"
              className="flex h-8 w-8 items-center justify-center rounded-lg text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-[#2A3741] dark:hover:text-white"
            >
              <CloseIcon className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>

      {/* Messages area */}
      <div className="flex flex-1 flex-col gap-4 overflow-y-auto px-5 py-5">
        {messages.length === 0 ? (
          <div className="flex flex-1 flex-col justify-center gap-5 py-4">
            <div className="flex flex-col gap-1.5">
              <p className="font-display text-xl font-semibold text-[#1C252C] dark:text-white">
                How can I help with today&apos;s operations?
              </p>
              <p className="max-w-lg text-sm leading-relaxed text-slate-600 dark:text-slate-400">
                Ask about pending proposals, room clash trade-offs, substitute workload fairness, or drafting supportive parent messages. Every message stays advisory until you approve it in the Inbox.
              </p>
            </div>

            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {STARTER_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => void sendMessage(prompt)}
                  className="rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-3 text-left text-xs font-medium leading-relaxed text-slate-700 transition-colors hover:border-[#00AEFF]/60 hover:bg-[#00AEFF]/5 hover:text-[#1C252C] dark:border-[#2F3D47] dark:bg-[#182026] dark:text-slate-300 dark:hover:border-[#00AEFF]/60 dark:hover:text-white"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg) => (
            <div
              key={msg.id}
              className={`flex flex-col gap-1 ${
                msg.role === "user" ? "items-end" : "items-start"
              }`}
            >
              <div
                className={`max-w-[88%] rounded-2xl px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap ${
                  msg.role === "user"
                    ? "bg-[#FBB03B] text-[#182026] font-medium"
                    : msg.isError
                      ? "border border-rose-300 bg-rose-50 text-rose-800 dark:border-rose-500/40 dark:bg-rose-950/30 dark:text-rose-200"
                      : "border border-slate-200 bg-slate-50 text-slate-800 dark:border-[#2F3D47] dark:bg-[#182026] dark:text-slate-100"
                }`}
              >
                {msg.text}
              </div>
              <span className="px-1 font-mono text-[11px] tabular-nums text-slate-400 dark:text-slate-500">
                {msg.role === "user" ? formatRole(currentUser.role) : "AI Bot"} ·{" "}
                {formatShortTime(msg.timestamp)}
                {msg.redacted ? " · PII scrubbed" : ""}
              </span>
            </div>
          ))
        )}

        {isSending && (
          <div className="flex items-start">
            <div className="rounded-2xl border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-500 dark:border-[#2F3D47] dark:bg-[#182026] dark:text-slate-400">
              Reviewing redacted operations context...
            </div>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {/* Input footer */}
      <form
        onSubmit={handleSubmit}
        className="flex flex-col gap-2 border-t border-slate-200 px-5 py-4 dark:border-[#2F3D47]"
      >
        <div className="flex items-center gap-2">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about clashes, cover teachers, or parent outreach..."
            aria-label="Message School Ops AI Bot"
            disabled={isSending}
            className="h-11 flex-1 rounded-xl border border-slate-200 bg-slate-50 px-4 text-sm text-[#1C252C] placeholder:text-slate-400 focus:border-[#00AEFF] focus:bg-white focus:outline-none disabled:opacity-60 dark:border-[#2F3D47] dark:bg-[#182026] dark:text-white dark:placeholder:text-slate-500 dark:focus:bg-[#182026]"
          />
          <button
            type="submit"
            disabled={isSending || !input.trim()}
            aria-label="Send message"
            className="flex h-11 items-center gap-1.5 rounded-xl bg-[#FBB03B] px-4 text-xs font-semibold text-[#182026] whitespace-nowrap shrink-0 transition-colors hover:bg-[#F59E0B] disabled:cursor-not-allowed disabled:opacity-50"
          >
            <span>Send</span>
            <SendIcon className="h-3.5 w-3.5" />
          </button>
        </div>

        <div className="flex items-center gap-1.5 text-[11px] text-slate-500 dark:text-slate-400">
          <LockIcon className="h-3 w-3 text-[#00AEFF]" />
          <span>
            Phone numbers and emails are automatically redacted before contacting the AI model.
          </span>
        </div>
      </form>
    </div>
  );
}
