"""
Intake payload parsing — blueprint-chat → Blueprint Engine.

Accepts both shapes posted to ``/text-intake``:

* **v1 (legacy)** — field-only payload: ``{source, timestamp, subject, business,
  background, digital, psychology, cosmic}``. No transcript is sent, so a
  synthetic "Key: value" transcript is built for Stage 1 extraction.
* **v2** — ``schema_version: 2``. Adds ``goal``, ``cosmic.{known_data,
  systems_requested, computed}``, ``transcript.{text, turns}`` and ``slots``.
  ``transcript.text`` is authoritative; the structured fields are prepended as
  a ``STRUCTURED SLOTS`` JSON block so Stage 1 sees both.

Both are normalised into the pipeline payload consumed by
``orchestrator.run_pipeline(payload, transcript)``.
"""

import json
import logging
import os
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

SOCIAL_PLATFORMS = ("instagram", "tiktok", "youtube", "facebook", "linkedin", "twitter")

GOAL_FIELDS = (
    "end_goal",
    "current_stage",
    "first_milestone",
    "timeline",
    "capital_available",
    "biggest_obstacle",
    "smallest_next_action",
    "support_needed",
)

KNOWN_COSMIC_SYSTEMS = ("numerology", "astrology", "chinese_zodiac", "human_design", "gene_keys")


class IntakeValidationError(ValueError):
    """Raised when a payload cannot be accepted."""


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _str(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value).strip()


def _opt(value: Any) -> Optional[str]:
    s = _str(value)
    return s or None


def _clean_handle(value: Any) -> Optional[str]:
    s = _str(value).lstrip("@")
    if not s:
        return None
    # Accept full URLs and take the last path segment as the handle.
    if "://" in s or s.startswith("www."):
        s = s.rstrip("/").split("/")[-1].lstrip("@").split("?")[0]
    return s or None


def detect_schema_version(data: dict) -> int:
    try:
        version = int(data.get("schema_version") or 1)
    except (TypeError, ValueError):
        version = 1
    return max(version, 1)


def validate_intake(data: Any) -> dict:
    """Minimal validation: must be an object with ``subject.email``."""
    if not isinstance(data, dict):
        raise IntakeValidationError("Payload must be a JSON object")
    email = _str(_dict(data.get("subject")).get("email"))
    if not email:
        raise IntakeValidationError("Email is required")
    return data


# ─────────────────────────────────────────────────────────────
# Shared pieces
# ─────────────────────────────────────────────────────────────

def _social_handles(digital: dict) -> List[dict]:
    handles = []
    for platform in SOCIAL_PLATFORMS:
        handle = _clean_handle(digital.get(platform))
        if handle:
            handles.append({"platform": platform, "handle": handle})
    return handles


def _contact(subject: dict, digital: dict) -> dict:
    contact = {
        "first_name": _str(subject.get("first_name")),
        "last_name": _str(subject.get("last_name")),
        "email": _str(subject.get("email")),
        "phone": _str(subject.get("phone")),
        "location": _str(subject.get("location")),
        # Legacy consumers read these from contact as well.
        "birthday": _str(subject.get("birthday")),
        "birth_time": _opt(subject.get("birth_time")),
        "birth_location": _opt(subject.get("birth_location")),
        "website": _opt(digital.get("website")),
    }
    for platform in SOCIAL_PLATFORMS:
        contact[platform] = _clean_handle(digital.get(platform))
    return contact


def _goal(data: dict) -> dict:
    goal = _dict(data.get("goal"))
    return {field: _str(goal.get(field)) for field in GOAL_FIELDS}


def _cosmic(data: dict, subject: dict) -> dict:
    cosmic = _dict(data.get("cosmic"))
    requested = cosmic.get("systems_requested")
    if isinstance(requested, list):
        requested = [s for s in (_str(x).lower() for x in requested) if s in KNOWN_COSMIC_SYSTEMS]
    else:
        # v1 never asked; compute everything the data allows.
        requested = list(KNOWN_COSMIC_SYSTEMS)
    computed = _dict(cosmic.get("computed"))
    return {
        "known_data": _str(cosmic.get("known_data") or cosmic.get("cosmic_known")),
        "systems_requested": requested,
        "birth_time_provided": bool(cosmic.get("birth_time_provided", bool(_opt(subject.get("birth_time"))))),
        "birth_location_provided": bool(
            cosmic.get("birth_location_provided", bool(_opt(subject.get("birth_location"))))
        ),
        "computed": {
            "numerology": computed.get("numerology") if isinstance(computed.get("numerology"), dict) else None,
            "astrology": computed.get("astrology") if isinstance(computed.get("astrology"), dict) else None,
            "chinese_zodiac": computed.get("chinese_zodiac") if isinstance(computed.get("chinese_zodiac"), dict) else None,
        },
    }


def _base_payload(data: dict, version: int) -> dict:
    subject = _dict(data.get("subject"))
    digital = _dict(data.get("digital"))
    contact = _contact(subject, digital)
    return {
        "schema_version": version,
        "source": _str(data.get("source")) or "text_questionnaire",
        "conversation_mode": _str(data.get("conversation_mode")) or ("guided" if version < 2 else "conversational"),
        "contact": contact,
        "social_handles": _social_handles(digital),
        "website": contact["website"] or "",
        "birthday": contact["birthday"],
        "birth_time": contact["birth_time"],
        "birth_location": contact["birth_location"],
        "goal": _goal(data),
        "cosmic": _cosmic(data, subject),
        "session_metadata": {
            "session_date": (_str(data.get("timestamp")) or "")[:10] or None,
            "session_token": _opt(data.get("session_token")),
            "source": _str(data.get("source")) or "text_questionnaire",
            "conversation_mode": _str(data.get("conversation_mode")) or None,
            "slots": _dict(data.get("slots")) or None,
        },
        "notification_email": os.environ.get("EDDIE_EMAIL", "eddie@exsuvera.com"),
    }


