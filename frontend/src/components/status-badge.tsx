"use client";

import type { LectureStatus } from "@/lib/api";

const STATUS_STYLES: Record<LectureStatus, { label: string; classes: string }> = {
  uploaded: {
    label: "Uploaded",
    classes:
      "border-zinc-200 bg-zinc-100 text-zinc-700 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-300",
  },
  queued: {
    label: "Queued",
    classes:
      "border-sky-200 bg-sky-50 text-sky-700 dark:border-sky-900 dark:bg-sky-950/60 dark:text-sky-300",
  },
  processing: {
    label: "Transcribing",
    classes:
      "border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-900 dark:bg-amber-950/60 dark:text-amber-300",
  },
  completed: {
    label: "Completed",
    classes:
      "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-300",
  },
  failed: {
    label: "Failed",
    classes:
      "border-red-200 bg-red-50 text-red-700 dark:border-red-900 dark:bg-red-950/60 dark:text-red-300",
  },
};

export function StatusBadge({ status }: { status: LectureStatus }) {
  const style = STATUS_STYLES[status];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${style.classes}`}
    >
      {status === "processing" && (
        <span
          className="h-1.5 w-1.5 animate-pulse rounded-full bg-amber-500"
          aria-hidden="true"
        />
      )}
      {style.label}
    </span>
  );
}
