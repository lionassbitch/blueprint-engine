"""
TASK 2: Archetypal Profiling Module
Blueprint Engine Orchestrator — Exsuvera LLC / LAB

Builds the "ancient wisdom" layer of the Blueprint from birth data:
  * Numerology — Life Path (with business profiles), Birthday, Expression,
    Personal Year
  * Chinese zodiac — animal / element / polarity
  * Astrology — tropical natal chart via kerykeion (Sun, Moon, Rising,
    planets, houses, element balance)
  * Human Design — Type, Strategy, Authority, Profile, channels, from real
    planetary positions (replaces the former birth_year % 5 placeholder)
  * Gene Keys — Activation Sequence from the same positions

Values blueprint-chat already computed (payload v2 ``cosmic.computed``) are
merged rather than recomputed; only ``cosmic.systems_requested`` systems run.
Missing birth time / place degrade the output and are reported in
``data_quality.notes`` instead of being faked.
"""

import json
import logging
from datetime import date, datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo

try:
    from .geocoding import resolve_birth_place
    from .natal_chart import compute_natal_chart, parse_birth_time
    from .human_design import compute_human_design, TYPE_PROFILES as HD_TYPE_PROFILES
except ImportError:  # modules/ is on sys.path directly (orchestrator style)
    from geocoding import resolve_birth_place
    from natal_chart import compute_natal_chart, parse_birth_time
    from human_design import compute_human_design, TYPE_PROFILES as HD_TYPE_PROFILES

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────
# Numerology: Life Path Number
# ─────────────────────────────────────────────────────────────

MASTER_NUMBERS = {11, 22, 33}

