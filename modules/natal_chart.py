"""
Natal chart computation (tropical, Placidus) via kerykeion's bundled
ephemeris — fully offline once installed.

Degrades gracefully:
  * no birth time   → planets computed at local noon; Moon sign checked across
                      the whole day; Ascendant/houses omitted
  * no birth place  → planets computed in UTC; Ascendant/houses omitted
  * neither         → date-only chart (Sun, outer planets, approximate Moon)
"""

import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

SIGN_NAMES = {
    "Ari": "Aries", "Tau": "Taurus", "Gem": "Gemini", "Can": "Cancer",
    "Leo": "Leo", "Vir": "Virgo", "Lib": "Libra", "Sco": "Scorpio",
    "Sag": "Sagittarius", "Cap": "Capricorn", "Aqu": "Aquarius", "Pis": "Pisces",
}
SIGN_ORDER = list(SIGN_NAMES.values())

SIGN_META = {
    "Aries": ("Fire", "Cardinal", "Mars", "initiates fast, competes, leads from the front"),
    "Taurus": ("Earth", "Fixed", "Venus", "builds slowly, values quality, monetises craft"),
    "Gemini": ("Air", "Mutable", "Mercury", "communicates, networks, runs many threads at once"),
    "Cancer": ("Water", "Cardinal", "Moon", "nurtures a loyal base, protective of the brand"),
    "Leo": ("Fire", "Fixed", "Sun", "performs, personal-brand magnetism, needs the stage"),
    "Virgo": ("Earth", "Mutable", "Mercury", "systematises, refines, delivers precise service"),
    "Libra": ("Air", "Cardinal", "Venus", "partners, designs, sells through relationships"),
    "Scorpio": ("Water", "Fixed", "Pluto", "goes deep, transforms, commands through intensity"),
    "Sagittarius": ("Fire", "Mutable", "Jupiter", "expands, teaches, sells the vision"),
    "Capricorn": ("Earth", "Cardinal", "Saturn", "executes long game, authority, structure"),
    "Aquarius": ("Air", "Fixed", "Uranus", "innovates, builds community, disrupts the category"),
    "Pisces": ("Water", "Mutable", "Neptune", "imagines, heals, sells through feeling"),
}

PLANET_ATTRS = [
    ("sun", "Sun"), ("moon", "Moon"), ("mercury", "Mercury"), ("venus", "Venus"),
    ("mars", "Mars"), ("jupiter", "Jupiter"), ("saturn", "Saturn"), ("uranus", "Uranus"),
    ("neptune", "Neptune"), ("pluto", "Pluto"), ("true_north_lunar_node", "North Node"),
    ("chiron", "Chiron"),
]
HOUSE_ATTRS = [
    "first_house", "second_house", "third_house", "fourth_house", "fifth_house", "sixth_house",
    "seventh_house", "eighth_house", "ninth_house", "tenth_house", "eleventh_house", "twelfth_house",
]
HOUSE_NUMBERS = {
    "First_House": 1, "Second_House": 2, "Third_House": 3, "Fourth_House": 4,
    "Fifth_House": 5, "Sixth_House": 6, "Seventh_House": 7, "Eighth_House": 8,
    "Ninth_House": 9, "Tenth_House": 10, "Eleventh_House": 11, "Twelfth_House": 12,
}


def parse_birth_time(birth_time: Optional[str]) -> Optional[tuple]:
    """'HH:MM' (24h) or 'h:MM AM/PM' → (hour, minute); None when unusable."""
    if not birth_time:
        return None
    s = str(birth_time).strip().upper().replace(".", "")
    if not s or s in ("UNKNOWN", "N/A", "NULL", "NONE"):
        return None
    for fmt in ("%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M%p", "%I %p", "%I%p", "%H%M"):
        try:
            t = datetime.strptime(s, fmt)
            return t.hour, t.minute
        except ValueError:
            continue
    return None


def _subject(year: int, month: int, day: int, hour: int, minute: int,
             lat: float, lng: float, tz_str: str, seconds: int = 0):
    from kerykeion import AstrologicalSubjectFactory
    return AstrologicalSubjectFactory.from_birth_data(
        "Subject", year, month, day, hour, minute,
        lng=lng, lat=lat, tz_str=tz_str, online=False,
        suppress_geonames_warning=True, seconds=seconds,
    )


def _point(p, with_house: bool) -> dict:
    sign = SIGN_NAMES.get(p.sign, p.sign)
    out = {
        "sign": sign,
        "degree": round(float(p.position), 2),
        "absolute_degree": round(float(p.abs_pos), 4),
        "element": SIGN_META[sign][0],
        "modality": SIGN_META[sign][1],
        "retrograde": bool(getattr(p, "retrograde", False) or False),
    }
    if with_house:
        out["house"] = HOUSE_NUMBERS.get(getattr(p, "house", None))
    return out


