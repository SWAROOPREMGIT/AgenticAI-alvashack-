"""Version 1 of the public API."""

from fastapi import APIRouter

from app.ai.contract_router import router as ai_contract_router
from app.ai.router import router as ai_router
from app.api.v1 import admin, approvals, attendance, audit, auth, resources, timetable

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(approvals.router)
api_router.include_router(attendance.router)
api_router.include_router(timetable.router)
api_router.include_router(resources.router)
api_router.include_router(audit.router)
api_router.include_router(admin.router)
api_router.include_router(ai_router)
api_router.include_router(ai_contract_router)
