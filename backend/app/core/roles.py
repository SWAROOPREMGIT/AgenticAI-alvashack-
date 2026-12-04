"""Roles, suggestion types, and the permission matrix.

The decision matrix mirrors ``docs/privacy.md`` section 5. Teachers can view
their own assigned items but cannot decide any suggestion type.
"""

from enum import StrEnum


class Role(StrEnum):
    """Roles recognised by the platform."""

    ADMIN = "admin"
    COORDINATOR = "coordinator"
    COUNSELOR = "counselor"
    TEACHER = "teacher"


class SuggestionType(StrEnum):
    """Suggestion categories handled by the shared approval workflow."""

    ATTENDANCE_WARNING = "attendance_warning"
    SUBSTITUTION = "substitution"
    RESOURCE_CLASH = "resource_clash"
    PARENT_MESSAGE = "parent_message"
    PARENT_QUERY_TRIAGE = "parent_query_triage"
    DIGEST_ITEM = "digest_item"


class SuggestionStatus(StrEnum):
    """Lifecycle states of a suggestion."""

    PENDING = "pending"
    APPROVED = "approved"
    EDITED = "edited"
    REJECTED = "rejected"
    EXECUTED = "executed"


#: Roles allowed to decide a suggestion of each type.
DECISION_ROLES: dict[SuggestionType, frozenset[Role]] = {
    SuggestionType.ATTENDANCE_WARNING: frozenset({Role.ADMIN, Role.COORDINATOR, Role.COUNSELOR}),
    SuggestionType.SUBSTITUTION: frozenset({Role.ADMIN, Role.COORDINATOR}),
    SuggestionType.RESOURCE_CLASH: frozenset({Role.ADMIN, Role.COORDINATOR}),
    SuggestionType.PARENT_MESSAGE: frozenset({Role.ADMIN, Role.COORDINATOR, Role.COUNSELOR}),
    SuggestionType.PARENT_QUERY_TRIAGE: frozenset({Role.ADMIN, Role.COORDINATOR, Role.COUNSELOR}),
    SuggestionType.DIGEST_ITEM: frozenset({Role.ADMIN, Role.COORDINATOR}),
}

#: Roles that may read the full audit log. Counselors see only their own events.
AUDIT_READ_ROLES: frozenset[Role] = frozenset({Role.ADMIN, Role.COORDINATOR, Role.COUNSELOR})


def roles_for(suggestion_type: str) -> frozenset[Role]:
    """Return the roles allowed to decide a suggestion type."""
    try:
        return DECISION_ROLES[SuggestionType(suggestion_type)]
    except ValueError:
        return frozenset({Role.ADMIN})


def can_decide(role: str, suggestion_type: str) -> bool:
    """Return True when the role may decide the given suggestion type."""
    try:
        parsed_role = Role(role)
    except ValueError:
        return False
    return parsed_role in roles_for(suggestion_type)
