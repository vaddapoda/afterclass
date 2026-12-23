"""Schemas for service health and readiness endpoints."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

HealthState = Literal["ok", "degraded", "unavailable"]


class LivenessResponse(BaseModel):
    """Minimal payload returned by the root liveness probe."""

    status: Literal["ok"] = Field(default="ok", description="Process liveness indicator.")


class DependencyStatus(BaseModel):
    """Health report for a single downstream dependency."""

    status: HealthState
    detail: str | None = None


class HealthResponse(BaseModel):
    """Structured health check response for the versioned API."""

    status: HealthState = Field(..., description="Overall service health state.")
    service: str = Field(..., description="Service name.")
    version: str = Field(..., description="Semantic API version.")
    environment: str = Field(..., description="Active runtime environment.")
    timestamp: datetime = Field(..., description="UTC timestamp when the check ran.")
    checks: dict[str, DependencyStatus] = Field(
        default_factory=dict,
        description="Per-dependency readiness checks (populated as integrations are added).",
    )