def _format(point: dict, label: str) -> str:
    s = f"{label} in {point['sign']} {point['degree']:.0f}°"
    if point.get("house"):
        s += f" (house {point['house']})"
    if point.get("retrograde"):
        s += " Rx"
    return s


def compute_natal_chart(birthday: str,
                        birth_time: Optional[str],
                        place: Optional[dict]) -> dict:
    """
    Args:
        birthday: 'YYYY-MM-DD'
        birth_time: 'HH:MM' local to the birth place, or None
        place: ``resolve_birth_place()`` result (lat/lng/tz_str) or None
    """
    try:
        bday = datetime.strptime(birthday, "%Y-%m-%d")
    except (TypeError, ValueError):
        return {"available": False, "reason": f"Invalid birthday: {birthday!r} (expected YYYY-MM-DD)."}

    hm = parse_birth_time(birth_time)
    has_time = hm is not None
    has_place = bool(place and place.get("tz_str"))

    notes: List[str] = []
    if has_time and has_place:
        precision = "exact"
    elif has_place:
        precision = "no_birth_time"
        notes.append("Birth time unknown: chart cast for 12:00 local. Ascendant, Midheaven and houses are omitted; "
                     "the Moon sign is verified across the whole birth day.")
    elif has_time:
        precision = "no_birth_place"
        notes.append("Birth place unknown: time zone could not be determined, so the chart is cast for 12:00 UTC. "
                     "Ascendant, Midheaven and houses are omitted.")
    else:
        precision = "date_only"
        notes.append("Neither birth time nor birth place known: chart cast for 12:00 UTC. Planetary signs are reliable; "
                     "Ascendant, Midheaven and houses are omitted; the Moon sign is checked across the day.")
    if birth_time and not has_time:
        notes.append(f"Birth time '{birth_time}' could not be parsed; treated as unknown.")

    if has_place:
        lat, lng, tz_str = place["lat"], place["lng"], place["tz_str"]
    else:
        lat, lng, tz_str = 0.0, 0.0, "UTC"
    hour, minute = hm if (has_time and has_place) else (12, 0)

    try:
        subject = _subject(bday.year, bday.month, bday.day, hour, minute, lat, lng, tz_str)
    except Exception as e:
        logger.error(f"Natal chart computation failed: {e}", exc_info=True)
        return {"available": False, "reason": f"Chart computation failed: {e}"}

    with_angles = precision == "exact"
    planets: Dict[str, dict] = {}
    for attr, label in PLANET_ATTRS:
        p = getattr(subject, attr, None)
        if p is not None:
            planets[label] = _point(p, with_angles)

    chart = {
        "available": True,
        "system": "tropical",
        "house_system": "Placidus" if with_angles else None,
        "precision": precision,
        "notes": notes,
        "birth": {
            "date": birthday,
            "time": f"{hm[0]:02d}:{hm[1]:02d}" if has_time else None,
            "place": place.get("display_name") if has_place else None,
            "lat": lat if has_place else None,
            "lng": lng if has_place else None,
            "tz_str": tz_str if has_place else None,
            "utc_datetime": subject.iso_formatted_utc_datetime,
        },
        "planets": planets,
        "ascendant": None,
        "midheaven": None,
        "houses": None,
    }

    if with_angles:
        chart["ascendant"] = _point(subject.ascendant, False)
        chart["midheaven"] = _point(subject.medium_coeli, False)
        chart["houses"] = {
            str(i + 1): {"sign": SIGN_NAMES.get(h.sign, h.sign), "degree": round(float(h.position), 2)}
            for i, h in enumerate(getattr(subject, a) for a in HOUSE_ATTRS)
        }
        chart["chart_ruler"] = SIGN_META[chart["ascendant"]["sign"]][2]

    # Moon moves ~13°/day — without a time, check whether the sign changes that day.
    if not has_time:
        try:
            start = _subject(bday.year, bday.month, bday.day, 0, 0, lat, lng, tz_str)
            end = _subject(bday.year, bday.month, bday.day, 23, 59, lat, lng, tz_str)
            signs = [SIGN_NAMES.get(start.moon.sign), SIGN_NAMES.get(end.moon.sign)]
            if signs[0] != signs[1]:
                planets["Moon"]["uncertain"] = True
                planets["Moon"]["possible_signs"] = signs
                notes.append(f"The Moon changed sign on the birth day ({signs[0]} → {signs[1]}); "
                             f"the exact birth time decides which applies.")
            else:
                planets["Moon"]["uncertain"] = False
        except Exception as e:  # pragma: no cover
            logger.warning(f"Moon-range check failed: {e}")

    # Element / modality balance over the classical planets + angles.
    weights = {"Sun": 2, "Moon": 2, "Mercury": 1, "Venus": 1, "Mars": 1, "Jupiter": 1, "Saturn": 1}
    elements = {"Fire": 0, "Earth": 0, "Air": 0, "Water": 0}
    modalities = {"Cardinal": 0, "Fixed": 0, "Mutable": 0}
    for name, w in weights.items():
        pt = planets.get(name)
        if pt:
            elements[pt["element"]] += w
            modalities[pt["modality"]] += w
    if chart["ascendant"]:
        elements[chart["ascendant"]["element"]] += 2
        modalities[chart["ascendant"]["modality"]] += 2
    chart["elements"] = elements
    chart["modalities"] = modalities
    chart["dominant_element"] = max(elements, key=elements.get)
    chart["dominant_modality"] = max(modalities, key=modalities.get)

    lp = getattr(subject, "lunar_phase", None)
    if lp is not None:
        chart["lunar_phase"] = getattr(lp, "moon_phase_name", None)

    big_three = [f"{planets['Sun']['sign']} Sun", f"{planets['Moon']['sign']} Moon"]
    if planets["Moon"].get("uncertain"):
        big_three[1] = f"{' or '.join(planets['Moon']['possible_signs'])} Moon (time needed)"
    if chart["ascendant"]:
        big_three.append(f"{chart['ascendant']['sign']} Rising")
    chart["big_three"] = ", ".join(big_three)

    chart["business_keywords"] = {
        "sun": SIGN_META[planets["Sun"]["sign"]][3],
        "moon": SIGN_META[planets["Moon"]["sign"]][3],
        "rising": SIGN_META[chart["ascendant"]["sign"]][3] if chart["ascendant"] else None,
        "mars": SIGN_META[planets["Mars"]["sign"]][3] if "Mars" in planets else None,
        "saturn": SIGN_META[planets["Saturn"]["sign"]][3] if "Saturn" in planets else None,
    }

    lines = [_format(planets[n], n) for n in ("Sun", "Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn") if n in planets]
    if chart["ascendant"]:
        lines.insert(0, _format(chart["ascendant"], "Ascendant"))
        lines.append(_format(chart["midheaven"], "Midheaven"))
    chart["summary"] = "; ".join(lines)
    return chart