LIFE_PATH_PROFILES = {
    1: {
        "title": "The Leader",
        "leadership_style": (
            "Life Path 1s are natural pioneers. In business, they lead from the front — "
            "they are most effective when they own their vision completely and resist the "
            "urge to seek consensus before acting. They thrive as the face of their brand."
        ),
        "business_strengths": (
            "Independent thinking, bold decision-making, original ideas, the ability to "
            "start things from scratch, and an innate drive that others find magnetic."
        ),
        "blindspots": (
            "Stubbornness, difficulty delegating, and a tendency to burn out from trying "
            "to do everything alone. Can struggle with collaboration and receiving feedback."
        ),
        "ideal_business_model": (
            "Solo expert brands, personal coaching, consulting, or any model where their "
            "individual authority is the product. Avoid committee-driven structures."
        ),
        "marketing_style": (
            "Bold, direct, and personal. Marketing that positions them as THE authority — "
            "not one of many. Personal brand over company brand. First-person storytelling."
        )
    },
    2: {
        "title": "The Collaborator",
        "leadership_style": (
            "Life Path 2s lead through partnership and diplomacy. They are exceptional at "
            "building teams and creating harmony. Their power is in relationships, not solo authority."
        ),
        "business_strengths": (
            "Emotional intelligence, listening skills, partnership building, mediation, "
            "and the ability to make clients feel deeply seen and understood."
        ),
        "blindspots": (
            "Indecisiveness, people-pleasing, and undervaluing their own contributions. "
            "Can give too much and price too low out of fear of conflict."
        ),
        "ideal_business_model": (
            "Partnership-based ventures, coaching with strong community elements, "
            "consulting that involves facilitation, or service businesses built on trust."
        ),
        "marketing_style": (
            "Warm, relational, and community-focused. Testimonials and social proof are "
            "powerful. Content that makes the audience feel understood and not alone."
        )
    },
    3: {
        "title": "The Communicator",
        "leadership_style": (
            "Life Path 3s lead through inspiration and expression. They energize rooms, "
            "captivate audiences, and make complex ideas feel accessible and exciting."
        ),
        "business_strengths": (
            "Creativity, communication, storytelling, performance, and the ability to "
            "make their brand feel alive and entertaining."
        ),
        "blindspots": (
            "Scattered energy, difficulty finishing projects, and a tendency to start "
            "new ideas before completing existing ones. Can avoid the 'boring' business fundamentals."
        ),
        "ideal_business_model": (
            "Content creation, speaking, coaching with a strong entertainment element, "
            "group programs, and any model that leverages their voice and personality."
        ),
        "marketing_style": (
            "High energy, entertaining, and story-driven. Video content is their natural medium. "
            "Humor and authenticity resonate more than polished perfection."
        )
    },
    4: {
        "title": "The Builder",
        "leadership_style": (
            "Life Path 4s lead through structure, reliability, and mastery. They build "
            "things that last. Clients trust them because they are consistent and thorough."
        ),
        "business_strengths": (
            "Systems thinking, discipline, attention to detail, follow-through, and the "
            "ability to build sustainable operations that don't depend on chaos."
        ),
        "blindspots": (
            "Rigidity, resistance to change, and a tendency to over-prepare before launching. "
            "Can get stuck in planning mode and delay execution indefinitely."
        ),
        "ideal_business_model": (
            "Productized services, systems-based coaching, training programs with clear "
            "frameworks, and any model that rewards consistency and depth over novelty."
        ),
        "marketing_style": (
            "Educational, process-oriented, and trust-building. Content that demonstrates "
            "expertise through depth. Case studies and step-by-step frameworks perform well."
        )
    },
    5: {
        "title": "The Freedom Seeker",
        "leadership_style": (
            "Life Path 5s lead through adaptability and adventure. They are most effective "
            "in dynamic environments and lose energy in rigid, repetitive structures."
        ),
        "business_strengths": (
            "Versatility, salesmanship, networking, the ability to pivot quickly, and "
            "a natural charisma that draws people in."
        ),
        "blindspots": (
            "Inconsistency, commitment issues, and a tendency to abandon projects when "
            "they stop feeling exciting. Can struggle with the long game."
        ),
        "ideal_business_model": (
            "Variety-based offerings, speaking, travel-integrated work, consulting across "
            "industries, or any model that allows freedom of movement and expression."
        ),
        "marketing_style": (
            "Spontaneous, experiential, and trend-aware. Short-form content, live events, "
            "and real-time engagement. Authenticity over polish."
        )
    },
    6: {
        "title": "The Nurturer",
        "leadership_style": (
            "Life Path 6s lead through care, responsibility, and service. They build "
            "businesses that genuinely improve people's lives and feel called to serve."
        ),
        "business_strengths": (
            "Deep empathy, client retention, community building, and the ability to create "
            "transformational experiences that clients rave about."
        ),
        "blindspots": (
            "Over-giving, difficulty charging what they're worth, and taking on clients' "
            "problems as their own. Burnout is a real risk."
        ),
        "ideal_business_model": (
            "Coaching, healing, education, community-based programs, and any service "
            "model where the transformation of others is the core product."
        ),
        "marketing_style": (
            "Heart-led, values-driven, and transformation-focused. Before-and-after stories, "
            "client testimonials, and content that communicates genuine care."
        )
    },
    7: {
        "title": "The Seeker",
        "leadership_style": (
            "Life Path 7s lead through wisdom and expertise. They are the researchers, "
            "the deep thinkers, the ones clients come to for answers no one else has."
        ),
        "business_strengths": (
            "Analytical depth, intellectual authority, the ability to synthesize complex "
            "information, and a natural gravitas that commands respect."
        ),
        "blindspots": (
            "Isolation, difficulty marketing themselves, and a tendency to over-intellectualize "
            "rather than connect emotionally. Can struggle with visibility."
        ),
        "ideal_business_model": (
            "Expert consulting, research-based products, high-ticket advisory, and any "
            "model that rewards depth of knowledge over breadth of reach."
        ),
        "marketing_style": (
            "Thought leadership, long-form content, podcasts, and written work. "
            "Quality over quantity. Positioning as the expert's expert."
        )
    },
    8: {
        "title": "The Powerhouse",
        "leadership_style": (
            "Life Path 8s are built for business. They understand power, money, and "
            "authority intuitively. They lead with confidence and expect results."
        ),
        "business_strengths": (
            "Financial acumen, executive presence, the ability to think at scale, "
            "and a natural magnetism around wealth and success."
        ),
        "blindspots": (
            "Workaholism, controlling tendencies, and a tendency to measure self-worth "
            "by financial results. Can be perceived as intimidating or transactional."
        ),
        "ideal_business_model": (
            "High-ticket offers, scaling to agency or team model, investments, and any "
            "model that rewards ambition and rewards big thinking."
        ),
        "marketing_style": (
            "Results-focused, aspirational, and authority-driven. Metrics, outcomes, "
            "and transformation at scale. Premium positioning is essential."
        )
    },
    9: {
        "title": "The Humanitarian",
        "leadership_style": (
            "Life Path 9s lead through vision and purpose. They are most powerful when "
            "their business is connected to a mission larger than profit."
        ),
        "business_strengths": (
            "Visionary thinking, universal appeal, the ability to inspire movements, "
            "and a natural wisdom that comes from having lived fully."
        ),
        "blindspots": (
            "Difficulty with endings, giving too much without receiving, and a tendency "
            "to sacrifice personal needs for the greater good."
        ),
        "ideal_business_model": (
            "Mission-driven brands, education, community platforms, and any model "
            "that creates systemic change, not just individual transformation."
        ),
        "marketing_style": (
            "Story-driven, purpose-led, and emotionally resonant. Content that connects "
            "personal experience to universal truth. Legacy over lifestyle."
        )
    },
    11: {
        "title": "The Intuitive Visionary (Master Number)",
        "leadership_style": (
            "Master Number 11s are visionary leaders who operate on intuition and inspiration. "
            "They often sense market shifts before they happen and lead through their ability "
            "to illuminate what others cannot yet see."
        ),
        "business_strengths": (
            "Visionary insight, inspirational communication, the ability to channel ideas "
            "that feel ahead of their time, and a natural magnetism."
        ),
        "blindspots": (
            "Nervous energy, self-doubt despite enormous talent, and a tendency to "
            "oscillate between brilliance and paralysis. The gap between vision and execution is wide."
        ),
        "ideal_business_model": (
            "Thought leadership, speaking, spiritual or transformational coaching, "
            "and any model that allows them to operate as a conduit for bigger ideas."
        ),
        "marketing_style": (
            "Inspirational, visionary, and deeply personal. Content that feels like "
            "a transmission, not a transaction. Authenticity is non-negotiable."
        )
    },
    22: {
        "title": "The Master Builder (Master Number)",
        "leadership_style": (
            "Master Number 22s are the architects of the possible. They have the vision "
            "of an 11 and the execution capacity of a 4. They build empires."
        ),
        "business_strengths": (
            "Ability to think at massive scale, combine vision with practicality, "
            "lead large teams, and create lasting institutions."
        ),
        "blindspots": (
            "Overwhelm from the weight of their own vision, perfectionism, and a tendency "
            "to take on more than any one person can carry."
        ),
        "ideal_business_model": (
            "Scalable platforms, organizations, or movements. Any model designed to "
            "outlast the founder and create generational impact."
        ),
        "marketing_style": (
            "Legacy-focused, ambitious, and visionary. Content that communicates "
            "the scale of the mission, not just the immediate offer."
        )
    },
    33: {
        "title": "The Master Teacher (Master Number)",
        "leadership_style": (
            "Master Number 33s lead through unconditional service and teaching. "
            "They are rare and carry a responsibility to uplift humanity through their work."
        ),
        "business_strengths": (
            "Deep compassion, masterful teaching ability, the capacity to heal and "
            "transform at a profound level, and universal appeal."
        ),
        "blindspots": (
            "Martyrdom, self-sacrifice to the point of depletion, and difficulty "
            "maintaining boundaries with clients or causes."
        ),
        "ideal_business_model": (
            "Education, healing arts, spiritual leadership, and any model where "
            "the transformation of others is the highest calling."
        ),
        "marketing_style": (
            "Deeply human, compassionate, and purpose-driven. Content that teaches "
            "and heals simultaneously. The message IS the marketing."
        )
    }
}


