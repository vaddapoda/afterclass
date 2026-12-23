"""Structured, source-grounded lecture-analysis service."""

import hashlib
import json
import logging
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import uuid4

from pydantic import ValidationError

from app.core.errors import AppError
from app.models.analysis import LectureAnalysis
from app.models.lecture import LectureStatus, TranscriptSegment
from app.repositories.base import LectureRepository
from app.schemas.analysis import (
    ClaimDraft,
    ConceptDraft,
    DefinitionDraft,
    ExamRelevanceItemDraft,
    FormulaDraft,
    FormulaVariableDraft,
    GroundedClaim,
    GroundedConcept,
    GroundedDefinition,
    GroundedExamRelevance,
    GroundedExamRelevanceItem,
    GroundedFormula,
    GroundedFormulaVariable,
    GroundedRelationship,
    GroundedSubtopic,
    GroundedTopic,
    LectureAnalysisContent,
    LectureAnalysisDraft,
    LectureAnalysisListResponse,
    LectureAnalysisMetadataResponse,
    LectureAnalysisResponse,
    RelationshipDraft,
    SourceReference,
    SourceReferenceDraft,
    SubtopicDraft,
    TopicDraft,
)
from app.services.intelligence.chunking import chunk_transcript
from app.services.intelligence.prompts import (
    LECTURE_ANALYSIS_PROMPT_VERSION,
    LECTURE_ANALYSIS_SCHEMA_VERSION,
    LECTURE_ANALYSIS_SYSTEM_PROMPT,
    build_lecture_analysis_prompt,
)
from app.services.llm.base import LLMError, LLMProvider

logger = logging.getLogger(__name__)


