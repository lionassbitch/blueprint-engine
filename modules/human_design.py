"""
Human Design bodygraph + Gene Keys activation sequence, computed from real
planetary positions (kerykeion ephemeris) rather than the former
``birth_year % 5`` placeholder.

Method (standard Jovian Archive rules):
  * Personality activations = tropical longitudes at birth.
  * Design activations = longitudes when the Sun was 88° of arc before its
    natal position (~88 days earlier).
  * Each of the 13 activations (Sun, Earth, Moon, Nodes, Mercury…Pluto) maps
    to one of 64 gates (5.625° each, wheel starting with Gate 41 at 2° Aquarius)
    and one of 6 lines (0.9375° each).
  * A channel is defined when both of its gates are activated (either side);
    a centre is defined when any of its channels is.
  * Type: no defined centres → Reflector; Sacral defined → (Manifesting)
    Generator depending on a motor-to-Throat connection; otherwise a
    motor-to-Throat connection → Manifestor, else Projector.
  * Authority: Solar Plexus > Sacral > Spleen > Heart > G > (none/mental) >
    Lunar for Reflectors.
  * Profile = Personality Sun line / Design Sun line.
  * Gene Keys Activation Sequence: Life's Work = Personality Sun, Evolution =
    Personality Earth, Radiance = Design Sun, Purpose = Design Earth.

This is an in-house implementation (no maintained PyPI library exists). It is
validated in ``tests/test_human_design.py`` against published gate
boundaries and a known 5/1 profile. Type and authority need an exact birth
time + place; without them only the Sun/Earth gates are reported.
"""

import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional, Set, Tuple

logger = logging.getLogger(__name__)

GATE_WHEEL = [
    41, 19, 13, 49, 30, 55, 37, 63, 22, 36, 25, 17, 21, 51, 42, 3,
    27, 24, 2, 23, 8, 20, 16, 35, 45, 12, 15, 52, 39, 53, 62, 56,
    31, 33, 7, 4, 29, 59, 40, 64, 47, 6, 46, 18, 48, 57, 32, 50,
    28, 44, 1, 43, 14, 34, 9, 5, 26, 11, 10, 58, 38, 54, 61, 60,
]
WHEEL_START_DEGREE = 302.0        # Gate 41 begins at 2°00' Aquarius
GATE_SPAN = 360.0 / 64            # 5.625°
LINE_SPAN = GATE_SPAN / 6         # 0.9375°

GATE_CENTER = {
    **{g: "Head" for g in (64, 61, 63)},
    **{g: "Ajna" for g in (47, 24, 4, 17, 43, 11)},
    **{g: "Throat" for g in (62, 23, 56, 35, 12, 45, 33, 8, 31, 20, 16)},
    **{g: "G" for g in (1, 13, 25, 46, 2, 15, 10, 7)},
    **{g: "Heart" for g in (21, 40, 26, 51)},
    **{g: "Sacral" for g in (5, 14, 29, 59, 9, 3, 42, 27, 34)},
    **{g: "Spleen" for g in (48, 57, 44, 50, 32, 28, 18)},
    **{g: "Solar Plexus" for g in (6, 37, 22, 36, 30, 55, 49)},
    **{g: "Root" for g in (53, 60, 52, 19, 39, 41, 58, 38, 54)},
}
assert len(GATE_CENTER) == 64

CHANNELS: Dict[Tuple[int, int], str] = {
    (64, 47): "Abstraction", (61, 24): "Awareness", (63, 4): "Logic",
    (17, 62): "Acceptance", (43, 23): "Structuring", (11, 56): "Curiosity",
    (16, 48): "The Wavelength", (20, 57): "The Brainwave", (20, 34): "Charisma",
    (20, 10): "Awakening", (31, 7): "The Alpha", (8, 1): "Inspiration",
    (33, 13): "The Prodigal", (45, 21): "Money", (35, 36): "Transitoriness",
    (12, 22): "Openness", (10, 34): "Exploration", (10, 57): "Perfected Form",
    (25, 51): "Initiation", (15, 5): "Rhythm", (46, 29): "Discovery",
    (2, 14): "The Beat", (26, 44): "Surrender", (40, 37): "Community",
    (34, 57): "Power", (59, 6): "Mating", (27, 50): "Preservation",
    (3, 60): "Mutation", (42, 53): "Maturation", (9, 52): "Concentration",
    (18, 58): "Judgment", (28, 38): "Struggle", (32, 54): "Transformation",
    (30, 41): "Recognition", (55, 39): "Emoting", (49, 19): "Synthesis",
}
assert len(CHANNELS) == 36

