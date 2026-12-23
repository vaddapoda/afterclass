"""Health-check endpoints for liveness monitoring and API diagnostics."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Check API health",
    description=(
        "Returns service status and metadata. Dependency checks (PostgreSQL, Qdrant, "
        "model providers) will be added here as those integrations are introduced."
    ),
)
async def get_health(settings: Annotated[Settings, Depends(get_settings)]) -> HealthResponse:
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=datetime.now(tz=UTC),
        checks={},
    )
