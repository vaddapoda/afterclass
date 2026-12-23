"""Tests for structured, source-grounded lecture analysis."""

import json

import pytest
from fastapi.testclient import TestClient

from app.models.lecture import TranscriptSegment
from app.schemas.analysis import LectureAnalysisContent
from app.services.intelligence.analysis import LectureAnalysisService, _transcript_sha256
from app.services.intelligence.chunking import chunk_transcript
from app.services.intelligence.prompts import (
    LECTURE_ANALYSIS_PROMPT_VERSION,
    build_lecture_analysis_prompt,
)
from tests.conftest import FakeLLMProvider


def _wait_for_jobs(client: TestClient) -> None:
    runner = client.app.state.job_runner  # type: ignore[attr-defined]
    client.portal.call(runner.wait_until_idle)  # type: ignore[attr-defined]


def _create_completed_lecture(client: TestClient) -> str:
    response = client.post(
        "/api/v1/lectures?auto_transcribe=true",
        files={"file": ("analysis.wav", b"RIFF0000", "audio/wav")},
    )
    assert response.status_code == 201
    lecture_id = response.json()["id"]
    _wait_for_jobs(client)
    return lecture_id


def test_analysis_is_grounded_persisted_and_available_via_api(
    client: TestClient,
    fake_llm_provider: FakeLLMProvider,
) -> None:
    lecture_id = _create_completed_lecture(client)
    transcript = client.get(f"/api/v1/lectures/{lecture_id}/transcript").json()
    first_segment_id = transcript["segments"][0]["id"]
    second_segment_id = transcript["segments"][1]["id"]
    fake_llm_provider.content = fake_llm_provider.content.replace(
        "SOURCE_0", first_segment_id
    ).replace("SOURCE_1", second_segment_id)

    created = client.post(f"/api/v1/lectures/{lecture_id}/analysis")

    assert created.status_code == 201
    body = created.json()
    assert body["lecture_id"] == lecture_id
    assert body["prompt_version"] == LECTURE_ANALYSIS_PROMPT_VERSION
    assert body["llm_provider"] == "fake_llm"
    assert body["llm_model"] == "fake-analysis-model"
    assert body["source_segment_count"] == 2
    assert body["overview"][0]["kind"] == "explicit_statement"
    assert body["overview"][0]["sources"] == [
        {"segment_ids": [first_segment_id], "start_time": 0.0, "end_time": 3.5}
    ]
    assert body["summary"][0]["sources"] == [
        {"segment_ids": [second_segment_id], "start_time": 3.5, "end_time": 8.2}
    ]
    assert len(fake_llm_provider.calls) == 1
    assert fake_llm_provider.calls[0][2] == 0.0
    assert first_segment_id in fake_llm_provider.calls[0][0]

    latest = client.get(f"/api/v1/lectures/{lecture_id}/analysis")
    assert latest.status_code == 200
    assert latest.json() == body


def test_analysis_rejects_unknown_citations_without_persisting_result(
    client: TestClient,
    fake_llm_provider: FakeLLMProvider,
) -> None:
    lecture_id = _create_completed_lecture(client)
    fake_llm_provider.content = fake_llm_provider.content.replace(
        "SOURCE_0", "does-not-exist"
    ).replace("SOURCE_1", "does-not-exist")

    created = client.post(f"/api/v1/lectures/{lecture_id}/analysis")

    assert created.status_code == 422
    assert created.json()["error"]["code"] == "invalid_analysis_sources"
    latest = client.get(f"/api/v1/lectures/{lecture_id}/analysis")
    assert latest.status_code == 404
    assert latest.json()["error"]["code"] == "analysis_not_found"


def test_rerunning_analysis_creates_a_new_immutable_run(
    client: TestClient,
    fake_llm_provider: FakeLLMProvider,
) -> None:
    lecture_id = _create_completed_lecture(client)
    transcript = client.get(f"/api/v1/lectures/{lecture_id}/transcript").json()
    fake_llm_provider.content = fake_llm_provider.content.replace(
        "SOURCE_0", transcript["segments"][0]["id"]
    ).replace("SOURCE_1", transcript["segments"][1]["id"])

    first = client.post(f"/api/v1/lectures/{lecture_id}/analysis")
    second = client.post(f"/api/v1/lectures/{lecture_id}/analysis")

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] != second.json()["id"]
    latest = client.get(f"/api/v1/lectures/{lecture_id}/analysis")
    assert latest.json()["id"] == second.json()["id"]
    history = client.get(f"/api/v1/lectures/{lecture_id}/analyses")
    assert history.status_code == 200
    assert history.json()["total"] == 2
    assert [item["id"] for item in history.json()["analyses"]] == [
        second.json()["id"],
        first.json()["id"],
    ]
    first_run = client.get(f"/api/v1/lectures/{lecture_id}/analyses/{first.json()['id']}")
    assert first_run.status_code == 200
    assert first_run.json()["id"] == first.json()["id"]


