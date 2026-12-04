"""Administration: users, import history, and the demo seed."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ApiError
from app.core.roles import Role
from app.core.security import hash_password, require_roles
from app.db.session import get_db
from app.models.imports import ImportBatch
from app.models.user import User
from app.schemas.admin import TwoFactorResetResponse, UserCreate, UserRead, UserUpdate
from app.schemas.attendance import ImportBatchRead
from app.schemas.imports import ImportList
from app.seed import seed_database
from app.services import audit, two_factor
from app.services.pagination import paginate

router = APIRouter(prefix="/admin", tags=["admin"])

AdminUser = Annotated[User, Depends(require_roles(Role.ADMIN.value))]


@router.get("/users", response_model=list[UserRead])
def list_users(admin: AdminUser, db: Annotated[Session, Depends(get_db)]) -> list[UserRead]:
    """List staff accounts and their roles."""
    users = db.scalars(select(User).order_by(User.email.asc()))
    return [UserRead.model_validate(user) for user in users]


@router.post("/users", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    admin: AdminUser,
    db: Annotated[Session, Depends(get_db)],
) -> UserRead:
    """Create a staff account."""
    email = payload.email.lower()
    if db.scalar(select(User).where(func.lower(User.email) == email)) is not None:
        raise ApiError(
            status.HTTP_409_CONFLICT,
            "conflict",
            "An account with this email already exists.",
        )

    user = User(
        name=payload.name,
        email=email,
        password_hash=hash_password(payload.password),
        role=payload.role.value,
        is_active=True,
        two_factor_required=payload.two_factor_required,
    )
    db.add(user)
    db.flush()
    audit.record(
        db,
        actor=admin,
        entity_type="user",
        entity_id=user.id,
        action="created",
        after={
            "email": user.email,
            "role": user.role,
            "two_factor_required": user.two_factor_required,
        },
    )
    db.commit()
    return UserRead.model_validate(user)


@router.patch("/users/{user_id}", response_model=UserRead)
def update_user(
    user_id: str,
    payload: UserUpdate,
    admin: AdminUser,
    db: Annotated[Session, Depends(get_db)],
) -> UserRead:
    """Change a staff member's role or active status."""
    user = db.get(User, user_id)
    if user is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "not_found", "User not found.")

    before = {
        "role": user.role,
        "is_active": user.is_active,
        "two_factor_required": user.two_factor_required,
    }
    if payload.role is not None:
        user.role = payload.role.value
    if payload.is_active is not None:
        if user.id == admin.id and not payload.is_active:
            raise ApiError(
                status.HTTP_409_CONFLICT,
                "conflict",
                "An administrator cannot deactivate their own account.",
            )
        user.is_active = payload.is_active
    if payload.two_factor_required is not None:
        user.two_factor_required = payload.two_factor_required

    after = {
        "role": user.role,
        "is_active": user.is_active,
        "two_factor_required": user.two_factor_required,
    }
    audit.record(
        db,
        actor=admin,
        entity_type="user",
        entity_id=user.id,
        action="updated",
        before=before,
        after=after,
    )
    db.commit()
    return UserRead.model_validate(user)


@router.post("/users/{user_id}/2fa/reset", response_model=TwoFactorResetResponse)
def reset_user_two_factor(
    user_id: str,
    admin: AdminUser,
    db: Annotated[Session, Depends(get_db)],
) -> TwoFactorResetResponse:
    """Clear a user's TOTP device so they can enroll again."""
    user = db.get(User, user_id)
    if user is None:
        raise ApiError(status.HTTP_404_NOT_FOUND, "not_found", "User not found.")

    before = user.two_factor_snapshot()
    two_factor.reset_user(user)
    audit.record(
        db,
        actor=admin,
        entity_type="user",
        entity_id=user.id,
        action="two_factor_reset",
        before=before,
        after=user.two_factor_snapshot(),
    )
    db.commit()
    return TwoFactorResetResponse(
        user_id=user.id,
        totp_enabled=user.totp_enabled,
        two_factor_required=user.two_factor_required,
    )


@router.get("/imports", response_model=ImportList)
def list_imports(
    admin: AdminUser,
    db: Annotated[Session, Depends(get_db)],
    kind: Annotated[str | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> ImportList:
    """Return the attendance and timetable import history."""
    statement = select(ImportBatch)
    if kind:
        statement = statement.where(ImportBatch.kind == kind)
    statement = statement.order_by(ImportBatch.created_at.desc())
    items, total = paginate(db, statement, page, page_size)
    return ImportList(
        items=[ImportBatchRead.model_validate(item) for item in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.post("/seed", response_model=dict[str, int])
def reseed_demo_data(admin: AdminUser, db: Annotated[Session, Depends(get_db)]) -> dict[str, int]:
    """Rebuild the synthetic demo dataset. Development environments only."""
    if not settings.is_development or not settings.seed_endpoint_enabled:
        raise ApiError(
            status.HTTP_403_FORBIDDEN,
            "forbidden",
            "The demo seed endpoint is disabled outside development.",
        )

    db.rollback()
    counts = seed_database(db, reset=True)
    db.commit()
    return counts
