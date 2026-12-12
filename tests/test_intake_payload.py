import json

import pytest

from intake_payload import (
    IntakeValidationError,
    build_synthetic_transcript,
    detect_schema_version,
    parse_intake_payload,
    structured_hints,
)


def test_v2_uses_verbatim_transcript_with_slots_block(payload_v2):
    payload, transcript = parse_intake_payload(payload_v2)

    assert payload["schema_version"] == 2
    assert payload["transcript_mode"] == "verbatim"
    assert transcript.startswith("STRUCTURED SLOTS")
    assert "TRANSCRIPT:\nAGENT: Yo. Real talk" in transcript
    assert "USER: A mobile barbershop in a van" in transcript

    slots_json = transcript.split("TRANSCRIPT:")[0].split("\n", 1)[1]
    slots = json.loads(slots_json)
    assert slots["goal"]["end_goal"].startswith("Replace my $68k")
    assert slots["business"]["idea"].startswith("Mobile barbershop")
    assert slots["cosmic_known_data"] == "Scorpio sun, I think I'm a Generator"


def test_v2_maps_birth_data_social_and_goal(payload_v2):
    payload, _ = parse_intake_payload(payload_v2)

    assert payload["birthday"] == "1991-11-04"
    assert payload["birth_time"] == "06:40"
    assert payload["birth_location"] == "San Antonio, Texas, USA"
    assert payload["contact"]["email"] == "marcus@example.com"
    assert payload["website"] == ""
    assert payload["social_handles"] == [
        {"platform": "instagram", "handle": "marcuscutz"},
        {"platform": "tiktok", "handle": "marcuscutz"},
    ]
    assert payload["goal"]["smallest_next_action"] == "Email three facility managers I already cut hair for"
    assert payload["goal"]["current_stage"] == "side hustle"
    assert payload["cosmic"]["systems_requested"] == ["numerology", "astrology", "chinese_zodiac", "human_design", "gene_keys"]
    assert payload["cosmic"]["computed"]["chinese_zodiac"]["animal"] == "Goat"
    assert payload["session_metadata"]["session_date"] == "2026-12-12"
    assert payload["session_metadata"]["session_token"] == "k3Yv1nQp8xZ2aL7cD4fH9sW0eR6tU5bM"
    assert payload["source"] == "text_conversation"
    assert payload["conversation_mode"] == "conversational"


def test_v2_structured_hints_only_include_filled_goal_fields(payload_v2):
    payload, _ = parse_intake_payload(payload_v2)
    hints = structured_hints(payload)
    assert set(hints) == {"goal"}
    assert hints["goal"]["timeline"] == "12 months"

    payload["goal"] = {k: "" for k in payload["goal"]}
    assert structured_hints(payload) == {}


def test_v2_without_transcript_falls_back_to_synthetic(payload_v2):
    payload_v2["transcript"] = {"format": "plain", "text": "", "turns": []}
    payload, transcript = parse_intake_payload(payload_v2)
    assert payload["transcript_mode"] == "synthetic"
    assert "Business idea: Mobile barbershop" in transcript
    assert "End goal: Replace my $68k" in transcript
    assert "STRUCTURED SLOTS" not in transcript


def test_v2_transcript_turns_used_when_text_missing(payload_v2):
    payload_v2["transcript"]["text"] = ""
    _, transcript = parse_intake_payload(payload_v2)
    assert "AGENT: Yo. Real talk" in transcript
    assert "USER: A mobile barbershop" in transcript


def test_v1_legacy_payload_still_works(payload_v1):
    payload, transcript = parse_intake_payload(payload_v1)

    assert payload["schema_version"] == 1
    assert payload["transcript_mode"] == "synthetic"
    assert payload["source"] == "text_questionnaire"
    assert payload["conversation_mode"] == "guided"
    assert "Name: Dana Okafor" in transcript
    assert "Business idea: Meal-prep service for night-shift nurses" in transcript
    assert "Hours per week: 15" in transcript
    # Empty optional fields are dropped from the synthetic transcript.
    assert "Phone:" not in transcript
    assert "Birth time:" not in transcript

    # Birth data reaches the top level the orchestrator reads, not only contact.
    assert payload["birthday"] == "1988-02-29"
    assert payload["birth_time"] is None
    assert payload["birth_location"] is None
    # A full URL in the website slot is kept as the website, not treated as a handle.
    assert payload["website"] == "https://www.instagram.com/danaprep/"
    assert payload["social_handles"] == []
    # v1 never asked which systems to compute, so all are allowed.
    assert "human_design" in payload["cosmic"]["systems_requested"]
    assert payload["goal"] == {k: "" for k in payload["goal"]}


def test_social_handle_urls_are_normalised():
    data = {
        "subject": {"email": "x@example.com"},
        "digital": {"instagram": "https://instagram.com/@lab_cuts/", "tiktok": "@lab.cuts", "youtube": "www.youtube.com/labcuts"},
    }
    payload, _ = parse_intake_payload(data)
    assert payload["social_handles"] == [
        {"platform": "instagram", "handle": "lab_cuts"},
        {"platform": "tiktok", "handle": "lab.cuts"},
        {"platform": "youtube", "handle": "labcuts"},
    ]


def test_unknown_systems_requested_are_dropped():
    data = {"subject": {"email": "x@example.com"}, "schema_version": 2,
            "cosmic": {"systems_requested": ["astrology", "tarot", "NUMEROLOGY"]}}
    payload, _ = parse_intake_payload(data)
    assert payload["cosmic"]["systems_requested"] == ["astrology", "numerology"]


def test_missing_email_rejected():
    with pytest.raises(IntakeValidationError):
        parse_intake_payload({"schema_version": 2, "subject": {"first_name": "No", "email": ""}})
    with pytest.raises(IntakeValidationError):
        parse_intake_payload(["not", "an", "object"])


@pytest.mark.parametrize("value,expected", [(None, 1), ("2", 2), (2, 2), ("abc", 1), (0, 1)])
def test_detect_schema_version(value, expected):
    assert detect_schema_version({"schema_version": value}) == expected


def test_synthetic_transcript_includes_goal_when_present(payload_v2):
    text = build_synthetic_transcript(payload_v2)
    assert "Smallest next action: Email three facility managers" in text
    assert "Known cosmic data: Scorpio sun" in text
