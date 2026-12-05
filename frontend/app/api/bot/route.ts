import { NextResponse } from "next/server";
import { GoogleGenAI, ThinkingLevel } from "@google/genai";

interface ChatTurn {
  role: "user" | "assistant";
  text: string;
}

interface BotRequestBody {
  message?: string;
  history?: ChatTurn[];
  contextSummary?: string;
  staffRole?: string;
}

function redactPii(text: string): string {
  return text
    .replace(/\+?\d[\d\s-]{7,}\d/g, "[PHONE_REDACTED]")
    .replace(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/gi, "[EMAIL_REDACTED]");
}

export async function POST(request: Request) {
  try {
    const apiKey = process.env.GEMINI_API_KEY;
    if (!apiKey) {
      return NextResponse.json(
        {
          error:
            "GEMINI_API_KEY is not configured. Check your API key in the Settings > Secrets panel.",
        },
        { status: 503 },
      );
    }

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

    const historyLines = Array.isArray(body.history)
      ? body.history
          .slice(-6)
          .map(
            (turn) =>
              `${turn.role === "user" ? "Staff" : "Assistant"}: ${redactPii(turn.text)}`,
          )
          .join("\n")
      : "";

    const ai = new GoogleGenAI({
      apiKey,
      httpOptions: {
        headers: {
          "User-Agent": "aistudio-build",
        },
      },
    });

    const systemInstruction = [
      "You are the School Ops Copilot AI Assistant helping school staff manage attendance interventions, timetable clashes, substitute teacher rankings, and multilingual parent communication (English, Kannada, Hindi).",
      "Core operational rules:",
      "1. Never claim to send messages or change schedules automatically — every action must be approved by a human staff member in the Approval Inbox.",
      "2. Keep responses concise, structured, practical, and warm (under 180 words unless asked for a detailed draft).",
      "3. Use only the redacted operational context provided; never ask for or invent real student or guardian personal contact details.",
      `Current staff role: ${staffRole}.`,
    ].join("\n");

    const promptParts = [
      safeContext ? `Current redacted workspace state:\n${safeContext}` : "",
      historyLines ? `Recent conversation:\n${historyLines}` : "",
      `Staff question: ${safeMessage}`,
    ]
      .filter(Boolean)
      .join("\n\n");

    const response = await ai.models.generateContent({
      model: "gemini-4-hydrogen",
      contents: promptParts,
      config: {
        systemInstruction,
        thinkingConfig: { thinkingLevel: ThinkingLevel.LOW },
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