def design_datetime_utc(birth_utc: datetime, natal_sun_longitude: float) -> datetime:
    """
    Human Design "Design" moment: when the Sun was exactly 88° of solar arc
    before its natal position (~88 days before birth). Bisection on the
    ephemeris; accurate to under a minute.
    """
    target = (natal_sun_longitude - 88.0) % 360.0

    def sun_at(dt: datetime) -> float:
        s = _subject(dt.year, dt.month, dt.day, dt.hour, dt.minute, 0.0, 0.0, "UTC", seconds=dt.second)
        return float(s.sun.abs_pos)

    def diff(dt: datetime) -> float:
        # signed distance from target, in (-180, 180]
        d = (sun_at(dt) - target + 180.0) % 360.0 - 180.0
        return d

    lo = birth_utc - timedelta(days=95)
    hi = birth_utc - timedelta(days=81)
    d_lo, d_hi = diff(lo), diff(hi)
    if not (d_lo < 0 < d_hi):  # pragma: no cover - the Sun always covers 14° in 14 days
        raise ValueError("Design-time bracket failed")
    for _ in range(40):
        mid = lo + (hi - lo) / 2
        if diff(mid) < 0:
            lo = mid
        else:
            hi = mid
        if (hi - lo).total_seconds() < 30:
            break
    return lo + (hi - lo) / 2


def planetary_longitudes_utc(dt: datetime) -> Dict[str, float]:
    """Absolute ecliptic longitudes (tropical) of the Human Design planets at a UTC instant."""
    s = _subject(dt.year, dt.month, dt.day, dt.hour, dt.minute, 0.0, 0.0, "UTC", seconds=dt.second)
    sun = float(s.sun.abs_pos)
    node = float(s.true_north_lunar_node.abs_pos)
    return {
        "Sun": sun,
        "Earth": (sun + 180.0) % 360.0,
        "Moon": float(s.moon.abs_pos),
        "North Node": node,
        "South Node": (node + 180.0) % 360.0,
        "Mercury": float(s.mercury.abs_pos),
        "Venus": float(s.venus.abs_pos),
        "Mars": float(s.mars.abs_pos),
        "Jupiter": float(s.jupiter.abs_pos),
        "Saturn": float(s.saturn.abs_pos),
        "Uranus": float(s.uranus.abs_pos),
        "Neptune": float(s.neptune.abs_pos),
        "Pluto": float(s.pluto.abs_pos),
    }
