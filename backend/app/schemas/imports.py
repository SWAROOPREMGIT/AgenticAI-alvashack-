"""Import history response models."""

from pydantic import BaseModel

from app.schemas.attendance import ImportBatchRead


class ImportList(BaseModel):
    """Paginated import history."""

    items: list[ImportBatchRead]
    page: int
    page_size: int
    total: int