MOTORS = {"Sacral", "Heart", "Solar Plexus", "Root"}

TYPE_PROFILES = {
    "Generator": {
        "strategy": "Wait to respond",
        "signature": "Satisfaction", "not_self_theme": "Frustration",
        "business_lens": (
            "Sustainable life-force for work that lights you up. Build an offer people can respond to, "
            "then let your gut 'uh-huh / un-un' pick clients and projects. Initiating from the mind breeds frustration."
        ),
    },
    "Manifesting Generator": {
        "strategy": "Wait to respond, then inform",
        "signature": "Satisfaction & peace", "not_self_theme": "Frustration & anger",
        "business_lens": (
            "Multi-passionate and fast. Run parallel offers, skip steps, pivot without guilt — but inform "
            "customers and team before you move so you don't create resistance."
        ),
    },
    "Projector": {
        "strategy": "Wait for the invitation",
        "signature": "Success", "not_self_theme": "Bitterness",
        "business_lens": (
            "Built to guide, not grind. Position as the recognised expert so clients invite you in; "
            "price for depth, cap the client load, protect rest. Visibility through mastery, not volume."
        ),
    },
    "Manifestor": {
        "strategy": "Inform before you act",
        "signature": "Peace", "not_self_theme": "Anger",
        "business_lens": (
            "Here to initiate. Launch first, delegate execution, work in bursts then rest. "
            "Telling people what you're about to do removes most of the pushback you'll meet."
        ),
    },
    "Reflector": {
        "strategy": "Wait a lunar cycle before major decisions",
        "signature": "Surprise", "not_self_theme": "Disappointment",
        "business_lens": (
            "A mirror for your community. Choose environments and partners carefully; give big decisions "
            "28 days; your value is the perspective nobody else in the room has."
        ),
    },
}

AUTHORITY_NOTES = {
    "Emotional (Solar Plexus)": "Never decide in the moment — sleep on offers, hires and prices; clarity comes over the wave.",
    "Sacral": "Trust the gut response in the moment; yes/no questions beat open-ended deliberation.",
    "Splenic": "Act on the first quiet instinct — it does not repeat; hesitation is the enemy.",
    "Ego-manifested (Heart)": "Decide by what you genuinely have the will to commit to; say it out loud.",
    "Ego-projected (Heart)": "Decide by what you genuinely want; hear yourself talk it through with someone you trust.",
    "Self-projected (G)": "Talk it out — you hear your truth in your own voice, not in advice.",
    "Mental / Environmental": "No inner authority: discuss with trusted people in the right environment before deciding.",
    "Lunar": "Let a full lunar cycle pass before major decisions; sample how it feels on different days.",
}

PROFILE_NAMES = {
    1: "Investigator", 2: "Hermit", 3: "Martyr", 4: "Opportunist", 5: "Heretic", 6: "Role Model",
}

ACTIVATION_ORDER = ["Sun", "Earth", "North Node", "South Node", "Moon", "Mercury", "Venus",
                    "Mars", "Jupiter", "Saturn", "Uranus", "Neptune", "Pluto"]


# ─────────────────────────────────────────────────────────────
# Pure functions (no ephemeris) — unit-testable
# ─────────────────────────────────────────────────────────────

