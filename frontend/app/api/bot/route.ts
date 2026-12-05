import { NextResponse } from "next/server";
import { GoogleGenAI } from "@google/genai";

interface ChatTurn {
  role: "user" | "assistant";
  text: string;
}

interface ProposalSnapshot {
  id: string;
  type: string;
  status: string;
  priority: "critical" | "high" | "medium" | "low";
  assigned_role: string;
  title: string;
  summary: string;
  explanation?: string;
  details?: string;
}

interface TimetableIssueSnapshot {
  id: string;
  period: number;
  time: string;
  class_label: string;
  subject: string;
  room_label: string;
  staff_label: string;
  status: string;
  note?: string;
  linked_proposal_id?: string | null;
}

interface BotRequestBody {
  message?: string;
  history?: ChatTurn[];
  contextSummary?: string;
  proposalsContext?: ProposalSnapshot[];
  timetableIssues?: TimetableIssueSnapshot[];
  staffRole?: string;
}

const PRIORITY_RANK: Record<string, number> = {
  critical: 0,
  high: 1,
  medium: 2,
  low: 3,
};

function redactPii(text: string): string {
  return text
    .replace(/\+?\d[\d\s-]{7,}\d/g, "[PHONE_REDACTED]")
    .replace(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/gi, "[EMAIL_REDACTED]");
}

function formatPriorityLabel(priority: string): string {
  return priority.charAt(0).toUpperCase() + priority.slice(1);
}

function sortByPriority(items: ProposalSnapshot[]): ProposalSnapshot[] {
  return [...items].sort(
    (a, b) => (PRIORITY_RANK[a.priority] ?? 9) - (PRIORITY_RANK[b.priority] ?? 9),
  );
}

