"""Parent communication drafting and query triage.

Drafts use safe templates and redaction-aware context. Triage is deterministic
and rule-based for the demo (no raw PII sent to providers).
"""

from __future__ import annotations

from typing import Any

from app.ai.explanations import build_explanation
from app.ai.redaction import RedactionPipeline

ALLOWED_LANGUAGES = {"en", "kn", "hi"}
ALLOWED_INTENTS = {
    "attendance_follow_up",
    "meeting_request",
    "fee_reminder",
    "behaviour_discussion",
    "academic_progress",
    "health_follow_up",
    "general_update",
}


def _safe_facts(context: dict[str, Any]) -> str:
    # Only use non-identifying facts.
    intent = context.get("intent", "general_update")
    if intent == "attendance_follow_up":
        absences = context.get("absences")
        window = context.get("window_days")
        if isinstance(absences, int) and isinstance(window, int):
            return f"was absent on {absences} of the last {window} school days"
        return "has had recent absences from class"
    if intent == "meeting_request":
        return "we would like to discuss a school matter"
    if intent == "fee_reminder":
        return "there is a fee-related matter that needs your attention"
    if intent == "behaviour_discussion":
        return "there was a classroom matter we would like to discuss"
    if intent == "academic_progress":
        return "we would like to discuss recent academic progress"
    if intent == "health_follow_up":
        return "we would like to follow up on a health and safety matter"
    return "we would like to share an update"


def draft_parent_message(
    *,
    intent: str,
    language: str,
    context: dict[str, Any] | None = None,
    known_names: list[str] | None = None,
    provider: Any | None = None,
) -> dict[str, Any]:
    """Create a parent-message draft with redaction metadata.

    The provider (if given) receives only redacted context. Output is a local
    draft payload; no message is sent.
    """
    context = dict(context or {})
    if intent not in ALLOWED_INTENTS:
        intent = "general_update"
    if language not in ALLOWED_LANGUAGES:
        language = "en"

    pipeline = RedactionPipeline()
    # Build safe context (no raw names/contacts). Names are passed separately for redaction.
    safe_context = {
        "kind": "parent_message",
        "intent": intent,
        "language": language,
        "facts": _safe_facts({"intent": intent, **context}),
        "student_name": "[Student name]",
        "parent_name": "[Parent name]",
        "contact": "the school office",
    }

    # Redact any accidental PII in prompt/context values.
    prompt = (
        f"Draft a {language} parent message for intent {intent}. "
        f"Facts: {safe_context['facts']}. "
        "Use respectful, factual, supportive tone. No diagnosis, no threats."
    )
    redacted_prompt = pipeline.redact(prompt, known_names=known_names)
    redacted_context_result = pipeline.redact(
        str(safe_context), known_names=known_names
    )

    body: str
    used_fallback = False
    provider_name = "template"
    model = None
    if provider is not None:
        try:
            # Only redacted content goes out.
            provider_context = dict(safe_context)
            provider_context["facts"] = pipeline.redact(
                safe_context["facts"], known_names=known_names
            ).redacted_text
            raw = provider.generate(redacted_prompt.redacted_text, context=provider_context)
            # Restore not needed because we never sent real PII; keep safe.
            body = raw
            provider_name = getattr(provider, "name", "provider")
        except Exception:
            body = MockParentFallback().render(
                language=language, intent=intent, facts=safe_context["facts"]
            )
            used_fallback = True
            provider_name = "fallback-template"
    else:
        body = MockParentFallback().render(
            language=language, intent=intent, facts=safe_context["facts"]
        )
        used_fallback = True

    # Guard: ensure no raw known names leaked into body.
    if known_names:
        leaks = RedactionPipeline.contains_raw_pii(body, known_names)
        for leak in leaks:
            body = body.replace(leak, "[REDACTED]")

    subject = SUBJECTS.get(language, SUBJECTS["en"]).get(intent, SUBJECTS["en"][intent])
    char_count = len(body)
    review_status = "draft" if language in {"kn", "hi"} else "draft"
    explanation = build_explanation(
        "parent_message",
        {
            "intent": intent,
            "language": language,
            "source": context.get("linked_suggestion_id") or "staff review",
            "linked_suggestion_id": context.get("linked_suggestion_id"),
        },
    )
    return {
        "intent": intent,
        "language": language,
        "subject": subject,
        "body": body,
        "char_count": char_count,
        "template_id": f"parent_{intent}_v1",
        "translation_status": review_status,
        "send_channel": "mock",
        "linked_suggestion_id": context.get("linked_suggestion_id"),
        "context": {
            k: v for k, v in context.items() if k in {"absences", "window_days", "date"}
        },
        "redaction": {
            "applied": (
                redacted_prompt.applied
                or redacted_context_result.applied
                or bool(known_names)
            ),
            "categories": sorted(
                set(redacted_prompt.categories)
                | set(redacted_context_result.categories)
                | ({"NAME"} if known_names else set())
            ),
            "provider": provider_name,
            "model": model,
        },
        "explanation": explanation,
        "evidence": {
            "intent": intent,
            "language": language,
            "template_id": f"parent_{intent}_v1",
            "linked_suggestion_id": context.get("linked_suggestion_id"),
            "facts_used": safe_context["facts"],
            "fallback_used": used_fallback,
        },
        "safety": {
            "no_auto_send": True,
            "requires_staff_approval": True,
        },
    }


