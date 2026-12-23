"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  deleteLecture,
  type Lecture,
  listLectures,
  startTranscription,
} from "@/lib/api";
import { AnalysisPanel, type StudyView } from "@/components/analysis-panel";
import { AudioUpload } from "@/components/audio-upload";
import { LectureList } from "@/components/lecture-list";
import { StatusBadge } from "@/components/status-badge";
import { TranscriptViewer } from "@/components/transcript-viewer";

const POLL_INTERVAL_MS = 2500;
const STUDY_VIEWS: { id: StudyView; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "transcript", label: "Transcript" },
  { id: "notes", label: "Notes & topics" },
  { id: "knowledge", label: "Knowledge" },
  { id: "exam", label: "Exam focus" },
];

function updateWorkspaceUrl(lectureId: string | null, view: StudyView) {
  const url = new URL(window.location.href);
  if (lectureId) url.searchParams.set("lecture", lectureId);
  else url.searchParams.delete("lecture");
  url.searchParams.set("view", view);
  window.history.replaceState({}, "", url);
}

function viewFromUrl(): StudyView {
  const value = new URLSearchParams(window.location.search).get("view");
  return STUDY_VIEWS.some((item) => item.id === value) ? (value as StudyView) : "overview";
}

export function LecturesWorkspace() {
  const [lectures, setLectures] = useState<Lecture[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [activeView, setActiveView] = useState<StudyView>(() =>
    typeof window === "undefined" ? "overview" : viewFromUrl(),
  );
  const [focusSegmentId, setFocusSegmentId] = useState<string | null>(null);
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
      const fromUrl = new URLSearchParams(window.location.search).get("lecture");
      setSelectedId((current) => {
        return response.lectures.some((item) => item.id === fromUrl)
          ? fromUrl
          : response.lectures.some((item) => item.id === current)
            ? current
            : response.lectures[0]?.id ?? null;
      });
    } catch (error) {
      if (signal?.aborted) return;
      setListError(
        error instanceof Error
          ? error.message
          : "Unable to load lectures. Is the FastAPI backend running?",
      );
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => void loadLectures(controller.signal), 0);
    const handlePopState = () => {
      const params = new URLSearchParams(window.location.search);
      setSelectedId(params.get("lecture"));
      setActiveView(viewFromUrl());
      setFocusSegmentId(null);
    };
    window.addEventListener("popstate", handlePopState);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
      window.removeEventListener("popstate", handlePopState);
    };
  }, [loadLectures]);

  useEffect(() => {
    if (loading) return;
    updateWorkspaceUrl(selectedId, activeView);
  }, [activeView, loading, selectedId]);

  const hasActiveJobs = useMemo(
    () => lectures.some((item) => item.status === "queued" || item.status === "processing"),
    [lectures],
  );
  useEffect(() => {
    if (!hasActiveJobs) return;
    const timer = window.setInterval(() => void loadLectures(), POLL_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [hasActiveJobs, loadLectures]);

  const selectedLecture = useMemo(
    () => lectures.find((item) => item.id === selectedId) ?? null,
    [lectures, selectedId],
  );
  const completedCount = lectures.filter((item) => item.status === "completed").length;

  const selectLecture = (lectureId: string) => {
    setSelectedId(lectureId);
    setFocusSegmentId(null);
    setActionError(null);
  };

  const selectView = (view: StudyView) => {
    setActiveView(view);
    if (view !== "transcript") setFocusSegmentId(null);
  };

  const handleUploaded = useCallback((lecture: Lecture) => {
    setLectures((current) => [lecture, ...current.filter((item) => item.id !== lecture.id)]);
    setSelectedId(lecture.id);
    setActiveView("overview");
    setFocusSegmentId(null);
    setListError(null);
    setActionError(null);
  }, []);

  const handleStartTranscription = useCallback(async (lectureId: string) => {
    setActionPending(true);
    setActionError(null);
    try {
      const response = await startTranscription(lectureId);
      setLectures((current) =>
        current.map((item) => (item.id === lectureId ? response.lecture : item)),
      );
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "Failed to start transcription.");
    } finally {
      setActionPending(false);
    }
  }, []);

  const handleDelete = useCallback(async (lectureId: string) => {
    setActionError(null);
    try {
      await deleteLecture(lectureId);
      setLectures((current) => {
        const next = current.filter((item) => item.id !== lectureId);
        setSelectedId((selected) => {
          return selected === lectureId ? next[0]?.id ?? null : selected;
        });
        return next;
      });
    } catch (error) {
      setListError(error instanceof Error ? error.message : "Failed to delete lecture.");
    }
  }, []);

  const jumpToSegment = (segmentId: string) => {
    setFocusSegmentId(segmentId);
    selectView("transcript");
  };

  return (
    <div className="space-y-14 pb-16">
      <section id="library" className="scroll-mt-8 grid gap-10 border-b border-[#ded9d0] pb-12 lg:grid-cols-[minmax(0,1fr)_18rem]">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[#a75a3b]">Your library</p>
          <h2 className="mt-2 max-w-xl font-serif text-4xl tracking-[-0.05em] text-[#24211d] sm:text-5xl">Turn a recording into a place to return to.</h2>
          <p className="mt-5 max-w-2xl text-base leading-7 text-[#625d54]">Upload a lecture, keep the original words and timestamps intact, then build study material directly from what was said.</p>
        </div>
        <dl className="grid grid-cols-2 gap-x-6 self-end border-l border-[#ded9d0] pl-6 text-[#4b463f]">
          <div><dt className="text-[10px] font-semibold uppercase tracking-[0.14em] text-[#8c8377]">Lectures</dt><dd className="mt-1 font-serif text-3xl">{lectures.length}</dd></div>
          <div><dt className="text-[10px] font-semibold uppercase tracking-[0.14em] text-[#8c8377]">Ready to study</dt><dd className="mt-1 font-serif text-3xl">{completedCount}</dd></div>
        </dl>
      </section>

      <section id="upload" className="scroll-mt-8"><AudioUpload onUploaded={handleUploaded} /></section>

      <section className="grid gap-10 xl:grid-cols-[19rem_minmax(0,1fr)]">
        <LectureList lectures={lectures} selectedId={selectedId} loading={loading} error={listError} onSelect={selectLecture} onDelete={handleDelete} onRefresh={() => void loadLectures()} />
        <div className="min-w-0">
          {selectedLecture ? <StudyHeader lecture={selectedLecture} activeView={activeView} onSelectView={selectView} /> : <EmptyWorkspace />}
          {selectedLecture && activeView === "transcript" && <TranscriptViewer lecture={selectedLecture} actionPending={actionPending} actionError={actionError} focusSegmentId={focusSegmentId} onStartTranscription={(id) => void handleStartTranscription(id)} />}
          {selectedLecture && activeView !== "transcript" && <AnalysisPanel lecture={selectedLecture} activeView={activeView} onJumpToSegment={jumpToSegment} onViewTranscript={() => selectView("transcript")} />}
        </div>
      </section>
    </div>
  );
}

function StudyHeader({ lecture, activeView, onSelectView }: { lecture: Lecture; activeView: StudyView; onSelectView: (view: StudyView) => void }) {
  return <div className="mb-8 border-b border-[#ded9d0]"><div className="flex flex-wrap items-start justify-between gap-4 pb-5"><div className="min-w-0"><div className="flex flex-wrap items-center gap-3"><p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[#a75a3b]">Study workspace</p><StatusBadge status={lecture.status} /></div><h2 className="mt-2 truncate font-serif text-3xl tracking-[-0.04em] text-[#24211d]">{lecture.original_filename}</h2></div></div><nav className="-mb-px flex gap-5 overflow-x-auto" aria-label="Lecture sections">{STUDY_VIEWS.map((item) => <button key={item.id} type="button" onClick={() => onSelectView(item.id)} className={`shrink-0 border-b-2 px-0 pb-3 text-xs font-semibold uppercase tracking-[0.11em] transition-colors ${activeView === item.id ? "border-[#a75a3b] text-[#8f432d]" : "border-transparent text-[#777166] hover:text-[#37332d]"}`}>{item.label}</button>)}</nav></div>;
}

function EmptyWorkspace() {
  return <section className="border-y border-[#ded9d0] py-16"><p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[#a75a3b]">Your study space</p><h2 className="mt-2 font-serif text-3xl tracking-[-0.04em] text-[#24211d]">Start with a lecture recording.</h2><p className="mt-3 max-w-xl text-sm leading-6 text-[#70695f]">Once a recording is uploaded, its transcript and source-grounded analysis will be available here.</p></section>;
}
