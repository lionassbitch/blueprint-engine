from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from human_design import (
    CHANNELS,
    GATE_CENTER,
    GATE_WHEEL,
    build_bodygraph,
    compute_human_design,
    defined_centers,
    defined_channels,
    determine_authority,
    determine_type,
    gate_and_line,
    gate_start_degree,
)


def test_tables_are_complete():
    assert sorted(GATE_WHEEL) == list(range(1, 65))
    assert set(GATE_CENTER) == set(range(1, 65))
    assert len(CHANNELS) == 36
    for a, b in CHANNELS:
        assert GATE_CENTER[a] != GATE_CENTER[b], f"channel {a}-{b} must join two centres"


@pytest.mark.parametrize("gate,start", [
    (41, 302.0),      # 2°00' Aquarius — start of the wheel
    (25, 358.25),     # 28°15' Pisces
    (17, 3.875),      # 3°52'30" Aries
    (51, 15.125),     # 15°07'30" Aries
    (1, 223.25),      # 13°15' Scorpio
    (50, 206.375),    # 26°22'30" Libra
    (26, 257.0),      # 17°00' Sagittarius
    (10, 268.25),     # 28°15' Sagittarius
    (60, 296.375),    # 26°22'30" Capricorn
])
def test_gate_boundaries_match_published_wheel(gate, start):
    assert gate_start_degree(gate) == pytest.approx(start)


def test_gate_and_line_mapping():
    assert gate_and_line(302.0) == (41, 1)
    assert gate_and_line(302.0 + 5.624) == (41, 6)
    assert gate_and_line(302.0 + 5.625) == (19, 1)
    assert gate_and_line(0.0) == (25, 2)        # 0° Aries sits in Gate 25 line 2
    assert gate_and_line(359.99) == (25, 2)
    assert gate_and_line(223.25 + 0.9375 * 3 + 0.1) == (1, 4)


def test_channel_and_centre_definition():
    gates = {64, 47, 34, 20, 3}
    channels = defined_channels(gates)
    assert {c["gates"] for c in channels} == {"64-47", "20-34"}
    assert defined_centers(channels) == {"Head", "Ajna", "Throat", "Sacral"}


def test_type_rules():
    # No definition at all
    assert determine_type([], set()) == "Reflector"
    # Sacral defined, no motor to throat
    ch = defined_channels({5, 15})
    assert determine_type(ch, defined_centers(ch)) == "Generator"
    # Sacral straight to throat
    ch = defined_channels({20, 34})
    assert determine_type(ch, defined_centers(ch)) == "Manifesting Generator"
    # Sacral + motor to throat through another centre (34-57 + 57-20)
    ch = defined_channels({34, 57, 20})
    assert determine_type(ch, defined_centers(ch)) == "Manifesting Generator"
    # No sacral, heart motor to throat
    ch = defined_channels({21, 45})
    assert determine_type(ch, defined_centers(ch)) == "Manifestor"
    # No sacral, no motor to throat
    ch = defined_channels({64, 47})
    assert determine_type(ch, defined_centers(ch)) == "Projector"
    # Root (motor) → Spleen → Throat chain = Manifestor
    ch = defined_channels({28, 38, 16, 48, 57, 20})
    assert determine_type(ch, defined_centers(ch)) == "Manifestor"


def test_authority_hierarchy():
    ch = defined_channels({59, 6, 5, 15})
    assert determine_authority("Generator", ch, defined_centers(ch)) == "Emotional (Solar Plexus)"
    ch = defined_channels({5, 15})
    assert determine_authority("Generator", ch, defined_centers(ch)) == "Sacral"
    ch = defined_channels({48, 16})
    assert determine_authority("Projector", ch, defined_centers(ch)) == "Splenic"
    ch = defined_channels({21, 45})
    assert determine_authority("Manifestor", ch, defined_centers(ch)) == "Ego-manifested (Heart)"
    ch = defined_channels({25, 51})
    assert determine_authority("Projector", ch, defined_centers(ch)) == "Ego-projected (Heart)"
    ch = defined_channels({7, 31})
    assert determine_authority("Projector", ch, defined_centers(ch)) == "Self-projected (G)"
    ch = defined_channels({64, 47})
    assert determine_authority("Projector", ch, defined_centers(ch)) == "Mental / Environmental"
    assert determine_authority("Reflector", [], set()) == "Lunar"