function buildOfflineReply(
  safeMessage: string,
  safeContext: string,
  proposals: ProposalSnapshot[],
  timetableIssues: TimetableIssueSnapshot[],
  staffRole: string,
): string {
  const lower = safeMessage.toLowerCase();
  const pending = sortByPriority(proposals.filter((p) => p.status === "pending"));
  const ready = proposals.filter(
    (p) => p.status === "approved" || p.status === "edited",
  );
  const executed = proposals.filter((p) => p.status === "executed");
  const rejected = proposals.filter((p) => p.status === "rejected");

  // 1. Specific proposal ID lookup (e.g. PROP-2026-041 or 041)
  const idMatch = safeMessage.match(/PROP-\d{4}-\d{3}|\b0(?:39|4[1-9]|5\d)\b/i);
  if (idMatch) {
    const token = idMatch[0].toUpperCase();
    const match = proposals.find(
      (p) => p.id.toUpperCase() === token || p.id.toUpperCase().endsWith(token),
    );
    if (match) {
      return [
        `${match.id} (${formatPriorityLabel(match.priority)} · ${match.status} · owner: ${match.assigned_role})`,
        `Title: ${match.title}`,
        `Summary: ${match.summary}`,
        match.details ? `Details: ${match.details}` : "",
        match.explanation ? `Why suggested: ${match.explanation}` : "",
        match.status === "pending"
          ? "Next step: Open this item in the Approval Inbox to approve, edit, or reject."
          : `Current state: ${match.status}.`,
      ]
        .filter(Boolean)
        .join("\n");
    }
  }

  // 2. Room / resource clash queries
  if (
    lower.includes("clash") ||
    lower.includes("science lab") ||
    lower.includes("rm-lab") ||
    lower.includes("room") ||
    lower.includes("period 3")
  ) {
    const clashes = proposals.filter((p) => p.type === "resource_clash");
    if (clashes.length > 0) {
      const lines = clashes.map((c, idx) => {
        const prefix = `${idx + 1}. ${c.id} [${c.status}, ${c.priority}] — ${c.title}`;
        return [prefix, c.summary, c.details].filter(Boolean).join("\n   ");
      });
      return [
        `Room & resource clash analysis for ${staffRole}:`,
        ...lines,
        "Action required: Approve or edit the resolution in the Approval Inbox before any timetable slot moves.",
      ].join("\n");
    }
    return "No active resource clash proposals are currently open. Check the Timetable view to confirm all rooms are clear.";
  }

  // 3. Substitution / cover teacher comparison
  if (
    lower.includes("sub") ||
    lower.includes("cover") ||
    lower.includes("candidate") ||
    lower.includes("teacher") ||
    lower.includes("math") ||
    lower.includes("8b")
  ) {
    const subs = proposals.filter((p) => p.type === "substitution");
    if (subs.length > 0) {
      const lines = subs.map((s) => {
        const header = `• ${s.id} [${s.status}, ${s.priority}] — ${s.title}`;
        return [header, s.details || s.summary, s.explanation ? `Rationale: ${s.explanation}` : ""]
          .filter(Boolean)
          .join("\n  ");
      });
      return [
        `Substitute coverage & candidate ranking for ${staffRole}:`,
        ...lines,
        "Note: Rankings are deterministic (free period, subject alignment, weekly load fairness) and require staff approval in the Approval Inbox.",
      ].join("\n");
    }
    return "No substitution proposals are currently queued.";
  }

  // 4. Attendance warning / student risk
  if (
    lower.includes("attendance") &&
    !lower.includes("template") &&
    !lower.includes("message") &&
    !lower.includes("draft") &&
    !lower.includes("email") &&
    !lower.includes("sms")
  ) {
    const warnings = proposals.filter((p) => p.type === "attendance_warning");
    if (warnings.length > 0) {
      const lines = warnings.map((w) => {
        const header = `• ${w.id} [${w.status}, ${w.priority}, owner=${w.assigned_role}] — ${w.title}`;
        return [header, w.details || w.summary, w.explanation ? `Evidence: ${w.explanation}` : ""]
          .filter(Boolean)
          .join("\n  ");
      });
      return [
        `Attendance early warnings for ${staffRole}:`,
        ...lines,
        "Next step: Counselor review in the Approval Inbox schedules the check-in and queues guardian outreach.",
      ].join("\n");
    }
    return "No open attendance warning proposals at the moment.";
  }

  // 5. Parent template / outreach / multilingual drafts / query triage
  if (
    lower.includes("template") ||
    lower.includes("parent") ||
    lower.includes("guardian") ||
    lower.includes("kannada") ||
    lower.includes("hindi") ||
    lower.includes("english") ||
    lower.includes("draft") ||
    lower.includes("query") ||
    lower.includes("triage") ||
    lower.includes("bus") ||
    lower.includes("attendance check-in")
  ) {
    const parentItems = proposals.filter(
      (p) => p.type === "parent_message" || p.type === "parent_query_triage",
    );
    const lines: string[] = [];

    if (lower.includes("template") || lower.includes("write") || lower.includes("english")) {
      lines.push(
        "Supportive English attendance check-in template:",
        'Subject: Supportive attendance check-in for [Student Name]',
        'Body: "Hello [Guardian Name], we noticed [Student Name] missed several school days recently and want to support their learning. Please reply with a convenient time for a brief 10-minute call this week."',
      );
    }

    if (parentItems.length > 0) {
      lines.push(
        `Queued parent communication items (${parentItems.length}):`,
        ...parentItems.map(
          (p) =>
            `- ${p.id} [${p.status}, ${p.priority}, owner=${p.assigned_role}]: ${p.title} — ${p.summary}`,
        ),
      );
    }

    lines.push(
      "Create or customize drafts in Parent Messages, then approve them in the Approval Inbox before mock-channel delivery.",
    );
    return lines.join("\n");
  }

  // 6. Timetable / schedule overview
  if (lower.includes("timetable") || lower.includes("schedule") || lower.includes("uncovered")) {
    if (timetableIssues.length > 0) {
      const lines = timetableIssues.map(
        (t) =>
          `- Period ${t.period} (${t.time}) · ${t.class_label} ${t.subject} in ${t.room_label} [${t.status.toUpperCase()}]${t.linked_proposal_id ? ` -> ${t.linked_proposal_id}` : ""}`,
      );
      return [
        `Open timetable issues (${timetableIssues.length}):`,
        ...lines,
        "Approve the linked proposals in the Approval Inbox and click Execute to apply updates.",
      ].join("\n");
    }
    return "All timetable slots are currently scheduled or covered with zero open clashes.";
  }

  // 7. Digest / Audit / Approval workflow / RBAC / Privacy questions
  if (lower.includes("digest")) {
    return [
      `Daily Digest overview for ${staffRole}:`,
      "The Daily Digest ranks active operational items deterministically using urgency (40%), student/operational impact (35%), and time sensitivity (25%).",
      `Currently ${pending.length} pending proposal(s) link directly from the digest. You can open any item in the Approval Inbox, snooze it for 2 hours, or dismiss it with an audit-logged reason.`,
    ].join("\n");
  }

  if (lower.includes("audit") || lower.includes("log") || lower.includes("history")) {
    return [
      "Audit Trail policy:",
      "Every proposal creation, edit, approval, rejection, mock execution, and digest dismissal/snooze writes an immutable append-only event with actor, timestamp, and before/after snapshots.",
      "Open the Audit Log view to filter events by action or export them as CSV.",
    ].join("\n");
  }

  if (
    lower.includes("approv") ||
    lower.includes("reject") ||
    lower.includes("edit") ||
    lower.includes("execut") ||
    lower.includes("role") ||
    lower.includes("permission") ||
    lower.includes("rbac")
  ) {
    return [
      `Human-in-the-loop approval & RBAC rules (current role: ${staffRole}):`,
      "- Every suggestion starts in Pending review; no message or schedule change executes without a recorded human decision.",
      "- Coordinators can decide Coordinator items (clashes, substitutions, query triage); Counselors decide Counselor items (attendance warnings, parent messages); Admins can decide all items; Teachers have read-only view on approvals.",
      "- Editing preserves the original snapshot and increments the version; rejecting requires a reason; Execute runs only through the mock channel after approval.",
    ].join("\n");
  }

  if (lower.includes("privacy") || lower.includes("pii") || lower.includes("redact")) {
    return [
      "Privacy & PII redaction rules:",
      "Phone numbers and email addresses are automatically redacted before contacting any AI model, and only synthetic demo data is used.",
      "Outbound parent messages are recorded via the mock channel (no real SMS or email is sent).",
    ].join("\n");
  }

  // 8. Priority summary / urgent actions / overview / status / counts
  if (
    lower.includes("priorit") ||
    lower.includes("urgent") ||
    lower.includes("summar") ||
    lower.includes("today") ||
    lower.includes("brief") ||
    lower.includes("status") ||
    lower.includes("pending") ||
    lower.includes("all") ||
    lower.includes("list") ||
    lower.includes("help")
  ) {
    if (pending.length === 0 && ready.length === 0) {
      return [
        `Workspace status for ${staffRole}: All pending proposals have been decided (${executed.length} executed, ${rejected.length} rejected).`,
        timetableIssues.length > 0
          ? `${timetableIssues.length} timetable issue(s) remain open in Timetable view.`
          : "Zero open timetable clashes or uncovered slots.",
      ].join("\n");
    }

    const topLines = pending.map((p, idx) => {
      const label = formatPriorityLabel(p.priority);
      return `${idx + 1}. [${label}] ${p.id} (${p.assigned_role}): ${p.title}\n   ${p.summary}`;
    });

    const statusLine = `Queue summary: ${pending.length} pending, ${ready.length} approved/ready to execute, ${executed.length} executed, ${rejected.length} rejected; ${timetableIssues.length} open timetable slot issue(s).`;

    return [
      `Today's priorities for ${staffRole}:`,
      ...topLines,
      statusLine,
      "Every action stays advisory until reviewed and executed in the Approval Inbox.",
    ].join("\n");
  }

  // 9. Keyword relevance search across proposals and timetable issues
  const stopWords = new Set([
    "the", "and", "for", "with", "that", "this", "what", "when", "where",
    "which", "who", "why", "how", "are", "was", "were", "can", "could",
    "should", "would", "about", "into", "from", "have", "has", "does",
    "tell", "give", "show", "explain", "please", "any", "now", "our",
  ]);
  const queryTerms = lower
    .replace(/[^a-z0-9\s-]/g, " ")
    .split(/\s+/)
    .filter((w) => w.length >= 2 && !stopWords.has(w));

  if (queryTerms.length > 0) {
    const scoredProposals = proposals
      .map((p) => {
        const hay = `${p.id} ${p.type} ${p.assigned_role} ${p.title} ${p.summary} ${p.explanation ?? ""} ${p.details ?? ""}`.toLowerCase();
        const hits = queryTerms.filter((t) => hay.includes(t)).length;
        return { proposal: p, hits };
      })
      .filter((x) => x.hits > 0)
      .sort((a, b) => b.hits - a.hits || (PRIORITY_RANK[a.proposal.priority] ?? 9) - (PRIORITY_RANK[b.proposal.priority] ?? 9));

    const matchedSlots = timetableIssues.filter((t) => {
      const hay = `${t.id} period ${t.period} ${t.class_label} ${t.subject} ${t.room_label} ${t.staff_label} ${t.status} ${t.note ?? ""}`.toLowerCase();
      return queryTerms.some((tTerm) => hay.includes(tTerm));
    });

    if (scoredProposals.length > 0 || matchedSlots.length > 0) {
      const out: string[] = [];
      if (scoredProposals.length > 0) {
        out.push(`Matching items from your current workspace (${staffRole}):`);
        for (const { proposal: p } of scoredProposals.slice(0, 3)) {
          out.push(
            `- ${p.id} [${formatPriorityLabel(p.priority)} · ${p.status} · owner=${p.assigned_role}]: ${p.title}`,
            `  ${p.details || p.summary}`,
            ...(p.explanation ? [`  Why suggested: ${p.explanation}`] : []),
          );
        }
      }
      if (matchedSlots.length > 0) {
        out.push(
          "Related timetable slots:",
          ...matchedSlots.slice(0, 3).map(
            (t) =>
              `- Period ${t.period} (${t.time}) · ${t.class_label} ${t.subject} in ${t.room_label} [${t.status}]${t.linked_proposal_id ? ` -> ${t.linked_proposal_id}` : ""}`,
          ),
        );
      }
      return out.join("\n");
    }
  }

  // 10. Greeting or open-ended fallback
  if (/^(hi|hello|hey|good morning|good afternoon)\b/i.test(safeMessage.trim())) {
    return [
      `Hello! I'm the School Ops AI Bot assisting ${staffRole}.`,
      `You currently have ${pending.length} pending proposal(s) and ${timetableIssues.length} open timetable issue(s).`,
      "Ask me to summarize today's priorities, explain a proposal (like PROP-2026-041), compare substitute teachers, check attendance risks, or draft a parent message.",
    ].join("\n");
  }

  return [
    `I couldn't find a direct match for "${safeMessage}" in the current workspace data (${pending.length} pending proposals, ${timetableIssues.length} timetable issues).`,
    "Note: The bot is currently running in offline mode because GEMINI_API_KEY is not configured in frontend/.env.local.",
    "You can ask about any class (Grade 8A/8B/9A), room (Science Lab, Computer Lab), teacher (Teacher 001–007), student (Student 08A-03), proposal ID (PROP-2026-041..045), digest, audit log, or approval rules — or add GEMINI_API_KEY to frontend/.env.local for full Gemini AI replies.",
  ].join("\n");
}