def gate_and_line(longitude: float) -> Tuple[int, int]:
    """Ecliptic longitude → (gate, line)."""
    offset = (float(longitude) - WHEEL_START_DEGREE) % 360.0
    gate_index = int(offset // GATE_SPAN)
    line = int((offset - gate_index * GATE_SPAN) // LINE_SPAN) + 1
    return GATE_WHEEL[gate_index], min(max(line, 1), 6)


def gate_start_degree(gate: int) -> float:
    return (WHEEL_START_DEGREE + GATE_WHEEL.index(gate) * GATE_SPAN) % 360.0


def defined_channels(gates: Set[int]) -> List[dict]:
    out = []
    for (a, b), name in CHANNELS.items():
        if a in gates and b in gates:
            out.append({"gates": f"{a}-{b}", "name": name,
                        "centers": sorted({GATE_CENTER[a], GATE_CENTER[b]})})
    return out


def defined_centers(channels: List[dict]) -> Set[str]:
    centers: Set[str] = set()
    for ch in channels:
        centers.update(ch["centers"])
    return centers


def _connected_to_throat(channels: List[dict], centers: Set[str], start: str) -> bool:
    if start not in centers or "Throat" not in centers:
        return False
    adjacency: Dict[str, Set[str]] = {c: set() for c in centers}
    for ch in channels:
        a, b = ch["centers"] if len(ch["centers"]) == 2 else (ch["centers"][0], ch["centers"][0])
        adjacency[a].add(b)
        adjacency[b].add(a)
    seen, stack = set(), [start]
    while stack:
        node = stack.pop()
        if node == "Throat":
            return True
        if node in seen:
            continue
        seen.add(node)
        stack.extend(adjacency[node] - seen)
    return False


def determine_type(channels: List[dict], centers: Set[str]) -> str:
    if not centers:
        return "Reflector"
    motor_to_throat = any(_connected_to_throat(channels, centers, m) for m in MOTORS)
    if "Sacral" in centers:
        return "Manifesting Generator" if motor_to_throat else "Generator"
    return "Manifestor" if motor_to_throat else "Projector"


def determine_authority(hd_type: str, channels: List[dict], centers: Set[str]) -> str:
    if hd_type == "Reflector":
        return "Lunar"
    if "Solar Plexus" in centers:
        return "Emotional (Solar Plexus)"
    if "Sacral" in centers:
        return "Sacral"
    if "Spleen" in centers:
        return "Splenic"
    if "Heart" in centers:
        return "Ego-manifested (Heart)" if _connected_to_throat(channels, centers, "Heart") else "Ego-projected (Heart)"
    if "G" in centers:
        return "Self-projected (G)"
    return "Mental / Environmental"


def build_bodygraph(personality: Dict[str, float], design: Dict[str, float]) -> dict:
    """Assemble type/authority/profile/channels from two longitude maps."""
    p_act = {name: gate_and_line(lon) for name, lon in personality.items()}
    d_act = {name: gate_and_line(lon) for name, lon in design.items()}
    gates = {g for g, _ in p_act.values()} | {g for g, _ in d_act.values()}
    channels = defined_channels(gates)
    centers = defined_centers(channels)
    hd_type = determine_type(channels, centers)
    authority = determine_authority(hd_type, channels, centers)
    p_sun_line, d_sun_line = p_act["Sun"][1], d_act["Sun"][1]
    profile = f"{p_sun_line}/{d_sun_line}"
    all_centers = ["Head", "Ajna", "Throat", "G", "Heart", "Sacral", "Spleen", "Solar Plexus", "Root"]

    return {
        "type": hd_type,
        "strategy": TYPE_PROFILES[hd_type]["strategy"],
        "authority": authority,
        "authority_note": AUTHORITY_NOTES[authority],
        "profile": profile,
        "profile_name": f"{PROFILE_NAMES[p_sun_line]} / {PROFILE_NAMES[d_sun_line]}",
        "signature": TYPE_PROFILES[hd_type]["signature"],
        "not_self_theme": TYPE_PROFILES[hd_type]["not_self_theme"],
        "business_lens": TYPE_PROFILES[hd_type]["business_lens"],
        "defined_centers": [c for c in all_centers if c in centers],
        "undefined_centers": [c for c in all_centers if c not in centers],
        "channels": channels,
        "personality_activations": {n: {"gate": g, "line": l} for n, (g, l) in p_act.items()},
        "design_activations": {n: {"gate": g, "line": l} for n, (g, l) in d_act.items()},
        "incarnation_cross_gates": {
            "personality_sun": p_act["Sun"][0], "personality_earth": p_act["Earth"][0],
            "design_sun": d_act["Sun"][0], "design_earth": d_act["Earth"][0],
        },
        "gene_keys": gene_keys_sequence(p_act, d_act),
    }


def gene_keys_sequence(p_act: Dict[str, Tuple[int, int]], d_act: Dict[str, Tuple[int, int]]) -> dict:
    """Activation Sequence (the four prime gifts) plus the Venus sequence seeds."""
    def gk(act):
        return {"key": act[0], "line": act[1]}
    return {
        "activation_sequence": {
            "lifes_work": gk(p_act["Sun"]),
            "evolution": gk(p_act["Earth"]),
            "radiance": gk(d_act["Sun"]),
            "purpose": gk(d_act["Earth"]),
        },
        "venus_sequence": {
            "attraction": gk(p_act["Moon"]),
            "iq": gk(p_act["Venus"]),
            "eq": gk(p_act["Mars"]),
            "sq": gk(d_act["Venus"]),
        },
        "note": "Key numbers follow the Human Design gate wheel; consult Richard Rudd's Gene Keys for the "
                "Shadow/Gift/Siddhi of each key.",
    }


# ─────────────────────────────────────────────────────────────
# Ephemeris-backed entry point
# ─────────────────────────────────────────────────────────────

def compute_human_design(birth_utc: Optional[datetime],
                         birthday: Optional[str] = None) -> dict:
    """
    Args:
        birth_utc: timezone-aware UTC datetime of birth (requires birth time +
                   geocoded place). ``None`` → partial result from the date only.
        birthday: 'YYYY-MM-DD'; used for the partial result.
    """
    try:
        from .natal_chart import design_datetime_utc, planetary_longitudes_utc
    except ImportError:  # modules/ is on sys.path directly (orchestrator style)
        from natal_chart import design_datetime_utc, planetary_longitudes_utc

    if birth_utc is None:
        if not birthday:
            return {"available": False, "reason": "No birth data."}
        try:
            approx = datetime.strptime(birthday, "%Y-%m-%d").replace(hour=12, tzinfo=timezone.utc)
            personality = planetary_longitudes_utc(approx)
            design = planetary_longitudes_utc(design_datetime_utc(approx, personality["Sun"]))
        except Exception as e:
            logger.error(f"Partial Human Design failed: {e}", exc_info=True)
            return {"available": False, "reason": f"Could not compute: {e}"}
        p_sun, d_sun = gate_and_line(personality["Sun"]), gate_and_line(design["Sun"])
        p_earth, d_earth = gate_and_line(personality["Earth"]), gate_and_line(design["Earth"])
        return {
            "available": False,
            "partial": True,
            "reason": (
                "Human Design Type, Authority and defined centres need an exact birth time and place; "
                "neither could be used, so only the Sun/Earth gates (stable across the day) are given."
            ),
            "recommendation": "Provide birth time and birth city to unlock Type, Strategy, Authority and Profile.",
            "sun_gates": {
                "personality_sun": {"gate": p_sun[0], "line_approx": p_sun[1]},
                "personality_earth": {"gate": p_earth[0], "line_approx": p_earth[1]},
                "design_sun": {"gate": d_sun[0], "line_approx": d_sun[1]},
                "design_earth": {"gate": d_earth[0], "line_approx": d_earth[1]},
            },
            "gene_keys": {
                "activation_sequence": {
                    "lifes_work": {"key": p_sun[0]}, "evolution": {"key": p_earth[0]},
                    "radiance": {"key": d_sun[0]}, "purpose": {"key": d_earth[0]},
                },
                "note": "Lines omitted: they shift within the day without a birth time.",
            },
        }

    try:
        birth_utc = birth_utc.astimezone(timezone.utc)
        personality = planetary_longitudes_utc(birth_utc)
        design_dt = design_datetime_utc(birth_utc, personality["Sun"])
        design = planetary_longitudes_utc(design_dt)
    except Exception as e:
        logger.error(f"Human Design computation failed: {e}", exc_info=True)
        return {"available": False, "reason": f"Could not compute: {e}"}

    result = build_bodygraph(personality, design)
    result.update({
        "available": True,
        "method": "ephemeris (kerykeion) — personality at birth, design at Sun −88° of arc",
        "birth_utc": birth_utc.isoformat(),
        "design_utc": design_dt.isoformat(),
    })
    result["summary"] = (
        f"{result['type']} {result['profile']} ({result['profile_name']}), "
        f"{result['authority']} authority. Strategy: {result['strategy']}."
    )
    return result