def reduce_to_single_digit(n: int) -> int:
    """Reduce a number to a single digit, preserving master numbers 11, 22, 33."""
    while n > 9 and n not in MASTER_NUMBERS:
        n = sum(int(d) for d in str(n))
    return n


def calculate_life_path(birthday_str: str) -> dict:
    """
    Calculate Life Path Number from a birthday string (YYYY-MM-DD).

    Example: 1981-07-14 → 1+9+8+1+0+7+1+4 = 31 → 3+1 = 4
    """
    try:
        bday = date.fromisoformat(birthday_str)
    except (ValueError, TypeError):
        return {"error": f"Invalid birthday format: {birthday_str}. Expected YYYY-MM-DD."}

    digits = [int(d) for d in birthday_str.replace("-", "") if d.isdigit()]
    total = sum(digits)
    life_path = reduce_to_single_digit(total)

    calculation_str = (
        f"{'+'.join(str(d) for d in digits)} = {total} → "
        f"{'+'.join(str(d) for d in str(total))} = {life_path}"
        if total > 9 and total not in MASTER_NUMBERS
        else f"{'+'.join(str(d) for d in digits)} = {total}"
    )

    profile = LIFE_PATH_PROFILES.get(life_path, {})

    return {
        "birthday": birthday_str,
        "calculation": calculation_str,
        "life_path_number": life_path,
        "is_master_number": life_path in MASTER_NUMBERS,
        "title": profile.get("title", f"Life Path {life_path}"),
        "leadership_style": profile.get("leadership_style", ""),
        "business_strengths": profile.get("business_strengths", ""),
        "blindspots": profile.get("blindspots", ""),
        "ideal_business_model": profile.get("ideal_business_model", ""),
        "marketing_style": profile.get("marketing_style", "")
    }


