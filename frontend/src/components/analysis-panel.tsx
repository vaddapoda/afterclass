"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ApiError,
  createAnalysis,
  getAnalysis,
  getLatestAnalysis,
  listAnalyses,
  type GroundedClaim,
  type Lecture,
  type LectureAnalysis,
  type LectureAnalysisMetadata,
} from "@/lib/api";
import { formatDate } from "@/lib/format";
import { SourceReferences } from "@/components/source-references";

export type StudyView = "overview" | "transcript" | "notes" | "knowledge" | "exam";

interface AnalysisPanelProps {
  lecture: Lecture;
  activeView: StudyView;
  onJumpToSegment: (segmentId: string) => void;
  onViewTranscript: () => void;
}

type AnalysisState =
  | { kind: "loading" }
  | { kind: "missing" }
  | { kind: "ready"; analysis: LectureAnalysis }
  | { kind: "error"; message: string };

const KIND_LABELS: Record<GroundedClaim["kind"], string> = {
  explicit_statement: "From lecture",
  allegation: "Allegation",
  example: "Example",
  speculation: "Speculation",
  inference: "Inference",
};

function ClaimKind({ kind }: { kind: GroundedClaim["kind"] }) {
  if (kind === "explicit_statement") return null;
  return (
    <span className="ml-2 inline-flex border border-[#d9d3c8] px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-[0.12em] text-[#766d60]">
      {KIND_LABELS[kind]}
    </span>
  );
}

function ClaimList({
  claims,
  onJumpToSegment,
  empty,
}: {
  claims: GroundedClaim[];
  onJumpToSegment: (segmentId: string) => void;
  empty: string;
}) {
  if (claims.length === 0) {
    return <p className="text-sm leading-6 text-[#777166]">{empty}</p>;
  }
  return (
    <ul className="space-y-4">
      {claims.map((claim, index) => (
        <li key={`${claim.text}-${index}`} className="border-l-2 border-[#d8b59a] pl-4">
          <p className="text-sm leading-6 text-[#2b2925]">
            {claim.text}
            <ClaimKind kind={claim.kind} />
          </p>
          <SourceReferences sources={claim.sources} onJumpToSegment={onJumpToSegment} />
        </li>
      ))}
    </ul>
  );
}

