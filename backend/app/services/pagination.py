"""Pagination helpers shared by list endpoints."""

from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

MAX_PAGE_SIZE = 100


def paginate(
    db: Session, statement: Select[Any], page: int, page_size: int
) -> tuple[list[Any], int]:
    """Return one page of rows plus the total row count."""
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    offset = (page - 1) * page_size
    rows = list(db.scalars(statement.offset(offset).limit(page_size)).all())
    return rows, total
