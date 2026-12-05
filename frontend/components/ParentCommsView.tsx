"use client";

import { useMemo, useState } from "react";
import type { LanguageCode, ParentMessagePayload } from "../lib/types";
import { SYNTHETIC_STUDENTS } from "../lib/seed-data";
import { formatLanguage } from "../lib/format";
import { LockIcon } from "./Icons";

interface ParentCommsViewProps {
  onSubmitDraft: (
    payload: ParentMessagePayload,
    redactedPreview: string,
  ) => void;
}

const TEMPLATES: Record<
  LanguageCode,
  Record<
    ParentMessagePayload["intent"],
    {
      subject: string;
      body: string;
      templateId: string;
      status: "native_reviewed" | "reviewed";
    }
  >
> = {
  en: {
    attendance_follow_up: {
      subject: "Supportive attendance check-in for {student}",
      body: "Hello {guardian}, we noticed {student} missed several school days recently. We want to support their learning and check if there is anything the school can help with. Please reply with a convenient time for a brief 10-minute call this week.",
      templateId: "TPL-ATT-EN-v2",
      status: "native_reviewed",
    },
    meeting_request: {
      subject: "Request for brief parent-teacher check-in ({student})",
      body: "Hello {guardian}, we would appreciate scheduling a short 15-minute meeting to discuss {student}'s progress in {classLabel} and align on support ahead of upcoming assessments. Please share two times that suit you.",
      templateId: "TPL-MTG-EN-v1",
      status: "native_reviewed",
    },
    academic_progress: {
      subject: "Positive progress update for {student}",
      body: "Hello {guardian}, {student} has shown steady improvement in {classLabel} lab and classwork this week. We wanted to share this encouraging update and thank you for your ongoing support at home.",
      templateId: "TPL-PRG-EN-v1",
      status: "native_reviewed",
    },
    health_follow_up: {
      subject: "Checking in on {student}'s wellbeing",
      body: "Hello {guardian}, we are checking in to see how {student} is feeling after their recent leave. When ready to return, our counselor and teachers will help arrange catch-up notes smoothly.",
      templateId: "TPL-HLT-EN-v1",
      status: "reviewed",
    },
    general_update: {
      subject: "Schedule reminder for {classLabel}",
      body: "Hello {guardian}, please note that {classLabel} will hold its science practical session at the regular morning period tomorrow. Dismissal and school transport timings remain unchanged.",
      templateId: "TPL-GEN-EN-v1",
      status: "native_reviewed",
    },
  },
  kn: {
    attendance_follow_up: {
      subject: "{student} ಹಾಜರಾತಿ ಕುರಿತು ಸ್ನೇಹಪೂರ್ವಕ ವಿಚಾರಣೆ",
      body: "ನಮಸ್ಕಾರ {guardian}, ಇತ್ತೀಚೆಗೆ {student} ಕೆಲವು ದಿನ ಶಾಲೆಗೆ ಗೈರುಹಾಜರಾಗಿದ್ದಾರೆ. ಮಗುವಿನ ಕಲಿಕೆಗೆ ಅಗತ್ಯ ಬೆಂಬಲ ನೀಡಲು ನಾವು ನಿಮ್ಮೊಂದಿಗೆ 10 ನಿಮಿಷ ಮಾತನಾಡಲು ಬಯಸುತ್ತೇವೆ. ಅನುಕೂಲವಾದ ಸಮಯ ತಿಳಿಸಿ.",
      templateId: "TPL-ATT-KN-v2",
      status: "native_reviewed",
    },
    meeting_request: {
      subject: "{student} ಪ್ರಗತಿ ಕುರಿತು ಭೇಟಿ ವಿನಂತಿ",
      body: "ನಮಸ್ಕಾರ {guardian}, {classLabel} ತರಗತಿಯಲ್ಲಿ {student} ಅವರ ಕಲಿಕೆಯ ಪ್ರಗತಿ ಕುರಿತು 15 ನಿಮಿಷ ಚರ್ಚಿಸಲು ಭೇಟಿಯ ಸಮಯ ನಿಗದಿಪಡಿಸಲು ವಿನಂತಿಸುತ್ತೇವೆ. ನಿಮಗೆ ಅನುಕೂಲವಾದ ಸಮಯ ತಿಳಿಸಿ.",
      templateId: "TPL-MTG-KN-v1",
      status: "reviewed",
    },
    academic_progress: {
      subject: "{student} ಕಲಿಕಾ ಪ್ರಗತಿಯ ಶುಭ ಸುದ್ದಿ",
      body: "ನಮಸ್ಕಾರ {guardian}, ಈ ವಾರ {classLabel} ತರಗತಿಯಲ್ಲಿ {student} ಉತ್ತಮ ಪ್ರಗತಿ ತೋರಿಸಿದ್ದಾರೆ. ನಿಮ್ಮ ನಿರಂತರ ಸಹಕಾರಕ್ಕೆ ಧನ್ಯವಾದಗಳು.",
      templateId: "TPL-PRG-KN-v1",
      status: "reviewed",
    },
    health_follow_up: {
      subject: "{student} ಆರೋಗ್ಯದ ಕುರಿತು ವಿಚಾರಣೆ",
      body: "ನಮಸ್ಕಾರ {guardian}, {student} ಈಗ ಚೇತರಿಸಿಕೊಳ್ಳುತ್ತಿದ್ದಾರೆ ಎಂದು ಭಾವಿಸುತ್ತೇವೆ. ಶಾಲೆಗೆ ಮರಳಿದ ನಂತರ ಪಾಠಗಳ ಟಿಪ್ಪಣಿಗಳನ್ನು ನೀಡಲು ಶಿಕ್ಷಕರು ಸಹಾಯ ಮಾಡುತ್ತಾರೆ.",
      templateId: "TPL-HLT-KN-v1",
      status: "reviewed",
    },
    general_update: {
      subject: "{classLabel} ವೇಳಾಪಟ್ಟಿ ಮಾಹಿತಿ",
      body: "ನಮಸ್ಕಾರ {guardian}, ನಾಳೆ {classLabel} ತರಗತಿಯ ಪ್ರಾಯೋಗಿಕ ಅವಧಿ ನಿಗದಿತ ಸಮಯದಲ್ಲೇ ನಡೆಯುತ್ತದೆ. ಶಾಲಾ ಬಸ್ ಸಮಯದಲ್ಲಿ ಯಾವುದೇ ಬದಲಾವಣೆ ಇಲ್ಲ.",
      templateId: "TPL-GEN-KN-v1",
      status: "native_reviewed",
    },
  },
  hi: {
    attendance_follow_up: {
      subject: "{student} की उपस्थिति के संबंध में सहयोगी संदेश",
      body: "नमस्ते {guardian}, हाल ही में {student} कुछ दिन विद्यालय में अनुपस्थित रहे हैं। उनकी पढ़ाई में सहयोग के लिए हम आपसे 10 मिनट बात करना चाहते हैं। कृपया सुविधाजनक समय बताएं।",
      templateId: "TPL-ATT-HI-v2",
      status: "native_reviewed",
    },
    meeting_request: {
      subject: "{student} की प्रगति हेतु संक्षिप्त बैठक अनुरोध",
      body: "नमस्ते {guardian}, {classLabel} में {student} की पढ़ाई पर चर्चा करने के लिए 15 मिनट की बैठक का अनुरोध है। कृपया इस सप्ताह अपने दो सुविधाजनक समय साझा करें।",
      templateId: "TPL-MTG-HI-v1",
      status: "reviewed",
    },
    academic_progress: {
      subject: "{student} की सकारात्मक प्रगति सूचना",
      body: "नमस्ते {guardian}, इस सप्ताह {classLabel} की कक्षा और प्रयोगशाला कार्य में {student} ने सराहनीय सुधार दिखाया है। आपके सहयोग के लिए धन्यवाद।",
      templateId: "TPL-PRG-HI-v1",
      status: "reviewed",
    },
    health_follow_up: {
      subject: "{student} के स्वास्थ्य की जानकारी हेतु",
      body: "नमस्ते {guardian}, आशा है कि {student} अब स्वस्थ हो रहे हैं। विद्यालय लौटने पर शिक्षक छूटे हुए पाठों के नोट्स में पूरी सहायता करेंगे।",
      templateId: "TPL-HLT-HI-v1",
      status: "reviewed",
    },
    general_update: {
      subject: "{classLabel} समय-सारणी सूचना",
      body: "नमस्ते {guardian}, कल {classLabel} का विज्ञान प्रैक्टिकल अपने नियमित समय पर होगा। विद्यालय की छुट्टी और बस का समय पहले जैसा ही रहेगा।",
      templateId: "TPL-GEN-HI-v1",
      status: "native_reviewed",
    },
  },
};

