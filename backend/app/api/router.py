"""Top-level API v1 router aggregating feature route modules."""

from fastapi import APIRouter

from app.api.routes import health

api_router = APIRouter()
api_router.include_router(health.router)
