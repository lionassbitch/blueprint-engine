"""
Birth-place resolution: free-text "City, Region, Country" → latitude, longitude,
IANA timezone. Needed for houses / Ascendant and for converting local birth
time to UTC.

Resolution order:
  1. Explicit coordinates on the payload (``birth_lat``/``birth_lng``/``birth_tz``)
  2. Nominatim (OpenStreetMap) via geopy — no API key; set
     ``GEOCODER_USER_AGENT`` to identify the deployment per Nominatim's policy
  3. Give up → caller degrades to a place-less chart

Timezone comes from ``timezonefinder`` (offline) once coordinates are known.
Set ``BLUEPRINT_DISABLE_GEOCODING=1`` to skip network lookups (tests, offline).
"""

import logging
import os
from typing import Callable, Optional

logger = logging.getLogger(__name__)

GeocodeFn = Callable[[str], Optional[dict]]


def _timezone_for(lat: float, lng: float) -> Optional[str]:
    try:
        from timezonefinder import TimezoneFinder
    except ImportError:  # pragma: no cover - dependency missing
        logger.warning("timezonefinder not installed; cannot resolve birth timezone.")
        return None
    tf = TimezoneFinder()
    return tf.timezone_at(lat=lat, lng=lng) or tf.closest_timezone_at(lat=lat, lng=lng)


def _nominatim(place: str) -> Optional[dict]:
    if os.environ.get("BLUEPRINT_DISABLE_GEOCODING"):
        return None
    try:
        from geopy.geocoders import Nominatim
        from geopy.exc import GeopyError
    except ImportError:  # pragma: no cover - dependency missing
        logger.warning("geopy not installed; cannot geocode birth place.")
        return None
    try:
        geocoder = Nominatim(
            user_agent=os.environ.get("GEOCODER_USER_AGENT", "blueprint-engine (exsuvera.com)"),
            timeout=int(os.environ.get("GEOCODER_TIMEOUT_SECONDS", "10")),
        )
        hit = geocoder.geocode(place, exactly_one=True, language="en")
    except GeopyError as e:
        logger.warning(f"Geocoding failed for '{place}': {e}")
        return None
    except Exception as e:  # network / SSL / anything else — never break the pipeline
        logger.warning(f"Geocoding error for '{place}': {e}")
        return None
    if not hit:
        return None
    return {"lat": float(hit.latitude), "lng": float(hit.longitude), "display_name": hit.address, "source": "nominatim"}


def resolve_birth_place(place: Optional[str],
                        lat: Optional[float] = None,
                        lng: Optional[float] = None,
                        tz_str: Optional[str] = None,
                        geocode: GeocodeFn = _nominatim) -> Optional[dict]:
    """
    Return ``{lat, lng, tz_str, display_name, source}`` or ``None`` when the
    place cannot be resolved. ``geocode`` is injectable for tests.
    """
    if lat is not None and lng is not None:
        result = {"lat": float(lat), "lng": float(lng), "display_name": place or f"{lat}, {lng}", "source": "payload"}
    else:
        place = (place or "").strip()
        if not place:
            return None
        result = geocode(place)
        if not result:
            logger.info(f"Birth place '{place}' could not be geocoded.")
            return None
        result.setdefault("display_name", place)
        result.setdefault("source", "geocoder")

    result["query"] = place
    result["tz_str"] = tz_str or _timezone_for(result["lat"], result["lng"])
    if not result["tz_str"]:
        logger.warning(f"No timezone found for {result['lat']}, {result['lng']}")
        return None
    return result
