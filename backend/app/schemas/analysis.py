"""Validated input and output contracts for source-grounded lecture analysis."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.analysis import LectureAnalysis


class ClaimKind(StrEnum):
    """How strongly the transcript supports a generated claim."""

    EXPLICIT_STATEMENT = "explicit_statement"
    ALLEGATION = "allegation"
    EXAMPLE = "example"
    SPECULATION = "speculation"
    INFERENCE = "inference"


class RelationshipKind(StrEnum):
    """Supported relationship types between lecture concepts."""

    DEPENDENCY = "dependency"
    COMPARISON = "comparison"
    CAUSAL = "causal"
    OTHER = "other"


class FormulaTranscriptionStatus(StrEnum):
    """Confidence in an expression transcribed from speech."""

    COMPLETE = "complete"
    UNCERTAIN = "uncertain"
    INCOMPLETE = "incomplete"


class SourceReferenceDraft(BaseModel):
    """Model-provided segment IDs before server-side source resolution."""

    model_config = ConfigDict(extra="forbid")

    segment_ids: list[str] = Field(min_length=1, max_length=20)

    @field_validator("segment_ids")
    @classmethod
    def reject_blank_or_duplicate_segment_ids(cls, value: list[str]) -> list[str]:
        normalized = [segment_id.strip() for segment_id in value]
        if not all(normalized):
            raise ValueError("Source segment IDs cannot be blank.")
        if len(set(normalized)) != len(normalized):
            raise ValueError("Source segment IDs cannot contain duplicates.")
        return normalized


class SourceReference(BaseModel):
    """Exact transcript source range resolved by the backend."""

    model_config = ConfigDict(extra="forbid")

    segment_ids: list[str] = Field(min_length=1)
    start_time: float = Field(ge=0)
    end_time: float = Field(gt=0)

    @model_validator(mode="after")
    def validate_time_range(self) -> "SourceReference":
        if self.end_time < self.start_time:
            raise ValueError("Source end_time must be greater than or equal to start_time.")
        return self


class ClaimDraft(BaseModel):
    """A model-provided statement with source IDs that require validation."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=2_000)
    kind: ClaimKind
    sources: list[SourceReferenceDraft] = Field(min_length=1, max_length=10)

    @field_validator("text")
    @classmethod
    def strip_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Claim text cannot be blank.")
        return normalized


class SubtopicDraft(BaseModel):
    """A named subtopic with direct transcript evidence."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=300)
    sources: list[SourceReferenceDraft] = Field(min_length=1, max_length=10)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Subtopic title cannot be blank.")
        return normalized


class TopicDraft(BaseModel):
    """A named lecture topic, its direct evidence, and grounded details."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=300)
    sources: list[SourceReferenceDraft] = Field(min_length=1, max_length=10)
    subtopics: list[SubtopicDraft] = Field(default_factory=list, max_length=20)
    claims: list[ClaimDraft] = Field(default_factory=list, max_length=30)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Topic title cannot be blank.")
        return normalized


class DefinitionDraft(BaseModel):
    """A transcript-supported technical term and its explanation."""

    model_config = ConfigDict(extra="forbid")

    term: str = Field(min_length=1, max_length=300)
    explanation: str = Field(min_length=1, max_length=2_000)
    kind: ClaimKind
    sources: list[SourceReferenceDraft] = Field(min_length=1, max_length=10)

    @field_validator("term", "explanation")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Definition fields cannot be blank.")
        return normalized


