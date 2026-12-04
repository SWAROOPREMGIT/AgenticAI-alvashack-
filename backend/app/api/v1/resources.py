"""Room and resource read endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import CurrentUser
from app.db.session import get_db
from app.models.school import Room
from app.schemas.timetable import RoomList, RoomRead

router = APIRouter(prefix="/resources", tags=["resources"])


@router.get("/rooms", response_model=RoomList)
def list_rooms(user: CurrentUser, db: Annotated[Session, Depends(get_db)]) -> RoomList:
    """List rooms and their resources."""
    rooms = sorted(db.scalars(select(Room)), key=lambda room: room.external_id)
    return RoomList(items=[RoomRead.model_validate(room) for room in rooms])