function SectionHeading({ eyebrow, title, detail }: { eyebrow: string; title: string; detail?: string }) {
  return (
    <div className="border-b border-[#ded9d0] pb-4">
      <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[#a75a3b]">{eyebrow}</p>
      <h3 className="mt-1 font-serif text-2xl tracking-[-0.03em] text-[#24211d]">{title}</h3>
      {detail && <p className="mt-2 max-w-2xl text-sm leading-6 text-[#70695f]">{detail}</p>}
    </div>
  );
}

export function AnalysisPanel({
  lecture,
  activeView,
  onJumpToSegment,
  onViewTranscript,
}: AnalysisPanelProps) {
  const [state, setState] = useState<AnalysisState>({ kind: "loading" });
  const [history, setHistory] = useState<LectureAnalysisMetadata[]>([]);
  const [isGenerating, setIsGenerating] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(false);

  const load = useCallback(async (signal?: AbortSignal) => {
    setState({ kind: "loading" });
    setHistoryLoading(true);
    const [latest, runs] = await Promise.allSettled([
      getLatestAnalysis(lecture.id, signal),
      listAnalyses(lecture.id, signal),
    ]);
    if (signal?.aborted) return;

    if (runs.status === "fulfilled") {
      setHistory(runs.value.analyses);
    } else if (runs.reason instanceof ApiError && runs.reason.status === 404) {
      setHistory([]);
    }
    setHistoryLoading(false);

    if (latest.status === "fulfilled") {
      setState({ kind: "ready", analysis: latest.value });
      return;
    }
    if (latest.reason instanceof ApiError && latest.reason.code === "analysis_not_found") {
      setState({ kind: "missing" });
      return;
    }
    setState({
      kind: "error",
      message:
        latest.reason instanceof Error ? latest.reason.message : "Unable to load lecture analysis.",
    });
  }, [lecture.id]);

  useEffect(() => {
    if (lecture.status !== "completed") return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => void load(controller.signal), 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [lecture.status, load]);

  const generate = async () => {
    setIsGenerating(true);
    try {
      const analysis = await createAnalysis(lecture.id);
      setState({ kind: "ready", analysis });
      setHistory((runs) => [
        {
          id: analysis.id,
          lecture_id: analysis.lecture_id,
          schema_version: analysis.schema_version,
          prompt_version: analysis.prompt_version,
          llm_provider: analysis.llm_provider,
          llm_model: analysis.llm_model,
          transcript_sha256: analysis.transcript_sha256,
          source_segment_count: analysis.source_segment_count,
          created_at: analysis.created_at,
        },
        ...runs.filter((run) => run.id !== analysis.id),
      ]);
    } catch (error) {
      setState({
        kind: "error",
        message: error instanceof Error ? error.message : "Analysis could not be generated.",
      });
    } finally {
      setIsGenerating(false);
    }
  };

  const selectRun = async (analysisId: string) => {
    if (state.kind === "ready" && state.analysis.id === analysisId) return;
    setState({ kind: "loading" });
    try {
      setState({ kind: "ready", analysis: await getAnalysis(lecture.id, analysisId) });
    } catch (error) {
      setState({
        kind: "error",
        message: error instanceof Error ? error.message : "Unable to load that analysis run.",
      });
    }
  };

  const selectedRunId = state.kind === "ready" ? state.analysis.id : "";
  const hasHistoricOnlyKnowledge = useMemo(
    () =>
      state.kind === "ready" &&
      state.analysis.schema_version === "1.0" &&
      activeView === "knowledge",
    [activeView, state],
  );

  if (lecture.status !== "completed") {
    const detail =
      lecture.status === "failed"
        ? lecture.error_message || "Retry transcription before generating analysis."
        : lecture.status === "uploaded"
          ? "Start transcription before generating source-grounded study material."
          : "Analysis becomes available after transcription finishes.";
    return (
      <section className="border-y border-[#ded9d0] py-12">
        <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[#a75a3b]">
          Study material waits for a transcript
        </p>
        <h3 className="mt-2 font-serif text-3xl tracking-[-0.04em] text-[#24211d]">
          This lecture is not ready for analysis.
        </h3>
        <p className="mt-3 max-w-xl text-sm leading-6 text-[#70695f]">{detail}</p>
        <button
          type="button"
          onClick={onViewTranscript}
          className="mt-5 border border-[#d9d3c8] px-3 py-2 text-xs font-semibold uppercase tracking-[0.12em] text-[#514c44] hover:border-[#a75a3b] hover:text-[#8f432d]"
        >
          Open transcript
        </button>
      </section>
    );
  }

  if (state.kind === "loading") {
    return <AnalysisLoading />;
  }

  if (state.kind === "missing") {
    return (
      <AnalysisEmpty
        title="Turn this transcript into study material"
        detail="Generate a source-grounded overview, notes, concepts, formulas, and exam-relevance signals. The original transcript remains unchanged."
        pending={isGenerating}
        onGenerate={generate}
      />
    );
  }

  if (state.kind === "error") {
    return (
      <section className="border border-[#d7a28b] bg-[#fff5ee] p-6" role="alert">
        <p className="font-serif text-xl text-[#7f351f]">Analysis unavailable</p>
        <p className="mt-2 text-sm leading-6 text-[#7f351f]">{state.message}</p>
        <button
          type="button"
          onClick={() => void load()}
          className="mt-4 border border-[#9b482f] px-3 py-2 text-xs font-semibold uppercase tracking-[0.12em] text-[#8f432d] hover:bg-[#f9e6da]"
        >
          Try again
        </button>
      </section>
    );
  }

  const { analysis } = state;
  return (
    <section aria-label="Lecture analysis" className="min-w-0">
      <div className="mb-7 flex flex-wrap items-end justify-between gap-4 border-b border-[#ded9d0] pb-4">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[#a75a3b]">Study material</p>
          <p className="mt-1 text-xs text-[#777166]">
            {analysis.llm_provider} · {analysis.llm_model} · prompt {analysis.prompt_version}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {history.length > 1 && (
            <label className="sr-only" htmlFor="analysis-history">Analysis run</label>
          )}
          {history.length > 1 && (
            <select
              id="analysis-history"
              value={selectedRunId}
              disabled={historyLoading}
              onChange={(event) => void selectRun(event.target.value)}
              className="border border-[#d9d3c8] bg-[#fbfaf7] px-2.5 py-2 text-xs text-[#514c44] outline-none focus:border-[#a75a3b]"
            >
              {history.map((run) => (
                <option key={run.id} value={run.id}>
                  {formatDate(run.created_at)} · {run.prompt_version}
                </option>
              ))}
            </select>
          )}
          <button
            type="button"
            disabled={isGenerating}
            onClick={() => void generate()}
            className="bg-[#24211d] px-3 py-2 text-xs font-semibold uppercase tracking-[0.12em] text-[#fffdf8] transition-colors hover:bg-[#a75a3b] disabled:cursor-wait disabled:opacity-60"
          >
            {isGenerating ? "Generating…" : "Rerun analysis"}
          </button>
        </div>
      </div>

      {hasHistoricOnlyKnowledge && (
        <div className="mb-6 border-l-2 border-[#d8b59a] bg-[#f8f2e9] px-4 py-3 text-sm leading-6 text-[#625d54]">
          This historical run predates structured knowledge extraction. Rerun analysis to add
          definitions, concepts, relationships, formulas, and exam relevance.
        </div>
      )}

      {activeView === "overview" && <Overview analysis={analysis} onJumpToSegment={onJumpToSegment} />}
      {activeView === "notes" && <Notes analysis={analysis} onJumpToSegment={onJumpToSegment} />}
      {activeView === "knowledge" && <Knowledge analysis={analysis} onJumpToSegment={onJumpToSegment} />}
      {activeView === "exam" && <ExamFocus analysis={analysis} onJumpToSegment={onJumpToSegment} />}
    </section>
  );
}

function AnalysisLoading() {
  return (
    <section className="border-y border-[#ded9d0] py-12" aria-live="polite">
      <p className="font-serif text-xl text-[#4b463f]">Loading study material…</p>
      <div className="mt-4 h-px w-48 animate-pulse bg-[#d9d3c8]" />
    </section>
  );
}

function AnalysisEmpty({
  title,
  detail,
  pending,
  onGenerate,
}: {
  title: string;
  detail: string;
  pending: boolean;
  onGenerate: () => void;
}) {
  return (
    <section className="border-y border-[#ded9d0] py-12">
      <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[#a75a3b]">Ready when you are</p>
      <h3 className="mt-2 max-w-xl font-serif text-3xl tracking-[-0.04em] text-[#24211d]">{title}</h3>
      <p className="mt-3 max-w-2xl text-sm leading-6 text-[#70695f]">{detail}</p>
      <button
        type="button"
        disabled={pending}
        onClick={onGenerate}
        className="mt-6 bg-[#24211d] px-4 py-3 text-xs font-semibold uppercase tracking-[0.14em] text-[#fffdf8] transition-colors hover:bg-[#a75a3b] disabled:cursor-wait disabled:opacity-60"
      >
        {pending ? "Generating study material…" : "Generate analysis"}
      </button>
    </section>
  );
}

function Overview({ analysis, onJumpToSegment }: { analysis: LectureAnalysis; onJumpToSegment: (id: string) => void }) {
  return (
    <div className="space-y-9">
      <SectionHeading eyebrow="Overview" title="A grounded reading of this lecture" />
      <ClaimList claims={analysis.overview} onJumpToSegment={onJumpToSegment} empty="No overview was returned for this run." />
      <div className="grid gap-8 border-t border-[#ded9d0] pt-7 lg:grid-cols-[1fr_1.25fr]">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[#a75a3b]">At a glance</p>
          <p className="mt-2 font-serif text-2xl text-[#2b2925]">{analysis.topics.length} documented topic{analysis.topics.length === 1 ? "" : "s"}</p>
        </div>
        <ul className="space-y-3">
          {analysis.topics.map((topic) => (
            <li key={topic.title} className="border-l border-[#d9d3c8] pl-4">
              <p className="text-sm font-semibold text-[#37332d]">{topic.title}</p>
              <SourceReferences sources={topic.sources} onJumpToSegment={onJumpToSegment} />
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

function Notes({ analysis, onJumpToSegment }: { analysis: LectureAnalysis; onJumpToSegment: (id: string) => void }) {
  return (
    <div className="space-y-10">
      <SectionHeading eyebrow="Notes" title="Summary, explanations, and topic hierarchy" />
      <ClaimList claims={analysis.summary} onJumpToSegment={onJumpToSegment} empty="No summary was returned for this run." />
      <div className="border-t border-[#ded9d0] pt-8">
        <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[#a75a3b]">Topics</p>
        <div className="mt-5 space-y-7">
          {analysis.topics.map((topic) => (
            <article key={topic.title} className="border-l-2 border-[#b9b1a6] pl-5">
              <h4 className="font-serif text-2xl text-[#2b2925]">{topic.title}</h4>
              <SourceReferences sources={topic.sources} onJumpToSegment={onJumpToSegment} />
              {topic.subtopics.length > 0 && (
                <ul className="mt-4 flex flex-wrap gap-x-5 gap-y-2 text-sm text-[#625d54]">
                  {topic.subtopics.map((subtopic) => (
                    <li key={subtopic.title}>
                      {subtopic.title}
                      <SourceReferences sources={subtopic.sources} onJumpToSegment={onJumpToSegment} />
                    </li>
                  ))}
                </ul>
              )}
              {topic.claims.length > 0 && (
                <div className="mt-5">
                  <ClaimList claims={topic.claims} onJumpToSegment={onJumpToSegment} empty="" />
                </div>
              )}
            </article>
          ))}
        </div>
      </div>
      <div className="border-t border-[#ded9d0] pt-8">
        <p className="mb-5 text-[11px] font-semibold uppercase tracking-[0.16em] text-[#a75a3b]">Key explanations</p>
        <ClaimList claims={analysis.key_explanations} onJumpToSegment={onJumpToSegment} empty="No additional explanations were identified." />
      </div>
    </div>
  );
}

function Knowledge({ analysis, onJumpToSegment }: { analysis: LectureAnalysis; onJumpToSegment: (id: string) => void }) {
  return (
    <div className="space-y-11">
      <SectionHeading eyebrow="Knowledge" title="Terms, concepts, relationships, and formulas" />
      <section>
        <p className="mb-5 text-[11px] font-semibold uppercase tracking-[0.16em] text-[#a75a3b]">Definitions</p>
        {analysis.definitions.length === 0 ? <EmptyKnowledge text="No transcript-supported definitions were extracted." /> : (
          <dl className="grid gap-x-10 gap-y-7 md:grid-cols-2">
            {analysis.definitions.map((item) => <div key={item.term} className="border-t border-[#ded9d0] pt-4"><dt className="font-serif text-xl text-[#2b2925]">{item.term}<ClaimKind kind={item.kind} /></dt><dd className="mt-2 text-sm leading-6 text-[#514c44]">{item.explanation}</dd><SourceReferences sources={item.sources} onJumpToSegment={onJumpToSegment} /></div>)}
          </dl>
        )}
      </section>
      <section className="border-t border-[#ded9d0] pt-8">
        <p className="mb-5 text-[11px] font-semibold uppercase tracking-[0.16em] text-[#a75a3b]">Concepts</p>
        {analysis.concepts.length === 0 ? <EmptyKnowledge text="No concepts were extracted from this analysis run." /> : (
          <div className="grid gap-6 md:grid-cols-2">{analysis.concepts.map((item) => <article key={item.title} className="border border-[#ded9d0] bg-[#fbfaf7] p-5"><h4 className="font-serif text-2xl text-[#2b2925]">{item.title}<ClaimKind kind={item.kind} /></h4><p className="mt-3 text-sm leading-6 text-[#514c44]">{item.explanation}</p><SourceReferences sources={item.sources} onJumpToSegment={onJumpToSegment} />{item.examples.length > 0 && <div className="mt-5 border-t border-[#e5e0d8] pt-4"><p className="mb-3 text-[10px] font-semibold uppercase tracking-[0.14em] text-[#777166]">Examples from lecture</p><ClaimList claims={item.examples} onJumpToSegment={onJumpToSegment} empty="" /></div>}</article>)}</div>
        )}
      </section>
      <section className="border-t border-[#ded9d0] pt-8">
        <p className="mb-5 text-[11px] font-semibold uppercase tracking-[0.16em] text-[#a75a3b]">Relationships</p>
        {analysis.relationships.length === 0 ? <EmptyKnowledge text="No explicit dependencies, comparisons, or causal relationships were extracted." /> : <div className="space-y-4">{analysis.relationships.map((item, index) => <article key={`${item.source_concept}-${item.target_concept}-${index}`} className="border-l-2 border-[#d8b59a] pl-4"><p className="text-sm font-semibold text-[#37332d]">{item.source_concept} <span className="mx-2 text-[#a75a3b]">→</span> {item.target_concept}</p><p className="mt-2 text-sm leading-6 text-[#514c44]">{item.description}<ClaimKind kind={item.kind} /></p><p className="mt-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-[#777166]">{item.relationship_kind} relationship</p><SourceReferences sources={item.sources} onJumpToSegment={onJumpToSegment} /></article>)}</div>}
      </section>
      <section className="border-t border-[#ded9d0] pt-8">
        <p className="mb-5 text-[11px] font-semibold uppercase tracking-[0.16em] text-[#a75a3b]">Formulas</p>
        {analysis.formulas.length === 0 ? <EmptyKnowledge text="No formulas were supported by this transcript." /> : <div className="space-y-6">{analysis.formulas.map((formula, index) => <article key={`${formula.expression}-${index}`} className="border border-[#ded9d0] bg-[#f7f4ed] p-5"><div className="flex flex-wrap items-center justify-between gap-3"><code className="font-mono text-base text-[#2b2925]">{formula.expression}</code><span className={`border px-2 py-1 text-[10px] font-semibold uppercase tracking-[0.12em] ${formula.transcription_status === "complete" ? "border-[#b7cdb9] text-[#426448]" : "border-[#d8b59a] text-[#8f432d]"}`}>{formula.transcription_status}</span></div>{formula.uncertainty_note && <p className="mt-3 text-sm leading-6 text-[#8f432d]">{formula.uncertainty_note}</p>}<SourceReferences sources={formula.sources} onJumpToSegment={onJumpToSegment} />{formula.variables.length > 0 && <dl className="mt-5 grid gap-3 border-t border-[#ded9d0] pt-4 sm:grid-cols-2">{formula.variables.map((variable) => <div key={variable.symbol}><dt className="font-mono text-sm font-semibold text-[#37332d]">{variable.symbol}</dt><dd className="mt-1 text-xs leading-5 text-[#625d54]">{variable.description || "No description stated."}{variable.units ? ` · ${variable.units}` : ""}</dd><SourceReferences sources={variable.sources} onJumpToSegment={onJumpToSegment} /></div>)}</dl>}{formula.usage.length > 0 && <div className="mt-5 border-t border-[#ded9d0] pt-4"><ClaimList claims={formula.usage} onJumpToSegment={onJumpToSegment} empty="" /></div>}</article>)}</div>}
      </section>
    </div>
  );
}

function EmptyKnowledge({ text }: { text: string }) { return <p className="text-sm leading-6 text-[#777166]">{text}</p>; }

function ExamFocus({ analysis, onJumpToSegment }: { analysis: LectureAnalysis; onJumpToSegment: (id: string) => void }) {
  const groups = [
    ["Lecturer’s explicit hints", "Only direct exam instructions or hints", analysis.exam_relevance.explicit_hints],
    ["Substantial emphasis", "Topics that received notable attention", analysis.exam_relevance.emphasized_topics],
    ["Important material", "Concepts or formulas worth reviewing", analysis.exam_relevance.important_material],
    ["Potential relevance", "Model inference — not a confirmed requirement", analysis.exam_relevance.inferred_potential_relevance],
  ] as const;
  return <div className="space-y-9"><SectionHeading eyebrow="Exam focus" title="Study signals, clearly separated" detail="Only the first section represents direct lecturer guidance. The remaining sections are grounded relevance signals, not confirmed exam requirements." />{groups.map(([title, detail, claims]) => <section key={title} className="border-t border-[#ded9d0] pt-6"><h4 className="font-serif text-2xl text-[#2b2925]">{title}</h4><p className="mt-1 text-sm text-[#777166]">{detail}</p><div className="mt-5"><ClaimList claims={claims} onJumpToSegment={onJumpToSegment} empty="Nothing was identified in this category." /></div></section>)}</div>;
}
