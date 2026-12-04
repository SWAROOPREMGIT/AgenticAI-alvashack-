"""LLM provider interface and implementations.

Default is a deterministic offline mock provider (no network, no key).
An optional OpenAI-compatible provider is available when configured.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.core.config import settings


class ProviderError(RuntimeError):
    """Raised when a provider cannot fulfill a request."""


class LLMProvider(Protocol):
    """Interface for text generation providers."""

    name: str

    def generate(self, prompt: str, *, context: dict[str, Any] | None = None) -> str:
        """Generate a text response for a prompt."""


@dataclass
class MockProvider:
    """Deterministic offline provider.

    It derives responses from the prompt/context so the same input yields the
    same output. It never performs network calls.
    """

    name: str = "mock"

    def generate(self, prompt: str, *, context: dict[str, Any] | None = None) -> str:
        context = context or {}
        kind = str(context.get("kind", "generic"))
        if kind == "parent_message":
            return self._parent_message(context)
        if kind == "intervention":
            return self._intervention(context)
        if kind == "triage":
            return self._triage(context)
        # Generic deterministic fallback.
        digest = hashlib.sha256(
            json.dumps({"prompt": prompt, "context": context}, sort_keys=True).encode("utf-8")
        ).hexdigest()[:12]
        return f"[mock:{kind}:{digest}] {prompt.strip()[:200]}"

    @staticmethod
    def _parent_message(context: dict[str, Any]) -> str:
        language = context.get("language", "en")
        intent = context.get("intent", "general_update")
        student = context.get("student_name", "[Student name]")
        parent = context.get("parent_name", "[Parent name]")
        facts = context.get("facts", "we would like to discuss a school matter")
        contact = context.get("contact", "the school office")
        templates = {
            "en": (
                f"Dear {parent},\n\n"
                f"We noticed that {student} {facts}. "
                "We would like to understand how we can support regular progress and wellbeing. "
                f"Please contact {contact} to arrange a short conversation at a convenient time. "
                "We appreciate your support and are here to help.\n\n"
                "Thank you,\nSchool Office"
            ),
            "kn": (
                f"ನಮಸ್ಕಾರ, {parent} ಅವರನ್ನು,\n\n"
                f"ನಿಮ್ಮ ಮಗುವಾದ {student} {facts} ಎಂದು ನಾವು ಗಮನಿಸಿದ್ದೇವೆ. "
                "ನಿಯಮಿತ ಪ್ರಗತಿ ಮತ್ತು ಕಲ್ಯಾಣಕ್ಕೆ ನಾವು ಹೇಗೆ ಸಹಾಯ ಮಾಡಬಹುದು ಎಂದು ತಿಳಿಯಲು ನಾವು ಬಯಸುತ್ತೇವೆ. "
                f"ದಯವಿಟ್ಟು ನಿಮಗೆ ಅನುಕೂಲವಾದ ಸಮಯದಲ್ಲಿ ಒಂದು ಸಣ್ಣ ಸಂಭಾಷಣೆಯನ್ನು ವ್ಯವಸ್ಥೆ ಮಾಡಲು {contact} ಅನ್ನು ಸಂಪರ್ಕಿಸಿ. "  # noqa: E501
                "ನಿಮ್ಮ ಸಹಕಾರಕ್ಕೆ ಧನ್ಯವಾದಗಳು, ನಾವು ಸಹಾಯ ಮಾಡಲು ಇಲ್ಲಿದ್ದೇವೆ.\n\n"
                "ಧನ್ಯವಾದಗಳು,\nಶಾಲಾ ಕಚೇರಿ"
            ),
            "hi": (
                f"नमस्ते, {parent} जी,\n\n"
                f"हमने देखा है कि आपका बच्चा {student} {facts}। "
                "हम यह समझना चाहते हैं कि नियमित प्रगति और भलाई के लिए हम कैसे सहायता कर सकते हैं। "
                f"कृपया सुविधाजनक समय पर एक छोटी बातचीत की व्यवस्था करने के लिए {contact} से संपर्क करें। "
                "आपके सहयोग के लिए धन्यवाद, हम सहायता के लिए यहाँ हैं।\n\n"
                "धन्यवाद,\nविद्यालय कार्यालय"
            ),
        }
        # Keep intent in output for deterministic traceability.
        text = templates.get(language, templates["en"])
        return f"{text}\n\n[intent:{intent}]"

    @staticmethod
    def _intervention(context: dict[str, Any]) -> str:
        level = context.get("level", "watch")
        suggestions = {
            "watch": "Teacher check-in within 2 school days; monitor attendance for 5 school days.",
            "elevated": (
                "Counselor review within 1 school day; prepare a parent follow-up draft; "
                "create an attendance support plan."
            ),
            "critical": (
                "Same-day counselor contact; notify administrator; prepare a parent message draft; "
                "offer a re-entry support meeting."
            ),
        }
        return suggestions.get(level, suggestions["watch"])

    @staticmethod
    def _triage(context: dict[str, Any]) -> str:
        category = context.get("category", "UNCLEAR")
        priority = context.get("priority", "P2")
        owner = context.get("owner", "admin")
        return (
            f"Category: {category}. Priority: {priority}. Suggested owner: {owner}. "
            "Rationale: classified from redacted query signals using the documented taxonomy."
        )


@dataclass
class OpenAICompatibleProvider:
    """Optional OpenAI-compatible provider.

    This provider is only constructed when explicitly configured. It uses the
    standard chat completions endpoint via `httpx` to avoid adding an SDK
    dependency. Network/API failures raise ProviderError for the caller to
    handle via fallback.
    """

    api_key: str
    model: str
    base_url: str = "https://api.openai.com/v1"
    name: str = "openai-compatible"
    timeout_seconds: float = 20.0

    def generate(self, prompt: str, *, context: dict[str, Any] | None = None) -> str:
        try:
            import httpx
        except Exception as exc:  # pragma: no cover - dependency/ env specific
            raise ProviderError("httpx is required for the hosted provider") from exc

        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a school operations assistant. Follow instructions, "
                        "do not invent facts, and never include PII beyond provided tokens."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
        }
        if context:
            payload["messages"][0]["content"] += (
                "\nContext (redacted JSON): " + json.dumps(context, ensure_ascii=False)
            )

        url = self.base_url.rstrip("/") + "/chat/completions"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                response = client.post(url, json=payload, headers=headers)
                response.raise_for_status()
                data = response.json()
        except Exception as exc:
            raise ProviderError(f"Hosted provider request failed: {exc}") from exc

        try:
            return data["choices"][0]["message"]["content"].strip()
        except Exception as exc:
            raise ProviderError("Hosted provider returned an unexpected response shape") from exc


@dataclass
class CachedProvider:
    """Small in-memory cache wrapper to avoid repeated provider calls."""

    inner: LLMProvider
    _cache: dict[str, str] = field(default_factory=dict)

    @property
    def name(self) -> str:
        return getattr(self.inner, "name", "cached")

    def generate(self, prompt: str, *, context: dict[str, Any] | None = None) -> str:
        key = hashlib.sha256(
            json.dumps({"prompt": prompt, "context": context or {}}, sort_keys=True).encode(
                "utf-8"
            )
        ).hexdigest()
        if key in self._cache:
            return self._cache[key]
        value = self.inner.generate(prompt, context=context)
        self._cache[key] = value
        return value


def get_provider() -> LLMProvider:
    """Return the configured provider.

    Defaults to MockProvider. The hosted provider is opt-in and requires an API
    key and model name.
    """
    provider_name = (settings.llm_provider or "mock").lower().strip()
    if provider_name == "mock":
        return CachedProvider(MockProvider())

    if provider_name in {"openai", "openai-compatible"}:
        if not settings.llm_api_key or not settings.llm_model:
            # Safe fallback to mock when not fully configured.
            return CachedProvider(MockProvider())
        return CachedProvider(
            OpenAICompatibleProvider(
                api_key=settings.llm_api_key,
                model=settings.llm_model,
                base_url=settings.llm_base_url or "https://api.openai.com/v1",
            )
        )

    # Unknown provider -> deterministic safe default.
    return CachedProvider(MockProvider())
