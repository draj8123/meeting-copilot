from fastapi import APIRouter
from src.presentation.api.endpoints.meeting import router as meeting_router
from src.presentation.api.endpoints.ingest import router as ingest_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(meeting_router)
api_router.include_router(ingest_router)
