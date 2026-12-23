"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ApiError,
  deleteLecture,
  type Lecture,
  listLectures,
  startTranscription,
} from "@/lib/api";
import { AudioUpload } from "@/components/audio-upload";
import { LectureList } from "@/components/lecture-list";
import { TranscriptViewer } from "@/components/transcript-viewer";

const POLL_INTERVAL_MS = 2500;

export function LecturesWorkspace() {
  const [lectures, setLectures] = useState<Lecture[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [listError, setListError] = useState<string | null>(null);
  const [actionPending, setActionPending] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const loadLectures = useCallback(async (signal?: AbortSignal) => {
    try {
      const response = await listLectures(signal);
      if (signal?.aborted) return;
      setLectures(response.lectures);
      setListError(null);
      setSelectedId((current) => {
        if (current && response.lectures.some((item) => item.id === current)) {
          return current;
        }
        return response.lectures[0]?.id ?? null;
      });
    } catch (err) {
      if (signal?.aborted) return;
      const message =
        err instanceof ApiError || err instanceof Error
          ? err.message
          : "Unable to load lectures. Is the FastAPI backend running?";
      setListError(message);
    } finally {
      if (!signal?.aborted) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();

    async function fetchInitial() {
      try {
        const response = await listLectures(controller.signal);
        if (controller.signal.aborted) return;
        setLectures(response.lectures);
        setListError(null);
        setSelectedId((current) => {
          if (current && response.lectures.some((item) => item.id === current)) {
            return current;
          }
          return response.lectures[0]?.id ?? null;
        });
      } catch (err) {
        if (controller.signal.aborted) return;
        const message =
          err instanceof ApiError || err instanceof Error
            ? err.message
            : "Unable to load lectures. Is the FastAPI backend running?";
        setListError(message);
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    void fetchInitial();
    return () => controller.abort();
  }, []);

  const hasActiveJobs = useMemo(
    () =>
      lectures.some(
        (item) => item.status === "queued" || item.status === "processing",
      ),
    [lectures],
  );

  // Poll automatically only while at least one job is queued or transcribing.
  useEffect(() => {
    if (!hasActiveJobs) return;
    const timer = window.setInterval(() => {
      void loadLectures();
    }, POLL_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [hasActiveJobs, loadLectures]);

  const selectedLecture = useMemo(
    () => lectures.find((item) => item.id === selectedId) ?? null,
    [lectures, selectedId],
  );

  const handleUploaded = useCallback((lecture: Lecture) => {
    setLectures((prev) => [lecture, ...prev.filter((item) => item.id !== lecture.id)]);
    setSelectedId(lecture.id);
    setListError(null);
    setActionError(null);
  }, []);

  const handleStartTranscription = useCallback(async (lectureId: string) => {
    setActionPending(true);
    setActionError(null);
    try {
      const response = await startTranscription(lectureId);
      setLectures((prev) =>
        prev.map((item) => (item.id === lectureId ? response.lecture : item)),
      );
    } catch (err) {
      const message =
        err instanceof ApiError || err instanceof Error
          ? err.message
          : "Failed to start transcription.";
      setActionError(message);
    } finally {
      setActionPending(false);
    }
  }, []);

  const handleDelete = useCallback(async (lectureId: string) => {
    setActionError(null);
    try {
      await deleteLecture(lectureId);
      setLectures((prev) => {
        const next = prev.filter((item) => item.id !== lectureId);
        setSelectedId((current) => (current === lectureId ? next[0]?.id ?? null : current));
        return next;
      });
    } catch (err) {
      const message =
        err instanceof ApiError || err instanceof Error
          ? err.message
          : "Failed to delete lecture.";
      setListError(message);
    }
  }, []);

  return (
    <div className="space-y-6">
      <AudioUpload onUploaded={handleUploaded} />

      <div className="grid gap-6 lg:grid-cols-[340px_1fr]">
        <LectureList
          lectures={lectures}
          selectedId={selectedId}
          loading={loading}
          error={listError}
          onSelect={(id) => {
            setSelectedId(id);
            setActionError(null);
          }}
          onDelete={handleDelete}
          onRefresh={() => void loadLectures()}
        />

        <TranscriptViewer
          lecture={selectedLecture}
          actionPending={actionPending}
          actionError={actionError}
          onStartTranscription={(id) => void handleStartTranscription(id)}
        />
      </div>
    </div>
  );
}