class LectureAnalysisService:
    """Generate and persist source-validated lecture analysis runs."""

    def __init__(
        self,
        *,
        repository: LectureRepository,
        llm_provider: LLMProvider,
        chunk_max_chars: int = 4_000,
        chunk_max_duration_seconds: float = 300.0,
    ) -> None:
        self._repository = repository
        self._llm_provider = llm_provider
        self._chunk_max_chars = chunk_max_chars
        self._chunk_max_duration_seconds = chunk_max_duration_seconds

    async def create_analysis(self, lecture_id: str) -> LectureAnalysisResponse:
        """Analyze a completed transcript and save a new immutable run."""
        lecture = await self._repository.get_lecture(lecture_id)
        if lecture is None:
            raise AppError(
                f"Lecture '{lecture_id}' was not found.",
                status_code=HTTPStatus.NOT_FOUND,
                code="lecture_not_found",
            )
        if lecture.status != LectureStatus.COMPLETED:
            raise AppError(
                f"Analysis is not available while lecture status is '{lecture.status.value}'.",
                status_code=HTTPStatus.CONFLICT,
                code="transcript_not_ready",
                details={"status": lecture.status.value},
            )

        segments = await self._repository.get_transcript_segments(lecture_id)
        if not segments:
            raise AppError(
                "Analysis requires a non-empty transcript.",
                status_code=HTTPStatus.CONFLICT,
                code="empty_transcript",
            )

        chunks = chunk_transcript(
            segments,
            max_chars=self._chunk_max_chars,
            max_duration_seconds=self._chunk_max_duration_seconds,
        )
        try:
            response = await self._llm_provider.generate(
                build_lecture_analysis_prompt(chunks),
                system_prompt=LECTURE_ANALYSIS_SYSTEM_PROMPT,
                temperature=0.0,
            )
        except LLMError as exc:
            raise AppError(
                "Lecture analysis could not be generated. Please try again.",
                status_code=HTTPStatus.SERVICE_UNAVAILABLE,
                code=exc.code,
            ) from exc

        content = self._validate_and_ground(response.content, segments)
        now = datetime.now(tz=UTC)
        analysis = LectureAnalysis(
            id=uuid4().hex,
            lecture_id=lecture_id,
            schema_version=LECTURE_ANALYSIS_SCHEMA_VERSION,
            prompt_version=LECTURE_ANALYSIS_PROMPT_VERSION,
            llm_provider=self._llm_provider.provider_name,
            llm_model=response.model,
            transcript_sha256=_transcript_sha256(segments),
            source_segment_count=len(segments),
            created_at=now,
            content_json=content.model_dump_json(),
        )
        await self._repository.create_analysis(analysis)
        return LectureAnalysisResponse.from_domain(analysis, content)

    async def get_latest_analysis(self, lecture_id: str) -> LectureAnalysisResponse:
        """Return the newest immutable analysis run for a lecture."""
        await self._require_lecture(lecture_id)
        analysis = await self._repository.get_latest_analysis(lecture_id)
        if analysis is None:
            raise AppError(
                "No lecture analysis has been generated yet.",
                status_code=HTTPStatus.NOT_FOUND,
                code="analysis_not_found",
            )
        return self._response_from_analysis(analysis)

    async def list_analyses(self, lecture_id: str) -> LectureAnalysisListResponse:
        """List immutable analysis-run metadata newest first."""
        await self._require_lecture(lecture_id)
        analyses = await self._repository.list_analyses(lecture_id)
        items = [LectureAnalysisMetadataResponse.from_domain(analysis) for analysis in analyses]
        return LectureAnalysisListResponse(analyses=items, total=len(items))

    async def get_analysis(self, lecture_id: str, analysis_id: str) -> LectureAnalysisResponse:
        """Return one immutable analysis run belonging to a lecture."""
        await self._require_lecture(lecture_id)
        analysis = await self._repository.get_analysis(lecture_id, analysis_id)
        if analysis is None:
            raise AppError(
                f"Analysis '{analysis_id}' was not found for this lecture.",
                status_code=HTTPStatus.NOT_FOUND,
                code="analysis_not_found",
            )
        return self._response_from_analysis(analysis)

    async def _require_lecture(self, lecture_id: str) -> None:
        """Raise a consistent not-found response when the lecture does not exist."""
        lecture = await self._repository.get_lecture(lecture_id)
        if lecture is None:
            raise AppError(
                f"Lecture '{lecture_id}' was not found.",
                status_code=HTTPStatus.NOT_FOUND,
                code="lecture_not_found",
            )

    @staticmethod
    def _response_from_analysis(analysis: LectureAnalysis) -> LectureAnalysisResponse:
        """Deserialize a validated run before exposing it through the API."""
        try:
            content = LectureAnalysisContent.model_validate_json(analysis.content_json)
        except ValidationError as exc:
            raise RuntimeError("Persisted lecture analysis does not match its schema.") from exc
        return LectureAnalysisResponse.from_domain(analysis, content)

    @staticmethod
    def _validate_and_ground(
        raw_content: str,
        segments: list[TranscriptSegment],
    ) -> LectureAnalysisContent:
        """Parse strict JSON and resolve every claimed source against the transcript."""
        try:
            payload = json.loads(raw_content)
            draft = LectureAnalysisDraft.model_validate(payload)
        except json.JSONDecodeError as exc:
            logger.warning(
                "LLM analysis returned invalid JSON: %s (position=%s)",
                exc.msg,
                exc.pos,
            )
            raise AppError(
                "The language model returned an invalid structured analysis; no result was saved.",
                status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
                code="invalid_analysis_output",
            ) from exc
        except ValidationError as exc:
            logger.warning(
                "LLM analysis schema validation failed: %s",
                exc.errors(include_input=False),
            )
            raise AppError(
                "The language model returned an invalid structured analysis; no result was saved.",
                status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
                code="invalid_analysis_output",
            ) from exc

        segments_by_id = {segment.id: segment for segment in segments}

        def resolve_sources(drafts: list[SourceReferenceDraft]) -> list[SourceReference]:
            resolved: list[SourceReference] = []
            for source in drafts:
                try:
                    source_segments = [
                        segments_by_id[segment_id] for segment_id in source.segment_ids
                    ]
                except KeyError as exc:
                    raise AppError(
                        "The language model cited a transcript segment that does not exist; "
                        "no result was saved.",
                        status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
                        code="invalid_analysis_sources",
                    ) from exc
                source_segments.sort(key=lambda segment: segment.segment_index)
                resolved.append(
                    SourceReference(
                        segment_ids=[segment.id for segment in source_segments],
                        start_time=min(segment.start_time for segment in source_segments),
                        end_time=max(segment.end_time for segment in source_segments),
                    )
                )
            return resolved

        def ground_claim(claim: ClaimDraft) -> GroundedClaim:
            return GroundedClaim(
                text=claim.text,
                kind=claim.kind,
                sources=resolve_sources(claim.sources),
            )

        def ground_subtopic(subtopic: SubtopicDraft) -> GroundedSubtopic:
            return GroundedSubtopic(title=subtopic.title, sources=resolve_sources(subtopic.sources))

        def ground_topic(topic: TopicDraft) -> GroundedTopic:
            return GroundedTopic(
                title=topic.title,
                sources=resolve_sources(topic.sources),
                subtopics=[ground_subtopic(subtopic) for subtopic in topic.subtopics],
                claims=[ground_claim(claim) for claim in topic.claims],
            )

        def ground_definition(definition: DefinitionDraft) -> GroundedDefinition:
            return GroundedDefinition(
                term=definition.term,
                explanation=definition.explanation,
                kind=definition.kind,
                sources=resolve_sources(definition.sources),
            )

        def ground_concept(concept: ConceptDraft) -> GroundedConcept:
            return GroundedConcept(
                title=concept.title,
                explanation=concept.explanation,
                kind=concept.kind,
                sources=resolve_sources(concept.sources),
                examples=[ground_claim(example) for example in concept.examples],
            )

        def ground_relationship(relationship: RelationshipDraft) -> GroundedRelationship:
            return GroundedRelationship(
                source_concept=relationship.source_concept,
                target_concept=relationship.target_concept,
                description=relationship.description,
                relationship_kind=relationship.relationship_kind,
                kind=relationship.kind,
                sources=resolve_sources(relationship.sources),
            )

        def ground_formula_variable(variable: FormulaVariableDraft) -> GroundedFormulaVariable:
            return GroundedFormulaVariable(
                symbol=variable.symbol,
                description=variable.description,
                units=variable.units,
                sources=resolve_sources(variable.sources),
            )

        def ground_formula(formula: FormulaDraft) -> GroundedFormula:
            return GroundedFormula(
                expression=formula.expression,
                transcription_status=formula.transcription_status,
                uncertainty_note=formula.uncertainty_note,
                sources=resolve_sources(formula.sources),
                variables=[ground_formula_variable(variable) for variable in formula.variables],
                usage=[ground_claim(claim) for claim in formula.usage],
            )

        def ground_exam_item(item: ExamRelevanceItemDraft) -> GroundedExamRelevanceItem:
            return GroundedExamRelevanceItem(
                text=item.text,
                kind=item.kind,
                sources=resolve_sources(item.sources),
            )

        return LectureAnalysisContent(
            overview=[ground_claim(claim) for claim in draft.overview],
            summary=[ground_claim(claim) for claim in draft.summary],
            topics=[ground_topic(topic) for topic in draft.topics],
            key_explanations=[ground_claim(claim) for claim in draft.key_explanations],
            definitions=[ground_definition(definition) for definition in draft.definitions],
            concepts=[ground_concept(concept) for concept in draft.concepts],
            relationships=[ground_relationship(item) for item in draft.relationships],
            formulas=[ground_formula(formula) for formula in draft.formulas],
            exam_relevance=GroundedExamRelevance(
                explicit_hints=[
                    ground_exam_item(item) for item in draft.exam_relevance.explicit_hints
                ],
                emphasized_topics=[
                    ground_exam_item(item) for item in draft.exam_relevance.emphasized_topics
                ],
                important_material=[
                    ground_exam_item(item) for item in draft.exam_relevance.important_material
                ],
                inferred_potential_relevance=[
                    ground_exam_item(item)
                    for item in draft.exam_relevance.inferred_potential_relevance
                ],
            ),
        )


def _transcript_sha256(segments: list[TranscriptSegment]) -> str:
    """Fingerprint the immutable transcript inputs used for an analysis run."""
    canonical_segments = [
        {
            "id": segment.id,
            "segment_index": segment.segment_index,
            "start_time": segment.start_time,
            "end_time": segment.end_time,
            "text": segment.text,
        }
        for segment in segments
    ]
    serialized = json.dumps(canonical_segments, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()