class ConceptDraft(BaseModel):
    """A lecture concept, explanation, and any directly supported examples."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=300)
    explanation: str = Field(min_length=1, max_length=2_000)
    kind: ClaimKind
    sources: list[SourceReferenceDraft] = Field(min_length=1, max_length=10)
    examples: list[ClaimDraft] = Field(default_factory=list, max_length=20)

    @field_validator("title", "explanation")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Concept fields cannot be blank.")
        return normalized


class RelationshipDraft(BaseModel):
    """A supported dependency, comparison, causal link, or other relationship."""

    model_config = ConfigDict(extra="forbid")

    source_concept: str = Field(min_length=1, max_length=300)
    target_concept: str = Field(min_length=1, max_length=300)
    description: str = Field(min_length=1, max_length=2_000)
    relationship_kind: RelationshipKind
    kind: ClaimKind
    sources: list[SourceReferenceDraft] = Field(min_length=1, max_length=10)

    @field_validator("source_concept", "target_concept", "description")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Relationship fields cannot be blank.")
        return normalized


class FormulaVariableDraft(BaseModel):
    """A variable exactly as described by the lecture transcript."""

    model_config = ConfigDict(extra="forbid")

    symbol: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1_000)
    units: str | None = Field(default=None, max_length=200)
    sources: list[SourceReferenceDraft] = Field(min_length=1, max_length=10)

    @field_validator("symbol")
    @classmethod
    def strip_symbol(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Formula variable symbols cannot be blank.")
        return normalized

    @field_validator("description", "units")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class FormulaDraft(BaseModel):
    """A mathematical expression and only the details stated in the source."""

    model_config = ConfigDict(extra="forbid")

    expression: str = Field(min_length=1, max_length=1_000)
    transcription_status: FormulaTranscriptionStatus
    uncertainty_note: str | None = Field(default=None, max_length=1_000)
    sources: list[SourceReferenceDraft] = Field(min_length=1, max_length=10)
    variables: list[FormulaVariableDraft] = Field(default_factory=list, max_length=30)
    usage: list[ClaimDraft] = Field(default_factory=list, max_length=20)

    @field_validator("expression")
    @classmethod
    def strip_expression(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Formula expressions cannot be blank.")
        return normalized

    @field_validator("uncertainty_note")
    @classmethod
    def strip_uncertainty_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @model_validator(mode="after")
    def require_note_for_incomplete_formula(self) -> "FormulaDraft":
        if (
            self.transcription_status != FormulaTranscriptionStatus.COMPLETE
            and not self.uncertainty_note
        ):
            raise ValueError("Uncertain or incomplete formulas require an uncertainty_note.")
        return self


class ExamRelevanceItemDraft(BaseModel):
    """One clearly labelled exam-relevance observation with transcript evidence."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=2_000)
    kind: ClaimKind
    sources: list[SourceReferenceDraft] = Field(min_length=1, max_length=10)

    @field_validator("text")
    @classmethod
    def strip_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Exam relevance text cannot be blank.")
        return normalized


class ExamRelevanceDraft(BaseModel):
    """Separate confirmed lecturer guidance from analytical relevance signals."""

    model_config = ConfigDict(extra="forbid")

    explicit_hints: list[ExamRelevanceItemDraft] = Field(default_factory=list, max_length=20)
    emphasized_topics: list[ExamRelevanceItemDraft] = Field(default_factory=list, max_length=20)
    important_material: list[ExamRelevanceItemDraft] = Field(default_factory=list, max_length=20)
    inferred_potential_relevance: list[ExamRelevanceItemDraft] = Field(
        default_factory=list,
        max_length=20,
    )

    @model_validator(mode="after")
    def identify_inferred_items_as_inference(self) -> "ExamRelevanceDraft":
        if any(item.kind != ClaimKind.INFERENCE for item in self.inferred_potential_relevance):
            raise ValueError("Inferred potential exam relevance must be marked as inference.")
        return self


class LectureAnalysisDraft(BaseModel):
    """Strict JSON shape the LLM must return before source resolution."""

    model_config = ConfigDict(extra="forbid")

    overview: list[ClaimDraft] = Field(min_length=1, max_length=12)
    summary: list[ClaimDraft] = Field(min_length=1, max_length=20)
    topics: list[TopicDraft] = Field(min_length=1, max_length=20)
    key_explanations: list[ClaimDraft] = Field(default_factory=list, max_length=30)
    definitions: list[DefinitionDraft] = Field(default_factory=list, max_length=50)
    concepts: list[ConceptDraft] = Field(default_factory=list, max_length=50)
    relationships: list[RelationshipDraft] = Field(default_factory=list, max_length=50)
    formulas: list[FormulaDraft] = Field(default_factory=list, max_length=50)
    exam_relevance: ExamRelevanceDraft = Field(default_factory=ExamRelevanceDraft)


class GroundedClaim(BaseModel):
    """A validated generated claim with exact, server-resolved sources."""

    model_config = ConfigDict(extra="forbid")

    text: str
    kind: ClaimKind
    sources: list[SourceReference]


class GroundedSubtopic(BaseModel):
    """A validated subtopic with exact transcript sources."""

    model_config = ConfigDict(extra="forbid")

    title: str
    sources: list[SourceReference]


class GroundedTopic(BaseModel):
    """A validated topic with direct evidence and grounded details."""

    model_config = ConfigDict(extra="forbid")

    title: str
    sources: list[SourceReference]
    subtopics: list[GroundedSubtopic]
    claims: list[GroundedClaim]


class GroundedDefinition(BaseModel):
    """A validated definition retaining the lecturer's term and evidence."""

    model_config = ConfigDict(extra="forbid")

    term: str
    explanation: str
    kind: ClaimKind
    sources: list[SourceReference]


