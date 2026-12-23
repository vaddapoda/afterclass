import { ApiStatus } from "@/components/api-status";
import { LecturesWorkspace } from "@/components/lectures-workspace";

export default function Home() {
  return (
    <main className="mx-auto flex min-h-screen w-full max-w-6xl flex-col gap-8 px-6 py-10">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="space-y-2">
          <span className="inline-flex items-center rounded-full border border-zinc-200 bg-zinc-50 px-3 py-1 text-xs font-medium text-zinc-700 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300">
            Phase 2 · Lecture Ingestion &amp; Transcription
          </span>
          <h1 className="text-3xl font-semibold tracking-tight text-zinc-950 sm:text-4xl dark:text-zinc-50">
            Afterclass
          </h1>
          <p className="max-w-2xl text-sm leading-relaxed text-zinc-600 dark:text-zinc-300">
            Upload lecture recordings, transcribe them locally on Apple Silicon
            with MLX Whisper, and review timestamped transcripts.
          </p>
        </div>
      </header>

      <LecturesWorkspace />

      <ApiStatus />
    </main>
  );
}