def test_analysis_requires_completed_nonempty_transcript(client: TestClient) -> None:
    uploaded = client.post(
        "/api/v1/lectures",
        files={"file": ("pending.wav", b"RIFF0000", "audio/wav")},
    )

    response = client.post(f"/api/v1/lectures/{uploaded.json()['id']}/analysis")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "transcript_not_ready"


def test_invalid_json_analysis_output_is_not_persisted(
    client: TestClient, fake_llm_provider: FakeLLMProvider
) -> None:
    lecture_id = _create_completed_lecture(client)
    fake_llm_provider.content = "not JSON"

    created = client.post(f"/api/v1/lectures/{lecture_id}/analysis")

    assert created.status_code == 422
    assert created.json()["error"]["code"] == "invalid_analysis_output"


def test_prompt_preserves_chunk_segment_ids_and_forbids_model_timestamps() -> None:
    segments = [
        TranscriptSegment("segment-a", "lecture-a", 0, 1.0, 2.0, "First source."),
        TranscriptSegment("segment-b", "lecture-a", 1, 2.0, 3.0, "Second source."),
    ]

    prompt = build_lecture_analysis_prompt(chunk_transcript(segments))

    assert "segment-a, segment-b" in prompt
    assert "Do not include timestamps" in prompt
    assert '"segment_ids"' in prompt


def test_transcript_fingerprint_changes_when_the_source_changes() -> None:
    original = [TranscriptSegment("segment-a", "lecture-a", 0, 0.0, 2.0, "Original text.")]
    changed = [TranscriptSegment("segment-a", "lecture-a", 0, 0.0, 2.0, "Changed text.")]

    assert _transcript_sha256(original) != _transcript_sha256(changed)


def test_phase_3_3_payloads_remain_readable_with_empty_knowledge_fields() -> None:
    source = {"segment_ids": ["segment-a"], "start_time": 0.0, "end_time": 2.0}
    legacy_content = {
        "overview": [{"text": "Overview", "kind": "explicit_statement", "sources": [source]}],
        "summary": [{"text": "Summary", "kind": "explicit_statement", "sources": [source]}],
        "topics": [
            {
                "title": "Topic",
                "sources": [source],
                "subtopics": [],
                "claims": [],
            }
        ],
        "key_explanations": [],
    }

    parsed = LectureAnalysisContent.model_validate(legacy_content)

    assert parsed.definitions == []
    assert parsed.concepts == []
    assert parsed.relationships == []
    assert parsed.formulas == []
    assert parsed.exam_relevance.explicit_hints == []