SUBJECTS = {
    "en": {
        "attendance_follow_up": "Support for regular attendance",
        "meeting_request": "Request for a short meeting",
        "fee_reminder": "Fee-related information",
        "behaviour_discussion": "Classroom matter to discuss",
        "academic_progress": "Update on academic progress",
        "health_follow_up": "Health and safety follow-up",
        "general_update": "School update",
    },
    "kn": {
        "attendance_follow_up": "ನಿಯಮಿತ ಹಾಜರಾತಿಗೆ ಬೆಂಬಲ",
        "meeting_request": "ಸಣ್ಣ ಸಭೆಗೆ ವಿನಂತಿ",
        "fee_reminder": "ಶುಲ್ಕ ಸಂಬಂಧಿತ ಮಾಹಿತಿ",
        "behaviour_discussion": "ಚರ್ಚಿಸಲು ತರಗತಿ ವಿಷಯ",
        "academic_progress": "ಶೈಕ್ಷಣಿಕ ಪ್ರಗತಿಯ ಮಾಹಿತಿ",
        "health_follow_up": "ಆರೋಗ್ಯ ಮತ್ತು ಸುರಕ್ಷತೆ ಅನುಸರಣೆ",
        "general_update": "ಶಾಲಾ ಮಾಹಿತಿ",
    },
    "hi": {
        "attendance_follow_up": "नियमित उपस्थिति के लिए सहायता",
        "meeting_request": "छोटी बैठक का अनुरोध",
        "fee_reminder": "शुल्क संबंधी जानकारी",
        "behaviour_discussion": "कक्षा से संबंधित विषय पर चर्चा",
        "academic_progress": "शैक्षणिक प्रगति की जानकारी",
        "health_follow_up": "स्वास्थ्य और सुरक्षा अनुवर्ती",
        "general_update": "विद्यालय सूचना",
    },
}


class MockParentFallback:
    """Deterministic safe templates when provider is unavailable."""

    def render(self, *, language: str, intent: str, facts: str) -> str:
        templates = {
            "en": (
                "Dear [Parent name],\n\n"
                "We noticed that [Student name] {facts}. "
                "We would like to understand how we can support regular progress and wellbeing. "
                "Please contact the school office to arrange a short conversation at a "
                "convenient time. "
                "Thank you for your support.\n\n"
                "Thank you,\nSchool Office"
            ),
            "kn": (
                "ನಮಸ್ಕಾರ, [ಪೋಷಕರ ಹೆಸರು] ಅವರನ್ನು,\n\n"
                "ನಿಮ್ಮ ಮಗುವಾದ [ಮಗುವಿನ ಹೆಸರು] {facts} ಎಂದು ನಾವು ಗಮನಿಸಿದ್ದೇವೆ. "
                "ನಿಯಮಿತ ಪ್ರಗತಿ ಮತ್ತು ಕಲ್ಯಾಣಕ್ಕೆ ನಾವು ಹೇಗೆ ಸಹಾಯ ಮಾಡಬಹುದು ಎಂದು ತಿಳಿಯಲು ನಾವು ಬಯಸುತ್ತೇವೆ. "
                "ದಯವಿಟ್ಟು ನಿಮಗೆ ಅನುಕೂಲವಾದ ಸಮಯದಲ್ಲಿ ಒಂದು ಸಣ್ಣ ಸಂಭಾಷಣೆಯನ್ನು ವ್ಯವಸ್ಥೆ ಮಾಡಲು ಶಾಲಾ ಕಚೇರಿಯನ್ನು ಸಂಪರ್ಕಿಸಿ. "
                "ನಿಮ್ಮ ಸಹಕಾರಕ್ಕೆ ಧನ್ಯವಾದಗಳು.\n\n"
                "ಧನ್ಯವಾದಗಳು,\nಶಾಲಾ ಕಚೇರಿ"
            ),
            "hi": (
                "नमस्ते, [अभिभावक का नाम] जी,\n\n"
                "हमने देखा है कि आपका बच्चा [छात्र का नाम] {facts}। "
                "हम यह समझना चाहते हैं कि नियमित प्रगति और भलाई के लिए हम कैसे सहायता कर सकते हैं। "
                "कृपया सुविधाजनक समय पर एक छोटी बातचीत की व्यवस्था करने के लिए विद्यालय कार्यालय से संपर्क करें। "  # noqa: E501
                "आपके सहयोग के लिए धन्यवाद।\n\n"
                "धन्यवाद,\nविद्यालय कार्यालय"
            ),
        }
        template = templates.get(language, templates["en"])
        # facts are already safe/local; keep sentence readable.
        rendered = template.format(facts=facts)
        return f"{rendered}\n\n[intent:{intent}]"


