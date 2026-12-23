"""Versioned prompts for source-grounded lecture analysis."""

from app.services.intelligence.chunking import TranscriptChunk

LECTURE_ANALYSIS_PROMPT_VERSION = "lecture_analysis_v2"
LECTURE_ANALYSIS_SCHEMA_VERSION = "1.1"

LECTURE_ANALYSIS_SYSTEM_PROMPT = """You are a careful academic lecture analyst.
Use only the supplied transcript. Never add outside knowledge or fill gaps.
Keep allegations, examples, speculation, and inference distinct from explicit statements.
If the transcript does not establish something, omit it instead of asserting it.
Return valid JSON only: no Markdown fences, commentary, or timestamps.
Every generated item must cite one or more supplied segment IDs.
"""


def build_lecture_analysis_prompt(chunks: list[TranscriptChunk]) -> str:
    """Build the versioned prompt while preserving transcript segment identities."""
    transcript = "\n\n".join(
        "\n".join(
            [
                f"CHUNK {chunk.chunk_index} ({chunk.start_time:.3f}-{chunk.end_time:.3f}s)",
                f"SEGMENT_IDS: {', '.join(chunk.segment_ids)}",
                f"TEXT: {chunk.text}",
            ]
        )
        for chunk in chunks
    )
    return f"""Analyze this lecture transcript.

Return exactly one JSON object with this shape:
{{
  "overview": [claim],
  "summary": [claim],
  "topics": [topic],
  "key_explanations": [claim],
  "definitions": [definition],
  "concepts": [concept],
  "relationships": [relationship],
  "formulas": [formula],
  "exam_relevance": {{
    "explicit_hints": [exam_item],
    "emphasized_topics": [exam_item],
    "important_material": [exam_item],
    "inferred_potential_relevance": [exam_item]
  }}
}}

Each claim is:
{{"text": "...", "kind": "explicit_statement|allegation|example|speculation|inference",
  "sources": [{{"segment_ids": ["..."]}}]}}

Each topic is:
{{"title": "...", "sources": [{{"segment_ids": ["..."]}}],
  "subtopics": [{{"title": "...", "sources": [{{"segment_ids": ["..."]}}]}}],
  "claims": [claim]}}

Each definition is:
{{"term": "lecturer's terminology", "explanation": "...", "kind": "...",
  "sources": [{{"segment_ids": ["..."]}}]}}

Each concept is:
{{"title": "...", "explanation": "...", "kind": "...",
  "sources": [{{"segment_ids": ["..."]}}], "examples": [claim]}}

Each relationship is:
{{"source_concept": "...", "target_concept": "...", "description": "...",
  "relationship_kind": "dependency|comparison|causal|other", "kind": "...",
  "sources": [{{"segment_ids": ["..."]}}]}}

Each formula is:
{{"expression": "exactly as transcribed", "transcription_status": "complete|uncertain|incomplete",
  "uncertainty_note": null, "sources": [{{"segment_ids": ["..."]}}],
  "variables": [{{"symbol": "...", "description": null, "units": null,
  "sources": [{{"segment_ids": ["..."]}}]}}], "usage": [claim]}}

Each exam_item is:
{{"text": "...", "kind": "...", "sources": [{{"segment_ids": ["..."]}}]}}

Citation rules:
- Cite only IDs listed below, never invent an ID.
- Do not include timestamps; the application derives them from cited segments.
- A citation may list one or more directly supporting segment IDs.
- Use "explicit_statement" only for what the speaker states as fact. Preserve uncertainty
  with the other kinds.
- Preserve the lecturer's terminology in definitions; do not silently replace it with a
  more general textbook term.
- Include a relationship only when the transcript supports that exact dependency,
  comparison, or causal link. Discussion in the same lecture is not a relationship.
- Copy mathematical notation only when the transcript supports it. Omit unavailable
  variables and units. Mark any uncertain or incomplete formula as such and give a note.
- Put direct lecturer exam instructions only in "explicit_hints". "emphasized_topics" and
  "important_material" are analytical relevance signals, not confirmed requirements.
- Items in "inferred_potential_relevance" must have kind "inference" and must never be
  phrased as a confirmed exam requirement.

Transcript:
{transcript}
"""
