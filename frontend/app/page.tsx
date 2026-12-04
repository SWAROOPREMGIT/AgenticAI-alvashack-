const workstreams = [
  {
    owner: "Naveen",
    title: "Backend and platform",
    detail:
      "Database, authentication, role-based access, approval workflow, audit log, REST APIs, and synthetic data.",
  },
  {
    owner: "Premswaroop",
    title: "AI and ML",
    detail:
      "LLM provider, PII redaction, substitution ranking, explanations, leak tests, and effort metrics.",
  },
  {
    owner: "Dhaatri",
    title: "Frontend and UX",
    detail:
      "Approval Inbox, daily digest, clash view, audit screen, accessibility, and pitch visuals.",
  },
  {
    owner: "Lahari",
    title: "Product and governance",
    detail:
      "Parent communication, query triage, attendance policy, privacy documentation, testing, and demo.",
  },
];

const capabilities = [
  "Approve, edit, or reject every suggestion",
  "Explain why each suggestion was made",
  "Redact PII before any model call",
  "Record every decision in an audit log",
];

export default function Home() {
  return (
    <main className="mx-auto flex min-h-screen max-w-5xl flex-col gap-12 px-6 py-16">
      <header className="flex flex-col gap-4">
        <p className="text-sm font-semibold tracking-wide text-teal-700 uppercase">
          Initial scaffold
        </p>
        <h1 className="max-w-3xl text-4xl font-semibold tracking-tight text-slate-900 sm:text-5xl">
          Smart School Management and Intervention Assistant
        </h1>
        <p className="max-w-2xl text-lg leading-8 text-slate-600">
          School Ops Copilot detects operational issues, drafts a clear proposal,
          and waits for a staff decision. Every action stays traceable to a
          human.
        </p>
      </header>

      <section aria-labelledby="capabilities-heading">
        <h2
          id="capabilities-heading"
          className="text-sm font-semibold tracking-wide text-slate-500 uppercase"
        >
          Core guarantees
        </h2>
        <ul className="mt-4 grid gap-3 sm:grid-cols-2">
          {capabilities.map((capability) => (
            <li
              key={capability}
              className="rounded-lg border border-slate-200 bg-white px-4 py-3 text-sm text-slate-700 shadow-sm"
            >
              {capability}
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="workstreams-heading">
        <h2
          id="workstreams-heading"
          className="text-sm font-semibold tracking-wide text-slate-500 uppercase"
        >
          Four workstreams
        </h2>
        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          {workstreams.map((workstream) => (
            <article
              key={workstream.owner}
              className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
            >
              <p className="text-xs font-semibold tracking-wide text-teal-700 uppercase">
                {workstream.owner}
              </p>
              <h3 className="mt-1 text-lg font-semibold text-slate-900">
                {workstream.title}
              </h3>
              <p className="mt-2 text-sm leading-6 text-slate-600">
                {workstream.detail}
              </p>
            </article>
          ))}
        </div>
      </section>

      <footer className="border-t border-slate-200 pt-6 text-sm text-slate-500">
        <p>
          Feature work is developed on separate task branches. The API contract,
          architecture, privacy baseline, and task split live in the repository
          documentation.
        </p>
      </footer>
    </main>
  );
}