# ---------------------------------------------------------------------------
# Triage (deterministic, rule-based)
# ---------------------------------------------------------------------------

_CATEGORY_KEYWORDS: list[tuple[str, str, str, list[str]]] = [
    # (category, owner, default priority, keywords)
    (
        "SAFEGUARDING",
        "counselor",
        "P0",
        ["abuse", "hurt", "unsafe", "self-harm", "suicide", "threat", "violence"],
    ),
    (
        "HEALTH_SAFETY",
        "counselor",
        "P1",
        ["injury", "injured", "fell", "allergy", "medical", "hospital", "sick", "bleeding"],
    ),
    (
        "ATTENDANCE",
        "counselor",
        "P1",
        ["absent", "attendance", "late", "leave", "missed school", "fever"],
    ),
    ("FEES", "admin", "P2", ["fee", "fees", "payment", "receipt", "paid", "refund"]),
    ("TRANSPORT", "coordinator", "P1", ["bus", "transport", "pickup", "drop", "route", "van"]),
    (
        "BEHAVIOUR",
        "counselor",
        "P1",
        ["bully", "bullying", "fight", "pushed", "behaviour", "behavior", "teasing"],
    ),
    (
        "ACADEMIC",
        "teacher",
        "P2",
        ["exam", "grade", "marks", "homework", "study", "maths", "reading", "test"],
    ),
    (
        "SPECIAL_NEEDS",
        "counselor",
        "P1",
        ["accommodation", "special needs", "therapy", "extra time", "disability"],
    ),
    (
        "COMPLAINT",
        "admin",
        "P1",
        ["complaint", "complain", "rude", "shouted", "not answered"],
    ),
    (
        "EVENTS",
        "coordinator",
        "P3",
        ["event", "meeting time", "holiday", "trip", "calendar", "schedule"],
    ),
]


def triage_parent_query(
    *,
    text: str,
    language: str = "en",
    channel: str = "app",
    known_names: list[str] | None = None,
) -> dict[str, Any]:
    """Classify a parent query into the documented taxonomy.

    Uses redacted text only for signal matching. No auto-reply is generated.
    """
    pipeline = RedactionPipeline()
    redacted = pipeline.redact(text or "", known_names=known_names)
    haystack = redacted.redacted_text.lower()

    matched: list[tuple[str, str, str, str]] = []  # category, owner, priority, signal
    for category, owner, priority, keywords in _CATEGORY_KEYWORDS:
        for keyword in keywords:
            if keyword in haystack:
                matched.append((category, owner, priority, keyword))
                break

    if not matched:
        category, owner, priority, confidence = "UNCLEAR", "admin", "P2", 0.4
        signals: list[str] = []
        needs_review = True
    else:
        # Highest-priority category by P0>P1>P2>P3.
        priority_rank = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}
        matched.sort(key=lambda item: priority_rank.get(item[2], 9))
        category, owner, priority, _ = matched[0]
        signals = [m[3] for m in matched]
        # Confidence heuristic: more signals and known category => higher.
        confidence = 0.85 if len(matched) == 1 else 0.9
        needs_review = confidence < 0.75

    # Safety overrides
    safety_categories = {"SAFEGUARDING"}
    escalation = {
        "required": category in safety_categories,
        "to_role": "admin" if category in safety_categories else None,
        "reason": "safety_signal" if category in safety_categories else None,
    }
    suggested_response_body = None
    if category in safety_categories:
        needs_review = True
        suggested_response_body = None

    rationale = (
        f"Matched signals: {', '.join(signals) if signals else 'none'}. "
        f"Mapped to {category} with {priority} priority for {owner} review."
    )
    explanation = build_explanation(
        "parent_query_triage",
        {"category": category, "priority": priority, "signals": signals},
    )

    return {
        "language": language if language in ALLOWED_LANGUAGES else "en",
        "channel": channel,
        "category": category,
        "priority": priority,
        "suggested_owner_role": owner,
        "rationale": rationale,
        "needs_human_review": needs_review,
        "confidence": confidence,
        "escalation": escalation,
        "suggested_response_body": suggested_response_body,
        "redacted_text": redacted.redacted_text,
        "redaction": {
            "applied": redacted.applied,
            "categories": redacted.categories,
            "provider": "none",
            "model": None,
        },
        "evidence": {
            "category": category,
            "priority": priority,
            "signals": signals,
            "matched_categories": [m[0] for m in matched],
        },
        "explanation": explanation,
        "safety": {
            "no_auto_send": True,
            "no_auto_close": True,
            "requires_staff_approval": True,
        },
    }
