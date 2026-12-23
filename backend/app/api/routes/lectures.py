"""HTTP endpoints for lecture audio ingestion, transcription jobs, and transcripts."""

from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile

from app.schemas.analysis import LectureAnalysisListResponse, LectureAnalysisResponse
from app.schemas.lecture import (
    DeleteLectureResponse,
    LectureListResponse,
    LectureResponse,
    TranscriptionJobResponse,
    TranscriptResponse,
    TranscriptSegmentResponse,
)
from app.services.intelligence.analysis import LectureAnalysisService
from app.services.lectures import LectureService

router = APIRouter(prefix="/lectures", tags=["lectures"])


def get_lecture_service(request: Request) -> LectureService:
    """Resolve the shared LectureService attached to FastAPI app state."""
    return request.app.state.lecture_service


LectureServiceDep = Annotated[LectureService, Depends(get_lecture_service)]


def get_lecture_analysis_service(request: Request) -> LectureAnalysisService:
    """Resolve the shared analysis service attached to FastAPI app state."""
    return request.app.state.lecture_analysis_service


LectureAnalysisServiceDep = Annotated[
    LectureAnalysisService,
    Depends(get_lecture_analysis_service),
]


@router.post(
    "",
    response_model=LectureResponse,
    status_code=HTTPStatus.CREATED,
    summary="Upload lecture audio",
    description=(
        "Streams a lecture audio file (MP3, WAV, M4A, WebM) to local storage, "
        "records metadata, and optionally queues local transcription."
    ),
)
async def upload_lecture(
    service: LectureServiceDep,
    file: Annotated[UploadFile, File(description="Lecture audio file to ingest.")],
    auto_transcribe: Annotated[
        bool,
        Query(description="Queue transcription immediately after upload."),
    ] = False,
) -> LectureResponse:
    try:
        lecture = await service.upload_lecture(file, auto_transcribe=auto_transcribe)
    finally:
        await file.close()
    return LectureResponse.from_domain(lecture)


@router.get(
    "",
    response_model=LectureListResponse,
    summary="List uploaded lectures",
)
async def list_lectures(service: LectureServiceDep) -> LectureListResponse:
    lectures = await service.list_lectures()
    items = [LectureResponse.from_domain(item) for item in lectures]
    return LectureListResponse(lectures=items, total=len(items))


@router.get(
    "/{lecture_id}",
    response_model=LectureResponse,
    summary="Get lecture metadata and processing status",
)
async def get_lecture(lecture_id: str, service: LectureServiceDep) -> LectureResponse:
    lecture = await service.get_lecture(lecture_id)
    return LectureResponse.from_domain(lecture)


@router.post(
    "/{lecture_id}/transcribe",
    response_model=TranscriptionJobResponse,
    status_code=HTTPStatus.ACCEPTED,
    summary="Start or retry lecture transcription",
)
async def start_transcription(
    lecture_id: str,
    service: LectureServiceDep,
) -> TranscriptionJobResponse:
    lecture = await service.start_transcription(lecture_id)
    return TranscriptionJobResponse(
        lecture=LectureResponse.from_domain(lecture),
        message="Transcription job queued.",
    )


@router.get(
    "/{lecture_id}/transcript",
    response_model=TranscriptResponse,
    summary="Get timestamped transcript for a completed lecture",
)
async def get_transcript(lecture_id: str, service: LectureServiceDep) -> TranscriptResponse:
    lecture, segments = await service.get_transcript(lecture_id)
    segment_dtos = [TranscriptSegmentResponse.from_domain(seg) for seg in segments]
    full_text = " ".join(seg.text for seg in segments)
    return TranscriptResponse(
        lecture_id=lecture.id,
        status=lecture.status,
        stt_provider=lecture.stt_provider,
        transcription_model=lecture.transcription_model,
        language=lecture.language,
        duration_seconds=lecture.duration_seconds,
        segments=segment_dtos,
        full_text=full_text,
    )


@router.post(
    "/{lecture_id}/analysis",
    response_model=LectureAnalysisResponse,
    status_code=HTTPStatus.CREATED,
    summary="Generate source-grounded lecture analysis",
    description=(
        "Generates and persists a new immutable analysis run from a completed transcript. "
        "Each source timestamp is derived from cited transcript segments."
    ),
)
async def create_analysis(
    lecture_id: str,
    service: LectureAnalysisServiceDep,
) -> LectureAnalysisResponse:
    return await service.create_analysis(lecture_id)


@router.get(
    "/{lecture_id}/analysis",
    response_model=LectureAnalysisResponse,
    summary="Get latest source-grounded lecture analysis",
)
async def get_latest_analysis(
    lecture_id: str,
    service: LectureAnalysisServiceDep,
) -> LectureAnalysisResponse:
    return await service.get_latest_analysis(lecture_id)


@router.get(
    "/{lecture_id}/analyses",
    response_model=LectureAnalysisListResponse,
    summary="List immutable lecture-analysis runs",
)
async def list_analyses(
    lecture_id: str,
    service: LectureAnalysisServiceDep,
) -> LectureAnalysisListResponse:
    return await service.list_analyses(lecture_id)


@router.get(
    "/{lecture_id}/analyses/{analysis_id}",
    response_model=LectureAnalysisResponse,
    summary="Get one immutable lecture-analysis run",
)
async def get_analysis(
    lecture_id: str,
    analysis_id: str,
    service: LectureAnalysisServiceDep,
) -> LectureAnalysisResponse:
    return await service.get_analysis(lecture_id, analysis_id)


@router.delete(
    "/{lecture_id}",
    response_model=DeleteLectureResponse,
    summary="Delete a lecture and its local audio file",
)
async def delete_lecture(lecture_id: str, service: LectureServiceDep) -> DeleteLectureResponse:
    await service.delete_lecture(lecture_id)
    return DeleteLectureResponse(deleted=True, lecture_id=lecture_id)
