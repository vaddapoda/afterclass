import { ApiStatus } from "@/components/api-status";

const plannedCapabilities = [
  {
    title: "Lecture Ingestion",
    description:
      "Upload or record lectures with timestamped Whisper / MLX Whisper transcription.",
  },
  {
    title: "Structured Notes",
    description:
      "Turn raw transcripts into organized summaries, concepts, and outlines.",
  },
  {
    title: "Voice Q&A",
    description:
      "Ask spoken questions grounded in your course knowledge base with citations.",
  },
  {
    title: "Quizzes & Flashcards",
    description:
      "Generate targeted practice questions and review cards from lecture material.",
  },
];

export default function Home() {
  return (
    <main className="mx-auto flex min-h-screen w-full max-w-4xl flex-col justify-center gap-10 px-6 py-16">
      <header className="space-y-4">
        <span className="inline-flex items-center rounded-full border border-zinc-200 bg-zinc-50 px-3 py-1 text-xs font-medium text-zinc-700 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300">
          Phase 1 · Foundation
        </span>
        <h1 className="text-4xl font-semibold tracking-tight text-zinc-950 sm:text-5xl dark:text-zinc-50">
          Afterclass
        </h1>
        <p className="max-w-2xl text-lg leading-relaxed text-zinc-600 dark:text-zinc-300">
          A voice-first AI learning companion that turns lectures and study
          materials into an interactive, searchable knowledge base.
        </p>
      </header>

      <ApiStatus />

      <section aria-labelledby="planned-heading" className="space-y-4">
        <h2
          id="planned-heading"
          className="text-xs font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400"
        >
          Planned Capabilities
        </h2>
        <div className="grid gap-4 sm:grid-cols-2">
          {plannedCapabilities.map((item) => (
            <div
              key={item.title}
              className="rounded-xl border border-zinc-200 bg-white p-5 dark:border-zinc-800 dark:bg-zinc-900/60"
            >
              <h3 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">
                {item.title}
              </h3>
              <p className="mt-1.5 text-sm leading-relaxed text-zinc-600 dark:text-zinc-400">
                {item.description}
              </p>
            </div>
          ))}
        </div>
      </section>
    </main>
  );
}