export function ParentCommsView({ onSubmitDraft }: ParentCommsViewProps) {
  const [studentId, setStudentId] = useState(SYNTHETIC_STUDENTS[0].id);
  const [language, setLanguage] = useState<LanguageCode>(
    SYNTHETIC_STUDENTS[0].preferredLanguage,
  );
  const [intent, setIntent] = useState<ParentMessagePayload["intent"]>(
    "attendance_follow_up",
  );
  const [channel, setChannel] = useState<"mock_sms" | "mock_email">("mock_sms");

  const student = useMemo(
    () =>
      SYNTHETIC_STUDENTS.find((s) => s.id === studentId) ??
      SYNTHETIC_STUDENTS[0],
    [studentId],
  );

  function buildTemplateText(
    lang: LanguageCode,
    nextIntent: ParentMessagePayload["intent"],
    stu: (typeof SYNTHETIC_STUDENTS)[number],
  ) {
    const tpl = TEMPLATES[lang][nextIntent];
    const replaceVars = (str: string) =>
      str
        .replaceAll("{student}", stu.name)
        .replaceAll("{guardian}", stu.guardianName)
        .replaceAll("{classLabel}", stu.classLabel);

    return {
      subject: replaceVars(tpl.subject),
      body: replaceVars(tpl.body),
      templateId: tpl.templateId,
      translationStatus: tpl.status,
    };
  }

  const initialText = buildTemplateText(
    SYNTHETIC_STUDENTS[0].preferredLanguage,
    "attendance_follow_up",
    SYNTHETIC_STUDENTS[0],
  );
  const [subject, setSubject] = useState(initialText.subject);
  const [body, setBody] = useState(initialText.body);
  const [templateId, setTemplateId] = useState(initialText.templateId);
  const [translationStatus, setTranslationStatus] = useState<
    "native_reviewed" | "reviewed"
  >(initialText.translationStatus);

  function applySelection(
    nextStuId: string,
    nextLang: LanguageCode,
    nextIntent: ParentMessagePayload["intent"],
  ) {
    const targetStu =
      SYNTHETIC_STUDENTS.find((s) => s.id === nextStuId) ??
      SYNTHETIC_STUDENTS[0];
    const built = buildTemplateText(nextLang, nextIntent, targetStu);
    setSubject(built.subject);
    setBody(built.body);
    setTemplateId(built.templateId);
    setTranslationStatus(built.translationStatus);
  }

  const redactedPreview = useMemo(() => {
    const redact = (text: string) =>
      text
        .replaceAll(student.name, "[STUDENT_NAME]")
        .replaceAll(student.guardianName, "[GUARDIAN_NAME]")
        .replaceAll(student.guardianPhone, "[GUARDIAN_PHONE]");
    return `Template ${templateId} (${language.toUpperCase()}) · Channel ${channel}\nSubject: ${redact(subject)}\nBody: ${redact(body)}`;
  }, [student, templateId, language, channel, subject, body]);

  const smsTooLong = channel === "mock_sms" && body.trim().length > 320;
  const canSubmit =
    subject.trim().length > 3 && body.trim().length > 10 && !smsTooLong;

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!canSubmit) return;
    const payload: ParentMessagePayload = {
      kind: "parent_message",
      student_ref: student.id,
      student_label: student.name,
      class_label: student.classLabel,
      guardian_label: student.guardianName,
      language,
      intent,
      subject: subject.trim(),
      body: body.trim(),
      template_id: templateId,
      translation_status: translationStatus,
      send_channel: channel,
      linked_suggestion_id: null,
    };
    onSubmitDraft(payload, redactedPreview);
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h2 className="font-display text-2xl font-semibold text-zinc-950 dark:text-zinc-50">
          Multilingual Parent Communication Studio
        </h2>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          Draft English, Kannada, or Hindi messages with automatic PII tokenization. Submissions always route to the Approval Inbox first.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
        <form
          onSubmit={handleSubmit}
          className="flex flex-col gap-5 rounded-2xl border border-zinc-200 bg-white p-6 dark:border-[#2F3D47] dark:bg-[#202B33] sm:p-7 lg:col-span-7"
        >
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="flex flex-col gap-1.5">
              <label
                htmlFor="comm-student"
                className="text-xs font-medium text-zinc-700 dark:text-zinc-300"
              >
                Synthetic student record
              </label>
              <select
                id="comm-student"
                value={studentId}
                onChange={(e) => {
                  const nextId = e.target.value;
                  const target =
                    SYNTHETIC_STUDENTS.find((s) => s.id === nextId) ??
                    SYNTHETIC_STUDENTS[0];
                  setStudentId(nextId);
                  setLanguage(target.preferredLanguage);
                  applySelection(nextId, target.preferredLanguage, intent);
                }}
                className="h-10 rounded-lg border border-zinc-200 bg-zinc-50 px-3 text-sm text-zinc-950 focus:border-blue-600 focus:outline-none dark:border-zinc-800 dark:bg-[#182026] dark:text-zinc-100"
              >
                {SYNTHETIC_STUDENTS.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} ({s.classLabel} · {formatLanguage(s.preferredLanguage)})
                  </option>
                ))}
              </select>
            </div>

            <div className="flex flex-col gap-1.5">
              <label
                htmlFor="comm-intent"
                className="text-xs font-medium text-zinc-700 dark:text-zinc-300"
              >
                Communication intent
              </label>
              <select
                id="comm-intent"
                value={intent}
                onChange={(e) => {
                  const nextIntent = e.target
                    .value as ParentMessagePayload["intent"];
                  setIntent(nextIntent);
                  applySelection(studentId, language, nextIntent);
                }}
                className="h-10 rounded-lg border border-zinc-200 bg-zinc-50 px-3 text-sm text-zinc-950 focus:border-blue-600 focus:outline-none dark:border-zinc-800 dark:bg-[#182026] dark:text-zinc-100"
              >
                <option value="attendance_follow_up">Attendance follow-up</option>
                <option value="meeting_request">Meeting request</option>
                <option value="academic_progress">Academic progress</option>
                <option value="health_follow_up">Health & wellbeing check-in</option>
                <option value="general_update">General schedule update</option>
              </select>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 bg-zinc-50 p-1 dark:border-zinc-800 dark:bg-[#182026]">
              {(["en", "kn", "hi"] as const).map((lang) => (
                <button
                  key={lang}
                  type="button"
                  onClick={() => {
                    setLanguage(lang);
                    applySelection(studentId, lang, intent);
                  }}
                  className={`rounded-md px-3 py-1.5 text-xs font-medium whitespace-nowrap shrink-0 transition-colors ${
                    language === lang
                      ? "bg-[#FBB03B] text-[#182026] font-semibold"
                      : "text-zinc-600 hover:text-zinc-950 dark:text-zinc-400 dark:hover:text-zinc-100"
                  }`}
                >
                  {formatLanguage(lang)}
                </button>
              ))}
            </div>

            <div className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 bg-zinc-50 p-1 dark:border-zinc-800 dark:bg-[#182026]">
              <button
                type="button"
                onClick={() => setChannel("mock_sms")}
                className={`rounded-md px-3 py-1.5 text-xs font-medium whitespace-nowrap shrink-0 transition-colors ${
                  channel === "mock_sms"
                    ? "bg-zinc-950 text-white dark:bg-zinc-100 dark:text-zinc-950"
                    : "text-zinc-600 hover:text-zinc-950 dark:text-zinc-400"
                }`}
              >
                Mock SMS (320 max)
              </button>
              <button
                type="button"
                onClick={() => setChannel("mock_email")}
                className={`rounded-md px-3 py-1.5 text-xs font-medium whitespace-nowrap shrink-0 transition-colors ${
                  channel === "mock_email"
                    ? "bg-zinc-950 text-white dark:bg-zinc-100 dark:text-zinc-950"
                    : "text-zinc-600 hover:text-zinc-950 dark:text-zinc-400"
                }`}
              >
                Mock Email
              </button>
            </div>
          </div>

          <div className="flex flex-col gap-1.5">
            <label
              htmlFor="comm-subject"
              className="text-xs font-medium text-zinc-700 dark:text-zinc-300"
            >
              Subject line
            </label>
            <input
              id="comm-subject"
              type="text"
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              maxLength={120}
              className="h-10 rounded-lg border border-zinc-200 bg-zinc-50 px-3 text-sm text-zinc-950 focus:border-blue-600 focus:outline-none dark:border-zinc-800 dark:bg-[#182026] dark:text-zinc-100"
            />
          </div>

          <div className="flex flex-col gap-1.5">
            <label
              htmlFor="comm-body"
              className="text-xs font-medium text-zinc-700 dark:text-zinc-300"
            >
              Message body
            </label>
            <textarea
              id="comm-body"
              rows={5}
              value={body}
              onChange={(e) => setBody(e.target.value)}
              className="rounded-lg border border-zinc-200 bg-zinc-50 p-3 text-sm leading-relaxed text-zinc-950 focus:border-blue-600 focus:outline-none dark:border-zinc-800 dark:bg-[#182026] dark:text-zinc-100"
            />
            <div className="flex items-center justify-between text-xs">
              <span
                className={
                  smsTooLong
                    ? "font-medium text-rose-700 dark:text-rose-400"
                    : "text-zinc-500 dark:text-zinc-400"
                }
              >
                {smsTooLong
                  ? "Shorten message to 320 characters or switch to Mock Email."
                  : `Template ${templateId} · ${translationStatus.replace("_", " ")}`}
              </span>
              <span className="font-mono tabular-nums text-zinc-500 dark:text-zinc-400">
                {body.trim().length}
                {channel === "mock_sms" ? "/320" : " chars"}
              </span>
            </div>
          </div>

          <div className="flex items-center justify-between border-t border-zinc-200 pt-4 dark:border-zinc-800">
            <p className="text-xs text-zinc-500 dark:text-zinc-400">
              Routes to Counselor approval queue
            </p>
            <button
              type="submit"
              disabled={!canSubmit}
              className="rounded-full bg-[#FBB03B] px-5 py-2 text-sm font-semibold text-[#182026] whitespace-nowrap shrink-0 transition-colors hover:bg-[#F59E0B] disabled:cursor-not-allowed disabled:opacity-50"
            >
              Submit to Approval Inbox
            </button>
          </div>
        </form>

        {/* Live PII Redaction Boundary Panel */}
        <aside className="flex flex-col gap-5 rounded-2xl border border-zinc-200 bg-white p-6 dark:border-[#2F3D47] dark:bg-[#202B33] sm:p-7 lg:col-span-5">
          <div className="flex items-center gap-2">
            <LockIcon className="h-4 w-4 text-[#0284C7] dark:text-[#38BDF8]" />
            <h3 className="font-display text-lg font-semibold text-zinc-950 dark:text-zinc-100">
              PII Redaction Boundary
            </h3>
          </div>

          <p className="text-xs leading-relaxed text-zinc-600 dark:text-zinc-400">
            Identifiers are deterministically tokenized before touching any drafting layer and restored strictly inside the authorized staff session.
          </p>

          <div className="divide-y divide-zinc-200 border-y border-zinc-200 text-xs dark:divide-zinc-800 dark:border-zinc-800">
            <div className="flex items-center justify-between py-3">
              <span className="text-zinc-500 dark:text-zinc-400">Student</span>
              <span className="font-mono text-zinc-900 dark:text-zinc-200">
                {student.name} → [STUDENT_NAME]
              </span>
            </div>
            <div className="flex items-center justify-between py-3">
              <span className="text-zinc-500 dark:text-zinc-400">Guardian</span>
              <span className="font-mono text-zinc-900 dark:text-zinc-200">
                {student.guardianName} → [GUARDIAN_NAME]
              </span>
            </div>
            <div className="flex items-center justify-between py-3">
              <span className="text-zinc-500 dark:text-zinc-400">Phone</span>
              <span className="font-mono tabular-nums text-zinc-900 dark:text-zinc-200">
                {student.guardianPhone} → [GUARDIAN_PHONE]
              </span>
            </div>
          </div>

          <div className="flex flex-col gap-1.5">
            <span className="text-xs font-medium text-zinc-700 dark:text-zinc-300">
              Tokenized payload visible to model layer
            </span>
            <pre className="whitespace-pre-wrap rounded-xl border border-zinc-200 bg-zinc-50 p-4 font-mono text-xs leading-relaxed text-zinc-700 dark:border-zinc-800 dark:bg-[#0B0D13] dark:text-zinc-300">
              {redactedPreview}
            </pre>
          </div>
        </aside>
      </div>
    </div>
  );
}