# ─────────────────────────────────────────────────────────────
# v1: synthetic transcript from fields
# ─────────────────────────────────────────────────────────────

def build_synthetic_transcript(data: dict) -> str:
    subject = _dict(data.get("subject"))
    business = _dict(data.get("business"))
    background = _dict(data.get("background"))
    psychology = _dict(data.get("psychology"))
    digital = _dict(data.get("digital"))
    ops = _dict(data.get("operations"))
    goal = _dict(data.get("goal"))
    cosmic = _dict(data.get("cosmic"))

    parts = [
        ("Name", f"{_str(subject.get('first_name'))} {_str(subject.get('last_name'))}".strip()),
        ("Email", subject.get("email")),
        ("Phone", subject.get("phone")),
        ("Location", subject.get("location")),
        ("Birthday", subject.get("birthday")),
        ("Birth time", subject.get("birth_time")),
        ("Birth location", subject.get("birth_location")),
        ("Background", background.get("professional")),
        ("Known for", background.get("known_for") or business.get("known_for")),
        ("Business idea", business.get("idea")),
        ("Target customer", business.get("target_customer")),
        ("3-year vision", business.get("three_year_vision")),
        ("Why me", business.get("why_you")),
        ("Revenue model", business.get("revenue_model")),
        ("Pricing", business.get("pricing")),
        ("Competitors", business.get("competitors")),
        ("Differentiator", business.get("differentiator")),
        ("Digital presence", digital.get("presence")),
        ("Instagram", digital.get("instagram")),
        ("TikTok", digital.get("tiktok")),
        ("YouTube", digital.get("youtube")),
        ("Website", digital.get("website")),
        ("Content type", digital.get("content_type")),
        ("Biggest fear", psychology.get("biggest_fear")),
        ("Avoidance", psychology.get("avoidance")),
        ("Hours per week", psychology.get("hours_per_week") or ops.get("hours_per_week")),
        ("End goal", goal.get("end_goal")),
        ("Current stage", goal.get("current_stage")),
        ("First milestone", goal.get("first_milestone")),
        ("Timeline", goal.get("timeline")),
        ("Capital available", goal.get("capital_available")),
        ("Biggest obstacle", goal.get("biggest_obstacle")),
        ("Smallest next action", goal.get("smallest_next_action")),
        ("Support needed", goal.get("support_needed")),
        ("Known cosmic data", cosmic.get("known_data") or cosmic.get("cosmic_known")),
    ]
    return "\n".join(f"{label}: {_str(value)}" for label, value in parts if _str(value))


# ─────────────────────────────────────────────────────────────
# v2: verbatim transcript + structured slots block
# ─────────────────────────────────────────────────────────────

def _transcript_text(data: dict) -> str:
    transcript = data.get("transcript")
    if isinstance(transcript, str):
        return transcript.strip()
    transcript = _dict(transcript)
    text = _str(transcript.get("text"))
    if text:
        return text
    turns = transcript.get("turns")
    if isinstance(turns, list):
        lines = []
        for turn in turns:
            turn = _dict(turn)
            role = _str(turn.get("role")).upper() or "USER"
            body = _str(turn.get("text"))
            if body:
                lines.append(f"{role}: {body}")
        return "\n".join(lines)
    return ""


def build_v2_transcript(data: dict) -> str:
    """Verbatim transcript with the structured slots prepended for Stage 1."""
    slots = {
        "subject": {
            k: _str(v) for k, v in _dict(data.get("subject")).items()
            if k in ("first_name", "last_name", "location", "birthday", "birth_time", "birth_location")
        },
        "business": {k: _str(v) for k, v in _dict(data.get("business")).items()},
        "background": {k: _str(v) for k, v in _dict(data.get("background")).items()},
        "digital": {k: _str(v) for k, v in _dict(data.get("digital")).items()},
        "psychology": {k: _str(v) for k, v in _dict(data.get("psychology")).items()},
        "goal": _goal(data),
        "cosmic_known_data": _str(_dict(data.get("cosmic")).get("known_data")),
    }
    slots = {section: {k: v for k, v in fields.items() if v} if isinstance(fields, dict) else fields
             for section, fields in slots.items()}
    slots = {section: fields for section, fields in slots.items() if fields}

    header = (
        "STRUCTURED SLOTS (extracted during the conversation; treat as hints/overrides):\n"
        + json.dumps(slots, ensure_ascii=False, indent=2)
    )
    text = _transcript_text(data)
    if not text:
        text = build_synthetic_transcript(data)
    return f"{header}\n\nTRANSCRIPT:\n{text}"


# ─────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────

def parse_intake_payload(data: dict) -> Tuple[dict, str]:
    """
    Normalise a ``/text-intake`` body into ``(pipeline_payload, transcript)``.

    Raises ``IntakeValidationError`` when the payload is unusable.
    """
    validate_intake(data)
    version = detect_schema_version(data)
    payload = _base_payload(data, version)

    if version >= 2 and _transcript_text(data):
        transcript = build_v2_transcript(data)
        payload["transcript_mode"] = "verbatim"
    else:
        transcript = build_synthetic_transcript(data)
        payload["transcript_mode"] = "synthetic"
        if version >= 2:
            logger.info("Payload v2 without transcript text — using synthetic transcript.")

    return payload, transcript


def structured_hints(payload: dict) -> Dict[str, Any]:
    """Slot values the LLM stages should use to fill gaps in their extraction."""
    goal = {k: v for k, v in _dict(payload.get("goal")).items() if v}
    return {"goal": goal} if goal else {}