# ─────────────────────────────────────────────────────────────
# Numerology extras (Birthday, Expression, Personal Year)
# ─────────────────────────────────────────────────────────────

PYTHAGOREAN = {c: (i % 9) + 1 for i, c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ")}


def calculate_birthday_number(bday: date) -> int:
    return reduce_to_single_digit(bday.day)


def calculate_expression_number(full_name: Optional[str]) -> Optional[int]:
    """Expression/Destiny number from the full birth name (Pythagorean)."""
    if not full_name:
        return None
    letters = [c for c in full_name.upper() if c in PYTHAGOREAN]
    if not letters:
        return None
    return reduce_to_single_digit(sum(PYTHAGOREAN[c] for c in letters))


def calculate_personal_year(bday: date, today: Optional[date] = None) -> int:
    today = today or date.today()
    # The personal year turns over on the birthday.
    year = today.year if (today.month, today.day) >= (bday.month, bday.day) else today.year - 1
    total = sum(int(d) for d in f"{bday.month:02d}{bday.day:02d}{year}")
    n = total
    while n > 9:
        n = sum(int(d) for d in str(n))
    return n


# ─────────────────────────────────────────────────────────────
# Chinese zodiac (fallback when blueprint-chat did not send it)
# ─────────────────────────────────────────────────────────────

CHINESE_ANIMALS = ["Rat", "Ox", "Tiger", "Rabbit", "Dragon", "Snake",
                   "Horse", "Goat", "Monkey", "Rooster", "Dog", "Pig"]
# Heavenly-stem elements in pairs of years, anchored on 4 AD = Wood Rat.
CHINESE_ELEMENTS = ["Wood", "Fire", "Earth", "Metal", "Water"]


def calculate_chinese_zodiac(bday: date) -> dict:
    """
    Animal/element/polarity by year. The lunar new year falls between
    Jan 21 and Feb 20, so January/early-February births are flagged approximate
    (blueprint-chat sends the exact value when it has it).
    """
    year = bday.year
    approximate = False
    if (bday.month, bday.day) < (2, 5):
        year -= 1
        approximate = bday.month == 2 or bday.day >= 21
    animal = CHINESE_ANIMALS[(year - 4) % 12]
    element = CHINESE_ELEMENTS[((year - 4) % 10) // 2]
    return {"animal": animal, "element": element, "polarity": "yang" if year % 2 == 0 else "yin",
            "approximate": approximate}


# ─────────────────────────────────────────────────────────────
# Human Design — real chart (modules/human_design.py)
# ─────────────────────────────────────────────────────────────

HD_TYPE_PATTERNS = [
    ("manifesting generator", "Manifesting Generator"), ("mani gen", "Manifesting Generator"),
    (" mg", "Manifesting Generator"), ("generator", "Generator"), ("projector", "Projector"),
    ("manifestor", "Manifestor"), ("reflector", "Reflector"),
]


def self_reported_hd_type(known_data: Optional[str]) -> Optional[str]:
    text = f" {(known_data or '').lower()} "
    for needle, hd_type in HD_TYPE_PATTERNS:
        if needle in text:
            return hd_type
    return None


def _birth_utc(birthday: str, birth_time: Optional[str], place: Optional[dict]) -> Optional[datetime]:
    hm = parse_birth_time(birth_time)
    if hm is None or not place or not place.get("tz_str"):
        return None
    try:
        local = datetime.strptime(birthday, "%Y-%m-%d").replace(hour=hm[0], minute=hm[1], tzinfo=ZoneInfo(place["tz_str"]))
    except Exception as e:
        logger.warning(f"Could not build birth datetime: {e}")
        return None
    return local.astimezone(timezone.utc)


# ─────────────────────────────────────────────────────────────
# Main entry point
# ─────────────────────────────────────────────────────────────

ALL_SYSTEMS = ("numerology", "astrology", "chinese_zodiac", "human_design", "gene_keys")


def run_archetypal_profile(birthday: Optional[str],
                           birth_time: Optional[str],
                           birth_location: Optional[str],
                           cosmic: Optional[dict] = None,
                           full_name: Optional[str] = None,
                           geocode=None) -> dict:
    """
    Generate the archetypal profile from available birth data.

    Args:
        birthday: YYYY-MM-DD string
        birth_time: HH:MM string (24h, local to birth place) or None
        birth_location: free-text "City, Region, Country" or None
        cosmic: payload v2 ``cosmic`` block (known_data, systems_requested,
                computed.{numerology, astrology, chinese_zodiac}); optional
        full_name: used for the Expression number when the chat did not send it
        geocode: optional geocoder override (tests)
    """
    cosmic = cosmic or {}
    computed = cosmic.get("computed") or {}
    requested = cosmic.get("systems_requested")
    requested = [s for s in requested if s in ALL_SYSTEMS] if isinstance(requested, list) else list(ALL_SYSTEMS)

    profile = {
        "available": False,
        "systems_requested": requested,
        "systems_computed": [],
        "known_data": cosmic.get("known_data") or "",
        "data_quality": {
            "birthday": bool(birthday),
            "birth_time": False,
            "birth_place": False,
            "notes": [],
        },
        "numerology": None,
        "chinese_zodiac": None,
        "astrology": None,
        "human_design": None,
        "gene_keys": None,
        "summary": "",
    }

    if not birthday:
        profile["summary"] = (
            "No birthday was provided. Archetypal profiling was not available for this session. "
            "Recommend the subject provide birth data for an enhanced version of their Blueprint."
        )
        return profile

    try:
        bday = date.fromisoformat(birthday)
    except (TypeError, ValueError):
        profile["summary"] = f"Birthday '{birthday}' is not a valid YYYY-MM-DD date; archetypal profiling skipped."
        profile["data_quality"]["notes"].append(profile["summary"])
        return profile

    profile["available"] = True
    notes = profile["data_quality"]["notes"]
    summary_bits = []

    # ── Numerology ───────────────────────────────────────────
    if "numerology" in requested:
        numerology = calculate_life_path(birthday)
        chat_num = computed.get("numerology") or {}
        numerology["birthday_number"] = _as_int(chat_num.get("birthday_number")) or calculate_birthday_number(bday)
        numerology["expression_number"] = _as_int(chat_num.get("expression_number")) or calculate_expression_number(full_name)
        numerology["personal_year"] = _as_int(chat_num.get("personal_year")) or calculate_personal_year(bday)
        if chat_num.get("life_path") and _as_int(chat_num.get("life_path")) != numerology["life_path_number"]:
            notes.append(f"Chat-side Life Path {chat_num.get('life_path')} differs from engine Life Path "
                         f"{numerology['life_path_number']}; engine value used.")
        profile["numerology"] = numerology
        profile["systems_computed"].append("numerology")
        summary_bits.append(f"Life Path {numerology['life_path_number']} — {numerology['title']}")

    # ── Chinese zodiac ───────────────────────────────────────
    if "chinese_zodiac" in requested:
        cz = computed.get("chinese_zodiac")
        if cz and cz.get("animal"):
            cz = {"animal": cz.get("animal"), "element": cz.get("element"), "polarity": cz.get("polarity"),
                  "boundary": cz.get("boundary", "lichun"), "approximate": False, "source": "blueprint-chat"}
        else:
            cz = calculate_chinese_zodiac(bday)
            cz["source"] = "engine"
        profile["chinese_zodiac"] = cz
        profile["systems_computed"].append("chinese_zodiac")
        summary_bits.append(f"{cz.get('element')} {cz.get('animal')}")

    # ── Birth place → coordinates/timezone ───────────────────
    place = None
    needs_chart = any(s in requested for s in ("astrology", "human_design", "gene_keys"))
    if needs_chart and birth_location:
        kwargs = {"geocode": geocode} if geocode else {}
        place = resolve_birth_place(birth_location, **kwargs)
        if not place:
            notes.append(f"Birth place '{birth_location}' could not be geocoded; houses, Rising sign and Human Design "
                         f"Type are unavailable.")
    elif needs_chart:
        notes.append("No birth place provided; houses, Rising sign and Human Design Type are unavailable.")
    profile["data_quality"]["birth_place"] = bool(place)
    profile["data_quality"]["birth_time"] = parse_birth_time(birth_time) is not None
    if needs_chart and not profile["data_quality"]["birth_time"]:
        notes.append("No birth time provided; chart cast for noon (planet signs reliable, angles unavailable).")
    if place:
        profile["birth_place"] = {k: place.get(k) for k in ("display_name", "lat", "lng", "tz_str", "source")}

    # ── Astrology (natal chart) ──────────────────────────────
    if "astrology" in requested:
        chart = compute_natal_chart(birthday, birth_time, place)
        chat_astro = computed.get("astrology") or {}
        if chart.get("available"):
            engine_sun = chart["planets"]["Sun"]["sign"]
            if chat_astro.get("sun_sign") and chat_astro["sun_sign"] != engine_sun:
                notes.append(f"Chat-side Sun sign {chat_astro['sun_sign']} differs from ephemeris {engine_sun}; "
                             f"engine value used.")
            summary_bits.append(chart["big_three"])
            profile["systems_computed"].append("astrology")
        elif chat_astro.get("sun_sign"):
            chart = {"available": True, "precision": "sun_sign_only", "planets": {"Sun": {"sign": chat_astro["sun_sign"]}},
                     "big_three": f"{chat_astro['sun_sign']} Sun", "notes": [chart.get("reason", "")]}
            summary_bits.append(chart["big_three"])
        profile["astrology"] = chart

    # ── Human Design + Gene Keys ─────────────────────────────
    if "human_design" in requested or "gene_keys" in requested:
        birth_utc = _birth_utc(birthday, birth_time, place)
        hd = compute_human_design(birth_utc, birthday)
        reported = self_reported_hd_type(cosmic.get("known_data"))
        if reported:
            hd["self_reported_type"] = reported
            if hd.get("available") and hd.get("type") != reported:
                notes.append(f"Subject believes they are a {reported}; the computed chart says {hd['type']}. "
                             f"Address the discrepancy gently — birth-time accuracy matters.")
        if "human_design" in requested:
            if not hd.get("available") and reported:
                hd.update({"type_source": "self_reported", "type": reported, **HD_TYPE_PROFILES[reported]})
            profile["human_design"] = hd
            if hd.get("available"):
                profile["systems_computed"].append("human_design")
                summary_bits.append(f"Human Design: {hd['type']} {hd['profile']}, {hd['authority']} authority")
            elif hd.get("type"):
                summary_bits.append(f"Human Design: {hd['type']} (self-reported; chart needs birth time + place)")
            else:
                summary_bits.append("Human Design: not determinable without exact birth time and place")
        if "gene_keys" in requested and hd.get("gene_keys"):
            profile["gene_keys"] = hd["gene_keys"]
            profile["systems_computed"].append("gene_keys")
            lw = hd["gene_keys"]["activation_sequence"]["lifes_work"]
            summary_bits.append(f"Gene Key {lw['key']} (Life's Work)")

    profile["summary"] = ". ".join(summary_bits) + "." if summary_bits else "No archetypal systems were requested."
    return profile


def _as_int(value) -> Optional[int]:
    try:
        return int(str(value).strip()) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


# ─────────────────────────────────────────────────────────────
# Standalone test
# ─────────────────────────────────────────────────────────────

if __name__ == "__main__":
    result = run_archetypal_profile(
        birthday="1991-11-04",
        birth_time="06:40",
        birth_location="San Antonio, Texas, USA",
        full_name="Marcus Rivera",
    )
    print(json.dumps(result, indent=2, default=str))