def test_knowledge_extraction_is_grounded_and_preserves_uncertainty(
    client: TestClient,
    fake_llm_provider: FakeLLMProvider,
) -> None:
    lecture_id = _create_completed_lecture(client)
    transcript = client.get(f"/api/v1/lectures/{lecture_id}/transcript").json()
    first_id = transcript["segments"][0]["id"]
    second_id = transcript["segments"][1]["id"]
    payload = {
        "overview": [
            {
                "text": "The lecture begins an architecture discussion.",
                "kind": "explicit_statement",
                "sources": [{"segment_ids": [first_id]}],
            }
        ],
        "summary": [
            {
                "text": "The stated subject is modular monolith architecture.",
                "kind": "explicit_statement",
                "sources": [{"segment_ids": [second_id]}],
            }
        ],
        "topics": [
            {
                "title": "Modular monolith architecture",
                "sources": [{"segment_ids": [second_id]}],
                "subtopics": [],
                "claims": [],
            }
        ],
        "key_explanations": [],
        "definitions": [
            {
                "term": "modular monolith architecture",
                "explanation": "The lecturer names it as the topic being covered.",
                "kind": "explicit_statement",
                "sources": [{"segment_ids": [second_id]}],
            }
        ],
        "concepts": [
            {
                "title": "Architecture discussion",
                "explanation": "Architecture is introduced as the lecture subject.",
                "kind": "explicit_statement",
                "sources": [{"segment_ids": [second_id]}],
                "examples": [],
            }
        ],
        "relationships": [
            {
                "source_concept": "Architecture discussion",
                "target_concept": "Modular monolith architecture",
                "description": "The lecture identifies the latter as its architecture subject.",
                "relationship_kind": "other",
                "kind": "explicit_statement",
                "sources": [{"segment_ids": [second_id]}],
            }
        ],
        "formulas": [
            {
                "expression": "x = y",
                "transcription_status": "uncertain",
                "uncertainty_note": "This example only verifies status handling in the contract.",
                "sources": [{"segment_ids": [second_id]}],
                "variables": [
                    {
                        "symbol": "x",
                        "description": None,
                        "units": None,
                        "sources": [{"segment_ids": [second_id]}],
                    }
                ],
                "usage": [],
            }
        ],
        "exam_relevance": {
            "explicit_hints": [],
            "emphasized_topics": [],
            "important_material": [],
            "inferred_potential_relevance": [
                {
                    "text": "The architecture topic may merit review.",
                    "kind": "inference",
                    "sources": [{"segment_ids": [second_id]}],
                }
            ],
        },
    }
    fake_llm_provider.content = json.dumps(payload)

    created = client.post(f"/api/v1/lectures/{lecture_id}/analysis")

    assert created.status_code == 201
    content = created.json()
    assert content["definitions"][0]["term"] == "modular monolith architecture"
    assert content["concepts"][0]["sources"][0]["start_time"] == 3.5
    assert content["relationships"][0]["relationship_kind"] == "other"
    assert content["formulas"][0]["transcription_status"] == "uncertain"
    assert content["formulas"][0]["variables"][0]["units"] is None
    assert content["exam_relevance"]["inferred_potential_relevance"][0]["kind"] == "inference"


@pytest.mark.parametrize(
    "formula, exam_item",
    [
        (
            {
                "expression": "x = y",
                "transcription_status": "incomplete",
                "uncertainty_note": None,
                "sources": [{"segment_ids": ["segment-a"]}],
                "variables": [],
                "usage": [],
            },
            None,
        ),
        (
            None,
            {
                "text": "This is definitely on the exam.",
                "kind": "explicit_statement",
                "sources": [{"segment_ids": ["segment-a"]}],
            },
        ),
    ],
)
def test_knowledge_contract_rejects_unsafe_formula_and_exam_classification(
    formula: dict[str, object] | None,
    exam_item: dict[str, object] | None,
) -> None:
    output: dict[str, object] = {
        "overview": [
            {
                "text": "Claim",
                "kind": "explicit_statement",
                "sources": [{"segment_ids": ["segment-a"]}],
            }
        ],
        "summary": [
            {
                "text": "Claim",
                "kind": "explicit_statement",
                "sources": [{"segment_ids": ["segment-a"]}],
            }
        ],
        "topics": [
            {
                "title": "Topic",
                "sources": [{"segment_ids": ["segment-a"]}],
                "subtopics": [],
                "claims": [],
            }
        ],
        "key_explanations": [],
        "formulas": [formula] if formula else [],
        "exam_relevance": {
            "explicit_hints": [],
            "emphasized_topics": [],
            "important_material": [],
            "inferred_potential_relevance": [exam_item] if exam_item else [],
        },
    }
    segments = [TranscriptSegment("segment-a", "lecture-a", 0, 0.0, 2.0, "A source.")]

    with pytest.raises(Exception) as exc:
        LectureAnalysisService._validate_and_ground(json.dumps(output), segments)

    assert getattr(exc.value, "code", None) == "invalid_analysis_output"


@pytest.mark.parametrize(
    "output",
    [
        {"overview": [], "summary": [], "topics": [], "key_explanations": []},
        {
            "overview": [
                {
                    "text": "Claim",
                    "kind": "explicit_statement",
                    "sources": [{"segment_ids": ["segment-a"]}],
                    "unexpected": True,
                }
            ],
            "summary": [],
            "topics": [],
            "key_explanations": [],
        },
    ],
)
def test_structural_validation_rejects_incomplete_or_extra_model_fields(
    output: dict[object, object],
) -> None:
    segments = [TranscriptSegment("segment-a", "lecture-a", 0, 0.0, 2.0, "A source.")]

    with pytest.raises(Exception) as exc:
        LectureAnalysisService._validate_and_ground(json.dumps(output), segments)

    assert getattr(exc.value, "code", None) == "invalid_analysis_output"
