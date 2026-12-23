"use client";

import type { LectureStatus } from "@/lib/api";

const STATUS_STYLES: Record<LectureStatus, { label: string; classes: string }> = {
  uploaded: {
    label: "Uploaded",
    classes:
      "border-[#d9d3c8] bg-[#f2eee6] text-[#625d54]",
  },
  queued: {
    label: "Queued",
    classes:
      "border-[#d8b59a] bg-[#f8eee5] text-[#8f432d]",
  },
  processing: {
    label: "Transcribing",
    classes:
      "border-[#d8b59a] bg-[#f8eee5] text-[#8f432d]",
  },
  completed: {
    label: "Completed",
    classes:
      "border-[#b7cdb9] bg-[#edf4ed] text-[#426448]",
  },
  failed: {
    label: "Failed",
    classes:
      "border-[#d7a28b] bg-[#fff0e9] text-[#8f432d]",
  },
};

export function StatusBadge({ status }: { status: LectureStatus }) {
  const style = STATUS_STYLES[status];
  return (
    <span
      className={`inline-flex items-center gap-1.5 border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-[0.11em] ${style.classes}`}
    >
      {status === "processing" && (
        <span
          className="h-1.5 w-1.5 animate-pulse bg-[#a75a3b]"
          aria-hidden="true"
        />
      )}
      {style.label}
    </span>
  );
}