class GroundedConcept(BaseModel):
    """A validated concept with supported examples."""

    model_config = ConfigDict(extra="forbid")

    title: str
    explanation: str
    kind: ClaimKind
    sources: list[SourceReference]
    examples: list[GroundedClaim]


class GroundedRelationship(BaseModel):
    """A validated relationship that the transcript supports."""

    model_config = ConfigDict(extra="forbid")

    source_concept: str
    target_concept: str
    description: str
    relationship_kind: RelationshipKind
    kind: ClaimKind
    sources: list[SourceReference]


class GroundedFormulaVariable(BaseModel):
    """A validated formula variable with optional source-stated metadata."""

    model_config = ConfigDict(extra="forbid")

    symbol: str
    description: str | None
    units: str | None
    sources: list[SourceReference]


class GroundedFormula(BaseModel):
    """A validated formula with clear transcription completeness status."""

    model_config = ConfigDict(extra="forbid")

    expression: str
    transcription_status: FormulaTranscriptionStatus
    uncertainty_note: str | None
    sources: list[SourceReference]
    variables: list[GroundedFormulaVariable]
    usage: list[GroundedClaim]


class GroundedExamRelevanceItem(BaseModel):
    """A validated, categorised exam-relevance observation."""

    model_config = ConfigDict(extra="forbid")

    text: str
    kind: ClaimKind
    sources: list[SourceReference]


class GroundedExamRelevance(BaseModel):
    """Separate categories prevent predictions becoming confirmed requirements."""

    model_config = ConfigDict(extra="forbid")

    explicit_hints: list[GroundedExamRelevanceItem]
    emphasized_topics: list[GroundedExamRelevanceItem]
    important_material: list[GroundedExamRelevanceItem]
    inferred_potential_relevance: list[GroundedExamRelevanceItem]


class LectureAnalysisContent(BaseModel):
    """Persisted, source-grounded lecture analysis payload."""

    model_config = ConfigDict(extra="forbid")

    overview: list[GroundedClaim]
    summary: list[GroundedClaim]
    topics: list[GroundedTopic]
    key_explanations: list[GroundedClaim]
    definitions: list[GroundedDefinition] = Field(default_factory=list)
    concepts: list[GroundedConcept] = Field(default_factory=list)
    relationships: list[GroundedRelationship] = Field(default_factory=list)
    formulas: list[GroundedFormula] = Field(default_factory=list)
    exam_relevance: GroundedExamRelevance = Field(
        default_factory=lambda: GroundedExamRelevance(
            explicit_hints=[],
            emphasized_topics=[],
            important_material=[],
            inferred_potential_relevance=[],
        )
    )


class LectureAnalysisResponse(LectureAnalysisContent):
    """Public representation of one immutable lecture-analysis run."""

    id: str
    lecture_id: str
    schema_version: str
    prompt_version: str
    llm_provider: str
    llm_model: str
    transcript_sha256: str
    source_segment_count: int = Field(ge=0)
    created_at: datetime

    @classmethod
    def from_domain(
        cls,
        analysis: LectureAnalysis,
        content: LectureAnalysisContent,
    ) -> "LectureAnalysisResponse":
        return cls(
            id=analysis.id,
            lecture_id=analysis.lecture_id,
            schema_version=analysis.schema_version,
            prompt_version=analysis.prompt_version,
            llm_provider=analysis.llm_provider,
            llm_model=analysis.llm_model,
            transcript_sha256=analysis.transcript_sha256,
            source_segment_count=analysis.source_segment_count,
            created_at=analysis.created_at,
            **content.model_dump(),
        )


class LectureAnalysisMetadataResponse(BaseModel):
    """Compact immutable-run metadata for the analysis history UI."""

    model_config = ConfigDict(extra="forbid")

    id: str
    lecture_id: str
    schema_version: str
    prompt_version: str
    llm_provider: str
    llm_model: str
    transcript_sha256: str
    source_segment_count: int = Field(ge=0)
    created_at: datetime

    @classmethod
    def from_domain(cls, analysis: LectureAnalysis) -> "LectureAnalysisMetadataResponse":
        return cls(
            id=analysis.id,
            lecture_id=analysis.lecture_id,
            schema_version=analysis.schema_version,
            prompt_version=analysis.prompt_version,
            llm_provider=analysis.llm_provider,
            llm_model=analysis.llm_model,
            transcript_sha256=analysis.transcript_sha256,
            source_segment_count=analysis.source_segment_count,
            created_at=analysis.created_at,
        )


class LectureAnalysisListResponse(BaseModel):
    """Immutable analysis-history records ordered newest first."""

    analyses: list[LectureAnalysisMetadataResponse]
    total: int = Field(ge=0)
