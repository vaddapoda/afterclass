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
      className="flex flex-col border-y border-[#ded9d0]"
    >
      <div className="flex items-center justify-between border-b border-[#ded9d0] py-4">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[#a75a3b]">
            Lecture library
          </p>
          <p className="mt-1 text-xs text-[#777166]">
            {lectures.length} {lectures.length === 1 ? "recording" : "recordings"}
          </p>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          className="border border-[#d9d3c8] px-2.5 py-1.5 text-xs font-medium text-[#514c44] transition-colors hover:border-[#a75a3b] hover:text-[#8f432d]"
        >
          Refresh
        </button>
      </div>

      {loading && lectures.length === 0 && (
        <div className="py-6 text-sm text-[#777166]">
          Loading lectures…
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="my-4 border border-[#d7a28b] bg-[#fff5ee] px-3.5 py-2.5 text-xs text-[#7f351f]"
        >
          {error}
        </div>
      )}

      {!loading && !error && lectures.length === 0 && (
        <div className="py-8 text-center">
          <p className="text-sm font-medium text-[#514c44]">
            No lectures yet
          </p>
          <p className="mt-1 text-xs text-[#777166]">
            Upload an audio recording above to get started.
          </p>
        </div>
      )}

      {lectures.length > 0 && (
        <ul className="divide-y divide-[#ded9d0]">
          {lectures.map((lecture) => {
            const isSelected = lecture.id === selectedId;
            const isConfirming = confirmDeleteId === lecture.id;
            const isDeleting = deletingId === lecture.id;
            const canDelete = lecture.status !== "processing";

            return (
              <li
                key={lecture.id}
                className={`py-4 transition-colors ${
                  isSelected
                    ? "bg-[#eee7dc] px-3"
                    : "hover:bg-[#fbfaf7]"
                }`}
              >
                <div className="flex items-start justify-between gap-3">
                  <button
                    type="button"
                    onClick={() => onSelect(lecture.id)}
                    className="min-w-0 flex-1 text-left"
                  >
                    <p className="truncate text-sm font-medium text-[#24211d]">
                      {lecture.original_filename}
                    </p>
                    <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-[#777166]">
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
                      <span className="text-xs text-[#777166]">
                        Delete file &amp; transcript?
                      </span>
                      <button
                        type="button"
                        disabled={isDeleting}
                        onClick={() => setConfirmDeleteId(null)}
                        className="border border-[#d9d3c8] px-2 py-1 text-xs font-medium text-[#625d54] hover:border-[#a75a3b]"
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        disabled={isDeleting}
                        onClick={() => void handleConfirmDelete(lecture.id)}
                        className="bg-[#9b482f] px-2 py-1 text-xs font-medium text-white hover:bg-[#7f351f] disabled:opacity-60"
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
                      className="text-xs text-[#938b80] transition-colors hover:text-[#9b482f] disabled:cursor-not-allowed disabled:opacity-40"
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
