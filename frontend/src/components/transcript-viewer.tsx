"use client";

import { useEffect, useState } from "react";
import {
  ApiError,
  getTranscript,
  type Lecture,
  type TranscriptResponse,
} from "@/lib/api";
import { formatFileSize, formatTimestamp } from "@/lib/format";
import { StatusBadge } from "@/components/status-badge";

interface TranscriptViewerProps {
  lecture: Lecture | null;
  actionPending: boolean;
  actionError: string | null;
  onStartTranscription: (lectureId: string) => void;
}

export function TranscriptViewer({
  lecture,
  actionPending,
  actionError,
  onStartTranscription,
}: TranscriptViewerProps) {
  const [fetchState, setFetchState] = useState<{
    key: string;
    transcript: TranscriptResponse | null;
    error: string | null;
  } | null>(null);
  const [copied, setCopied] = useState(false);

  const lectureId = lecture?.id ?? null;
  const lectureStatus = lecture?.status ?? null;
  const completedAt = lecture?.transcription_completed_at ?? null;
  const requestKey =
    lectureId && lectureStatus === "completed"
      ? `${lectureId}:${completedAt ?? ""}`
      : null;

  useEffect(() => {
    if (!requestKey || !lectureId) {
      return;
    }

    const controller = new AbortController();
    async function load() {
      try {
        const data = await getTranscript(lectureId!, controller.signal);
        if (!controller.signal.aborted) {
          setFetchState({ key: requestKey!, transcript: data, error: null });
        }
      } catch (err) {
        if (controller.signal.aborted) return;
        const message =
          err instanceof ApiError || err instanceof Error
            ? err.message
            : "Failed to load transcript.";
        setFetchState({ key: requestKey!, transcript: null, error: message });
      }
    }

    void load();
    return () => controller.abort();
  }, [lectureId, requestKey]);

  const activeResult =
    requestKey && fetchState?.key === requestKey ? fetchState : null;
  const loading = Boolean(requestKey && activeResult === null);
  const transcript = activeResult?.transcript ?? null;
  const error = activeResult?.error ?? null;

  const handleCopy = async () => {
    if (!transcript) return;
    try {
      await navigator.clipboard.writeText(transcript.full_text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard API may be unavailable on non-HTTPS contexts.
    }
  };

  if (!lecture) {
    return (
      <section
        aria-label="Transcript viewer"
        className="flex min-h-[320px] flex-col items-center justify-center rounded-2xl border border-zinc-200 bg-white p-10 text-center shadow-sm dark:border-zinc-800 dark:bg-zinc-900"
      >
        <p className="text-sm font-medium text-zinc-700 dark:text-zinc-300">
          Select a lecture to view its transcript
        </p>
        <p className="mt-1 text-xs text-zinc-500 dark:text-zinc-400">
          Choose a recording from the list or upload a new audio file.
        </p>
      </section>
    );
  }

  const isBusy = lecture.status === "queued" || lecture.status === "processing";

  return (
    <section
      aria-label="Transcript viewer"
      className="flex min-h-[320px] flex-col rounded-2xl border border-zinc-200 bg-white shadow-sm dark:border-zinc-800 dark:bg-zinc-900"
    >
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-zinc-200 px-6 py-4 dark:border-zinc-800">
        <div className="min-w-0 flex-1 space-y-1">
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="truncate text-base font-semibold text-zinc-900 dark:text-zinc-100">
              {lecture.original_filename}
            </h2>
            <StatusBadge status={lecture.status} />
          </div>
          <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-zinc-500 dark:text-zinc-400">
            <span className="uppercase">{lecture.extension}</span>
            <span aria-hidden="true">·</span>
            <span>{formatFileSize(lecture.file_size_bytes)}</span>
            {lecture.duration_seconds !== null && (
              <>
                <span aria-hidden="true">·</span>
                <span className="font-mono">
                  {formatTimestamp(lecture.duration_seconds)}
                </span>
              </>
            )}
            {lecture.language && (
              <>
                <span aria-hidden="true">·</span>
                <span className="uppercase">{lecture.language}</span>
              </>
            )}
            {lecture.transcription_model && (
              <>
                <span aria-hidden="true">·</span>
                <span className="font-mono">{lecture.transcription_model}</span>
              </>
            )}
          </p>
        </div>

        <div className="flex items-center gap-2">
          {lecture.status === "completed" && transcript && (
            <button
              type="button"
              onClick={() => void handleCopy()}
              className="rounded-lg border border-zinc-200 px-3 py-1.5 text-xs font-medium text-zinc-700 transition-colors hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-300 dark:hover:bg-zinc-800"
            >
              {copied ? "Copied" : "Copy text"}
            </button>
          )}

          {!isBusy && (
            <button
              type="button"
              disabled={actionPending}
              onClick={() => onStartTranscription(lecture.id)}
              className="rounded-lg bg-zinc-900 px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-zinc-700 disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-300"
            >
              {actionPending
                ? "Queuing…"
                : lecture.status === "failed"
                  ? "Retry transcription"
                  : lecture.status === "completed"
                    ? "Re-transcribe"
                    : "Start transcription"}
            </button>
          )}
        </div>
      </div>

      {actionError && (
        <div
          role="alert"
          className="mx-6 mt-4 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700 dark:border-red-900/70 dark:bg-red-950/50 dark:text-red-300"
        >
          {actionError}
        </div>
      )}

      <div className="flex-1 p-6">
        {lecture.status === "uploaded" && (
          <div className="rounded-xl border border-zinc-200 bg-zinc-50 p-6 text-center dark:border-zinc-800 dark:bg-zinc-950/40">
            <p className="text-sm font-medium text-zinc-800 dark:text-zinc-200">
              Ready to transcribe
            </p>
            <p className="mt-1 text-xs text-zinc-500 dark:text-zinc-400">
              Click <span className="font-medium">Start transcription</span> to queue
              local MLX Whisper processing on Apple Silicon.
            </p>
          </div>
        )}

        {(lecture.status === "queued" || lecture.status === "processing") && (
          <div className="rounded-xl border border-amber-200/70 bg-amber-50/60 p-6 text-center dark:border-amber-900/60 dark:bg-amber-950/30">
            <p className="text-sm font-medium text-amber-900 dark:text-amber-200">
              {lecture.status === "queued"
                ? "Queued for local transcription…"
                : "Transcribing audio with MLX Whisper…"}
            </p>
            <p className="mt-1 text-xs text-amber-700 dark:text-amber-400">
              This page checks for updates automatically. You can keep uploading or
              browsing other lectures while it runs.
            </p>
          </div>
        )}

        {lecture.status === "failed" && (
          <div
            role="alert"
            className="rounded-xl border border-red-200 bg-red-50/80 p-5 dark:border-red-900/70 dark:bg-red-950/40"
          >
            <p className="text-sm font-semibold text-red-800 dark:text-red-200">
              Transcription failed
            </p>
            <p className="mt-1.5 text-xs leading-relaxed text-red-700 dark:text-red-300">
              {lecture.error_message ||
                "An error occurred while transcribing this lecture."}
            </p>
          </div>
        )}

        {lecture.status === "completed" && loading && (
          <p className="text-sm text-zinc-500 dark:text-zinc-400">
            Loading transcript…
          </p>
        )}

        {lecture.status === "completed" && error && (
          <p
            role="alert"
            className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700 dark:border-red-900/70 dark:bg-red-950/50 dark:text-red-300"
          >
            {error}
          </p>
        )}

        {lecture.status === "completed" &&
          !loading &&
          !error &&
          transcript &&
          (transcript.segments.length === 0 ? (
            <p className="text-sm text-zinc-500 dark:text-zinc-400">
              No speech segments were detected in this recording.
            </p>
          ) : (
            <ol className="space-y-3">
              {transcript.segments.map((segment) => (
                <li
                  key={segment.id}
                  className="grid grid-cols-[auto_1fr] items-baseline gap-4 rounded-lg px-2 py-1.5 hover:bg-zinc-50 dark:hover:bg-zinc-800/40"
                >
                  <span className="font-mono text-xs tabular-nums text-zinc-400 dark:text-zinc-500">
                    {formatTimestamp(segment.start_time)}
                  </span>
                  <div className="space-y-0.5">
                    {segment.speaker && (
                      <span className="text-xs font-semibold text-zinc-500 dark:text-zinc-400">
                        {segment.speaker}
                      </span>
                    )}
                    <p className="text-sm leading-relaxed text-zinc-800 dark:text-zinc-200">
                      {segment.text}
                    </p>
                  </div>
                </li>
              ))}
            </ol>
          ))}
      </div>
    </section>
  );
}
