"use client";

import { useEffect, useMemo, useState } from "react";
import {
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
  focusSegmentId: string | null;
  onStartTranscription: (lectureId: string) => void;
}

export function TranscriptViewer({
  lecture,
  actionPending,
  actionError,
  focusSegmentId,
  onStartTranscription,
}: TranscriptViewerProps) {
  const [fetchState, setFetchState] = useState<{
    key: string;
    transcript: TranscriptResponse | null;
    error: string | null;
  } | null>(null);
  const [query, setQuery] = useState("");
  const [copied, setCopied] = useState(false);

  const lectureId = lecture?.id ?? null;
  const requestKey =
    lectureId && lecture?.status === "completed"
      ? `${lectureId}:${lecture.transcription_completed_at ?? ""}`
      : null;

  useEffect(() => {
    if (!requestKey || !lectureId) return;
    const activeLectureId = lectureId;
    const activeRequestKey = requestKey;
    const controller = new AbortController();
    async function load() {
      try {
        const data = await getTranscript(activeLectureId, controller.signal);
        if (!controller.signal.aborted) {
          setFetchState({ key: activeRequestKey, transcript: data, error: null });
        }
      } catch (error) {
        if (controller.signal.aborted) return;
        setFetchState({
          key: activeRequestKey,
          transcript: null,
          error: error instanceof Error ? error.message : "Failed to load transcript.",
        });
      }
    }
    void load();
    return () => controller.abort();
  }, [lectureId, requestKey]);

  const active = requestKey && fetchState?.key === requestKey ? fetchState : null;
  const transcript = active?.transcript ?? null;
  const loading = Boolean(requestKey && !active);
  const filteredSegments = useMemo(() => {
    if (!transcript) return [];
    const normalized = query.trim().toLocaleLowerCase();
    if (!normalized) return transcript.segments;
    return transcript.segments.filter((segment) =>
      segment.text.toLocaleLowerCase().includes(normalized),
    );
  }, [query, transcript]);

  useEffect(() => {
    if (!focusSegmentId || !transcript) return;
    const element = document.getElementById(`transcript-segment-${focusSegmentId}`);
    element?.scrollIntoView({ behavior: "smooth", block: "center" });
  }, [focusSegmentId, transcript]);

  const handleCopy = async () => {
    if (!transcript) return;
    try {
      await navigator.clipboard.writeText(transcript.full_text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // The transcript remains selectable if the Clipboard API is unavailable.
    }
  };

  if (!lecture) {
    return (
      <section className="border-y border-[#ded9d0] py-16 text-center" aria-label="Transcript">
        <p className="font-serif text-2xl text-[#37332d]">Choose a lecture to begin reading.</p>
        <p className="mt-2 text-sm text-[#777166]">
          Your recordings and study material will appear here.
        </p>
      </section>
    );
  }

  const isBusy = lecture.status === "queued" || lecture.status === "processing";
  return (
    <section aria-label="Transcript" className="min-w-0">
      <header className="flex flex-wrap items-start justify-between gap-5 border-b border-[#ded9d0] pb-5">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2.5">
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[#a75a3b]">
              Original transcript
            </p>
            <StatusBadge status={lecture.status} />
          </div>
          <h3 className="mt-2 truncate font-serif text-3xl tracking-[-0.04em] text-[#24211d]">
            {lecture.original_filename}
          </h3>
          <p className="mt-2 flex flex-wrap gap-x-2 text-xs text-[#777166]">
            <span className="uppercase">{lecture.extension}</span><span>·</span>
            <span>{formatFileSize(lecture.file_size_bytes)}</span>
            {lecture.duration_seconds !== null && <><span>·</span><span className="font-mono">{formatTimestamp(lecture.duration_seconds)}</span></>}
            {lecture.language && <><span>·</span><span className="uppercase">{lecture.language}</span></>}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {lecture.status === "completed" && transcript && (
            <button type="button" onClick={() => void handleCopy()} className="border border-[#d9d3c8] px-3 py-2 text-xs font-semibold uppercase tracking-[0.11em] text-[#514c44] hover:border-[#a75a3b] hover:text-[#8f432d]">
              {copied ? "Copied" : "Copy transcript"}
            </button>
          )}
          {!isBusy && (
            <button type="button" disabled={actionPending} onClick={() => onStartTranscription(lecture.id)} className="bg-[#24211d] px-3 py-2 text-xs font-semibold uppercase tracking-[0.11em] text-[#fffdf8] hover:bg-[#a75a3b] disabled:cursor-wait disabled:opacity-60">
              {actionPending ? "Queuing…" : lecture.status === "failed" ? "Retry transcription" : lecture.status === "completed" ? "Re-transcribe" : "Start transcription"}
            </button>
          )}
        </div>
      </header>

      {actionError && <div role="alert" className="mt-5 border border-[#d7a28b] bg-[#fff5ee] px-4 py-3 text-sm text-[#7f351f]">{actionError}</div>}

      <div className="pt-7">
        {lecture.status === "uploaded" && <StateMessage title="Ready to transcribe" detail="Start transcription when you are ready. Processing stays local to this machine." />}
        {isBusy && <StateMessage title={lecture.status === "queued" ? "Queued for transcription" : "Transcribing this recording"} detail="This view checks for completion automatically. You can keep working elsewhere." />}
        {lecture.status === "failed" && <StateMessage error title="Transcription did not complete" detail={lecture.error_message || "An error occurred while transcribing this recording."} />}
        {lecture.status === "completed" && loading && <p className="py-12 font-serif text-xl text-[#625d54]">Opening transcript…</p>}
        {lecture.status === "completed" && active?.error && <StateMessage error title="Transcript unavailable" detail={active.error} />}
        {lecture.status === "completed" && transcript && !loading && !active?.error && (
          <>
            <div className="mb-7 flex flex-wrap items-end justify-between gap-4 border-b border-[#ded9d0] pb-4">
              <label className="block min-w-[min(100%,22rem)] flex-1"><span className="sr-only">Search transcript</span><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search transcript" className="w-full border-b border-[#b9b1a6] bg-transparent px-0 py-2 text-sm text-[#2b2925] outline-none placeholder:text-[#938b80] focus:border-[#a75a3b]" /></label>
              <p className="text-xs text-[#777166]">{query ? `${filteredSegments.length} matching segment${filteredSegments.length === 1 ? "" : "s"}` : `${transcript.segments.length} timestamped segments`}</p>
            </div>
            {transcript.segments.length === 0 ? <p className="text-sm text-[#777166]">No speech segments were detected in this recording.</p> : filteredSegments.length === 0 ? <p className="border-l-2 border-[#d8b59a] pl-4 text-sm text-[#625d54]">No transcript segment matches “{query}”.</p> : <ol className="space-y-1">{filteredSegments.map((segment) => <li id={`transcript-segment-${segment.id}`} key={segment.id} className={`grid scroll-mt-8 grid-cols-[4.5rem_1fr] gap-4 border-l-2 px-4 py-4 transition-colors ${focusSegmentId === segment.id ? "border-[#a75a3b] bg-[#f7eee5]" : "border-transparent hover:border-[#d9d3c8] hover:bg-[#fbfaf7]"}`}><time className="pt-0.5 font-mono text-xs tabular-nums text-[#8c8377]">{formatTimestamp(segment.start_time)}</time><div>{segment.speaker && <p className="mb-1 text-[10px] font-semibold uppercase tracking-[0.14em] text-[#a75a3b]">{segment.speaker}</p>}<p className="text-[15px] leading-7 text-[#37332d]">{segment.text}</p></div></li>)}</ol>}
          </>
        )}
      </div>
    </section>
  );
}

function StateMessage({ title, detail, error = false }: { title: string; detail: string; error?: boolean }) {
  return <div className={`border-l-2 px-5 py-4 ${error ? "border-[#b64e34] bg-[#fff5ee]" : "border-[#d8b59a] bg-[#f8f2e9]"}`}><p className={`font-serif text-xl ${error ? "text-[#7f351f]" : "text-[#3f3a33]"}`}>{title}</p><p className={`mt-2 text-sm leading-6 ${error ? "text-[#7f351f]" : "text-[#625d54]"}`}>{detail}</p></div>;
}
