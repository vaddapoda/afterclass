"use client";

import { useState } from "react";
import type { Lecture } from "@/lib/api";
import { formatDate, formatFileSize, formatTimestamp } from "@/lib/format";
import { StatusBadge } from "@/components/status-badge";

interface LectureListProps {
  lectures: Lecture[];
  selectedId: string | null;
  loading: boolean;
  error: string | null;
  onSelect: (id: string) => void;
  onDelete: (id: string) => Promise<void>;
  onRefresh: () => void;
}

export function LectureList({
  lectures,
  selectedId,
  loading,
  error,
  onSelect,
  onDelete,
  onRefresh,
}: LectureListProps) {
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const handleConfirmDelete = async (id: string) => {
    setDeletingId(id);
    try {
      await onDelete(id);
    } finally {
      setDeletingId(null);
      setConfirmDeleteId(null);
    }
  };

  return (
    <section
      aria-label="Uploaded lectures"
      className="flex flex-col rounded-2xl border border-zinc-200 bg-white shadow-sm dark:border-zinc-800 dark:bg-zinc-900"
    >
      <div className="flex items-center justify-between border-b border-zinc-200 px-5 py-4 dark:border-zinc-800">
        <div>
          <h2 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">
            Lectures
          </h2>
          <p className="text-xs text-zinc-500 dark:text-zinc-400">
            {lectures.length} {lectures.length === 1 ? "recording" : "recordings"}
          </p>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          className="rounded-lg border border-zinc-200 px-2.5 py-1 text-xs font-medium text-zinc-700 transition-colors hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-300 dark:hover:bg-zinc-800"
        >
          Refresh
        </button>
      </div>

      {loading && lectures.length === 0 && (
        <div className="p-6 text-sm text-zinc-500 dark:text-zinc-400">
          Loading lectures…
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="m-4 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700 dark:border-red-900/70 dark:bg-red-950/50 dark:text-red-300"
        >
          {error}
        </div>
      )}

      {!loading && !error && lectures.length === 0 && (
        <div className="p-8 text-center">
          <p className="text-sm font-medium text-zinc-700 dark:text-zinc-300">
            No lectures yet
          </p>
          <p className="mt-1 text-xs text-zinc-500 dark:text-zinc-400">
            Upload an audio recording above to get started.
          </p>
        </div>
      )}

      {lectures.length > 0 && (
        <ul className="divide-y divide-zinc-200 dark:divide-zinc-800">
          {lectures.map((lecture) => {
            const isSelected = lecture.id === selectedId;
            const isConfirming = confirmDeleteId === lecture.id;
            const isDeleting = deletingId === lecture.id;
            const canDelete = lecture.status !== "processing";

            return (
              <li
                key={lecture.id}
                className={`px-5 py-4 transition-colors ${
                  isSelected
                    ? "bg-zinc-50 dark:bg-zinc-800/60"
                    : "hover:bg-zinc-50/70 dark:hover:bg-zinc-800/30"
                }`}
              >
                <div className="flex items-start justify-between gap-3">
                  <button
                    type="button"
                    onClick={() => onSelect(lecture.id)}
                    className="min-w-0 flex-1 text-left"
                  >
                    <p className="truncate text-sm font-medium text-zinc-900 dark:text-zinc-100">
                      {lecture.original_filename}
                    </p>
                    <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-zinc-500 dark:text-zinc-400">
                      <span>{formatDate(lecture.created_at)}</span>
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
                    </p>
                  </button>

                  <StatusBadge status={lecture.status} />
                </div>

                <div className="mt-2.5 flex items-center justify-end gap-2">
                  {isConfirming ? (
                    <>
                      <span className="text-xs text-zinc-500 dark:text-zinc-400">
                        Delete file &amp; transcript?
                      </span>
                      <button
                        type="button"
                        disabled={isDeleting}
                        onClick={() => setConfirmDeleteId(null)}
                        className="rounded-md border border-zinc-200 px-2 py-1 text-xs font-medium text-zinc-600 hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-300 dark:hover:bg-zinc-800"
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        disabled={isDeleting}
                        onClick={() => void handleConfirmDelete(lecture.id)}
                        className="rounded-md bg-red-600 px-2 py-1 text-xs font-medium text-white hover:bg-red-700 disabled:opacity-60"
                      >
                        {isDeleting ? "Deleting…" : "Confirm"}
                      </button>
                    </>
                  ) : (
                    <button
                      type="button"
                      disabled={!canDelete}
                      title={
                        canDelete
                          ? "Delete lecture"
                          : "Cannot delete while transcription is running"
                      }
                      onClick={() => setConfirmDeleteId(lecture.id)}
                      className="text-xs text-zinc-400 transition-colors hover:text-red-600 disabled:cursor-not-allowed disabled:opacity-40 dark:hover:text-red-400"
                    >
                      Delete
                    </button>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
