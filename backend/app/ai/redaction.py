"""PII redaction pipeline.

Detects and tokenizes sensitive values before any provider call, then restores
tokens in local responses. The redaction map stays local and is never sent to
providers.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Ordered to avoid partial overlaps (email before generic id-like patterns).
_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("PHONE", re.compile(r"\b(?:\+?\d[\d\s().-]{7,}\d)\b")),
    # Common IDs like STU-001, STF_12, USR123, CLS-8A (prefix + digits/letters)
    (
        "ID",
        re.compile(
            r"\b(?:STU|STF|USR|CLS|ADM|TCH|stu|stf|usr|cls|adm|tch)[-_]?[A-Za-z0-9]+\b"
        ),
    ),
    # Simple address-like fragments (number + street word) - conservative
    (
        "ADDRESS",
        re.compile(
            r"\b\d{1,5}\s+[A-Za-z][A-Za-z\s]{1,30}\s"
            r"(?:Street|St\.?|Road|Rd\.?|Avenue|Ave\.?|Lane|Ln\.?|Block|Blk\.?|Nagar|Layout)\b",
            re.IGNORECASE,
        ),
    ),
]


# Name detection is context-sensitive. We redact values passed explicitly as
# known names/labels and also common "Name: ..." patterns.
_NAME_FIELD_PATTERN = re.compile(
    r"(?P<label>\b(?:Name|Student|Parent|Guardian|Teacher|Staff|Counselor|Coordinator)\s*:\s*)"
    r"(?P<value>[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,3})"
)


@dataclass
class RedactionResult:
    """Result of a redaction pass."""

    redacted_text: str
    token_map: dict[str, str] = field(default_factory=dict)
    categories: list[str] = field(default_factory=list)

    @property
    def applied(self) -> bool:
        return bool(self.token_map)


class RedactionPipeline:
    """Tokenize PII in text and restore it after provider responses.

    Usage:
        pipeline = RedactionPipeline()
        redacted = pipeline.redact(text, known_names=["Ravi Kumar"])
        # send redacted.redacted_text to provider
        restored = pipeline.restore(provider_text, redacted.token_map)
    """

    def redact(self, text: str, known_names: list[str] | None = None) -> RedactionResult:
        """Return redacted text and a local token map.

        `known_names` should include any person names known from structured data
        (student/parent/staff names) so they are redacted even without labels.
        """
        if not text:
            return RedactionResult(redacted_text=text)

        token_map: dict[str, str] = {}
        categories: set[str] = set()
        counters: dict[str, int] = {}
        redacted = text

        def _token(category: str, value: str) -> str:
            # Reuse token for identical values (stable within one redaction).
            for existing_token, existing_value in token_map.items():
                if existing_value == value:
                    return existing_token
            counters[category] = counters.get(category, 0) + 1
            tok = f"[{category}_{counters[category]}]"
            token_map[tok] = value
            categories.add(category)
            return tok

        # 1) Known names (longest first to avoid partial masking).
        for name in sorted(set(known_names or []), key=len, reverse=True):
            name = name.strip()
            if len(name) < 2:
                continue
            pattern = re.compile(rf"\b{re.escape(name)}\b", re.IGNORECASE)
            if pattern.search(redacted):
                redacted = pattern.sub(_token("NAME", name), redacted)

        # 2) Labeled names like "Parent: Anita Rao"
        def _name_repl(match: re.Match[str]) -> str:
            value = match.group("value")
            return f"{match.group('label')}{_token('NAME', value)}"

        redacted = _NAME_FIELD_PATTERN.sub(_name_repl, redacted)

        # 3) Pattern-based PII.
        for category, pattern in _PATTERNS:
            def _repl(match: re.Match[str], cat: str = category) -> str:
                return _token(cat, match.group(0))

            redacted = pattern.sub(_repl, redacted)

        return RedactionResult(
            redacted_text=redacted,
            token_map=token_map,
            categories=sorted(categories),
        )

    @staticmethod
    def restore(text: str, token_map: dict[str, str]) -> str:
        """Restore tokens to original values in a provider response."""
        if not text or not token_map:
            return text
        restored = text
        for token, value in token_map.items():
            restored = restored.replace(token, value)
        return restored

    @staticmethod
    def contains_raw_pii(text: str, values: list[str]) -> list[str]:
        """Return any raw PII values still present in text.

        Useful for leak tests and runtime guards.
        """
        leaks: list[str] = []
        lowered = text.lower()
        for value in values:
            if value and value.lower() in lowered:
                leaks.append(value)
        return leaks
