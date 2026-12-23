import type { SourceReference } from "@/lib/api";
import { formatTimestamp } from "@/lib/format";

interface SourceReferencesProps {
  sources: SourceReference[];
  onJumpToSegment: (segmentId: string) => void;
}

export function SourceReferences({ sources, onJumpToSegment }: SourceReferencesProps) {
  return (
    <span className="mt-3 flex flex-wrap gap-1.5" aria-label="Transcript sources">
      {sources.map((source, index) => (
        <button
          key={`${source.segment_ids.join("-")}-${index}`}
          type="button"
          onClick={() => onJumpToSegment(source.segment_ids[0])}
          className="border border-[#d9d3c8] bg-[#f7f4ed] px-2 py-1 font-mono text-[11px] tabular-nums text-[#625d54] transition-colors hover:border-[#a75a3b] hover:text-[#8f432d]"
          title={`Open transcript at ${formatTimestamp(source.start_time)}`}
        >
          {formatTimestamp(source.start_time)}–{formatTimestamp(source.end_time)}
        </button>
      ))}
    </span>
  );
}