def test_build_bodygraph_profile_and_gene_keys():
    # Synthetic longitudes: personality Sun in gate 41 line 1, design Sun in gate 19 line 3
    base = {n: 100.0 for n in ("Moon", "North Node", "South Node", "Mercury", "Venus", "Mars",
                               "Jupiter", "Saturn", "Uranus", "Neptune", "Pluto")}
    personality = {"Sun": 302.1, "Earth": 122.1, **base}
    design = {"Sun": 302.0 + 5.625 + 0.9375 * 2 + 0.1, "Earth": 129.6, **base}
    graph = build_bodygraph(personality, design)

    assert graph["profile"] == "1/3"
    assert graph["profile_name"] == "Investigator / Martyr"
    assert graph["gene_keys"]["activation_sequence"]["lifes_work"] == {"key": 41, "line": 1}
    assert graph["gene_keys"]["activation_sequence"]["radiance"] == {"key": 19, "line": 3}
    assert graph["incarnation_cross_gates"]["personality_sun"] == 41
    assert graph["type"] in {"Generator", "Manifesting Generator", "Projector", "Manifestor", "Reflector"}


# ── Published charts (type / profile widely documented) ───────────────────────

def test_ra_uru_hu_is_a_5_1_manifestor():
    hd = compute_human_design(datetime(1948, 4, 9, 0, 15, tzinfo=ZoneInfo("America/Montreal")), "1948-04-09")
    assert hd["available"] is True
    assert hd["type"] == "Manifestor"
    assert hd["profile"] == "5/1"
    assert hd["authority"] == "Splenic"
    assert "25-51" in {c["gates"] for c in hd["channels"]}


def test_barack_obama_is_a_6_2_emotional_projector():
    hd = compute_human_design(datetime(1961, 8, 4, 19, 24, tzinfo=ZoneInfo("Pacific/Honolulu")), "1961-08-04")
    assert hd["type"] == "Projector"
    assert hd["profile"] == "6/2"
    assert hd["authority"] == "Emotional (Solar Plexus)"


def test_oprah_winfrey_is_a_2_4_emotional_generator():
    hd = compute_human_design(datetime(1954, 1, 29, 4, 30, tzinfo=ZoneInfo("America/Chicago")), "1954-01-29")
    assert hd["type"] == "Generator"
    assert hd["profile"] == "2/4"
    assert hd["authority"] == "Emotional (Solar Plexus)"


def test_full_result_shape():
    hd = compute_human_design(datetime(1991, 11, 4, 6, 40, tzinfo=ZoneInfo("America/Chicago")), "1991-11-04")
    assert hd["available"] is True
    assert set(hd["personality_activations"]) == set(hd["design_activations"])
    assert len(hd["personality_activations"]) == 13
    assert len(hd["defined_centers"]) + len(hd["undefined_centers"]) == 9
    assert hd["birth_utc"].startswith("1991-11-04T12:40")
    assert hd["design_utc"].startswith("1991-08-0")
    assert hd["summary"].startswith(hd["type"])
    assert "activation_sequence" in hd["gene_keys"]
    assert "venus_sequence" in hd["gene_keys"]


def test_partial_result_without_birth_time_or_place():
    hd = compute_human_design(None, "1991-11-04")
    assert hd["available"] is False
    assert hd["partial"] is True
    assert "exact birth time and place" in hd["reason"]
    assert "type" not in hd
    assert hd["sun_gates"]["personality_sun"]["gate"] == 44
    assert hd["gene_keys"]["activation_sequence"]["lifes_work"] == {"key": 44}


def test_no_data_at_all():
    assert compute_human_design(None, None) == {"available": False, "reason": "No birth data."}