export async function POST(request: Request) {
  try {
    const body = (await request.json()) as BotRequestBody;
    const rawMessage = typeof body.message === "string" ? body.message.trim() : "";
    if (!rawMessage) {
      return NextResponse.json(
        { error: "Please enter a message for the AI assistant." },
        { status: 400 },
      );
    }

    const safeMessage = redactPii(rawMessage);
    const safeContext = redactPii(
      typeof body.contextSummary === "string" ? body.contextSummary : "",
    );
    const staffRole =
      typeof body.staffRole === "string" ? body.staffRole : "staff";
    const proposalsContext = Array.isArray(body.proposalsContext)
      ? body.proposalsContext.map((p) => ({
          ...p,
          title: redactPii(p.title),
          summary: redactPii(p.summary),
          explanation: p.explanation ? redactPii(p.explanation) : undefined,
          details: p.details ? redactPii(p.details) : undefined,
        }))
      : [];
    const timetableIssues = Array.isArray(body.timetableIssues)
      ? body.timetableIssues
      : [];

    const apiKey = process.env.GEMINI_API_KEY?.trim();
    const provider = process.env.LLM_PROVIDER?.trim().toLowerCase();
    if (!apiKey || provider === "mock") {
      return NextResponse.json({
        reply: buildOfflineReply(
          safeMessage,
          safeContext,
          proposalsContext,
          timetableIssues,
          staffRole,
        ),
        redactedPromptSent: safeMessage !== rawMessage,
        mode: "offline_mock",
      });
    }

    const historyLines = Array.isArray(body.history)
      ? body.history
          .slice(-6)
          .map(
            (turn) =>
              `${turn.role === "user" ? "Staff" : "Assistant"}: ${redactPii(turn.text)}`,
          )
          .join("\n")
      : "";

    const ai = new GoogleGenAI({ apiKey });

    const systemInstruction = [
      "You are the School Ops Copilot AI Assistant helping school staff manage attendance interventions, timetable clashes, substitute teacher rankings, and multilingual parent communication (English, Kannada, Hindi).",
      "Core operational rules:",
      "1. Never claim to send messages or change schedules automatically — every action must be approved by a human staff member in the Approval Inbox.",
      "2. Keep responses concise, structured, practical, and warm (under 180 words unless asked for a detailed draft).",
      "3. Use only the redacted operational context provided; never ask for or invent real student or guardian personal contact details.",
      `Current staff role: ${staffRole}.`,
    ].join("\n");

    const structuredProposals = proposalsContext
      .map(
        (p) =>
          `- ${p.id} [${p.status}, ${p.priority}, owner=${p.assigned_role}]: ${p.title}. ${p.details ?? p.summary}`,
      )
      .join("\n");

    const promptParts = [
      structuredProposals
        ? `Current proposals:\n${structuredProposals}`
        : safeContext
          ? `Current redacted workspace state:\n${safeContext}`
          : "",
      historyLines ? `Recent conversation:\n${historyLines}` : "",
      `Staff question: ${safeMessage}`,
    ]
      .filter(Boolean)
      .join("\n\n");

    const model =
      process.env.GEMINI_MODEL?.trim() ||
      process.env.LLM_MODEL?.trim() ||
      "gemini-2.5-flash";

    const response = await ai.models.generateContent({
      model,
      contents: promptParts,
      config: {
        systemInstruction,
      },
    });

    const reply = response.text?.trim();
    if (!reply) {
      return NextResponse.json(
        { error: "The assistant returned an empty response. Please try again." },
        { status: 502 },
      );
    }

    return NextResponse.json({
      reply,
      redactedPromptSent: safeMessage !== rawMessage,
      mode: "gemini",
    });
  } catch (err) {
    const message =
      err instanceof Error ? err.message : "Failed to reach the AI assistant.";
    const status =
      message.includes("429") || message.includes("RESOURCE_EXHAUSTED")
        ? 429
        : message.includes("403") ||
            message.includes("PERMISSION_DENIED") ||
            message.includes("API_KEY_INVALID")
          ? 403
          : 500;

    return NextResponse.json(
      {
        error:
          status === 403
            ? "API key permission error. Please check your key in Settings > Secrets."
            : status === 429
              ? "Rate limit reached for the current API key. Please try again shortly."
              : message,
      },
      { status },
    );
  }
}
