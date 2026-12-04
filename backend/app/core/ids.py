"""Opaque, prefixed identifiers used across the API."""

import uuid


def new_id(prefix: str) -> str:
    """Return a new opaque identifier such as ``usr_1f3c...``."""
    return f"{prefix}_{uuid.uuid4().hex}"
