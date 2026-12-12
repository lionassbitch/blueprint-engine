import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "modules"))

os.environ.setdefault("BLUEPRINT_DISABLE_GEOCODING", "1")

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def payload_v2() -> dict:
    return json.loads((FIXTURES / "payload_v2_marcus.json").read_text())


@pytest.fixture
def payload_v1() -> dict:
    return json.loads((FIXTURES / "payload_v1_legacy.json").read_text())


@pytest.fixture
def san_antonio():
    """Offline geocoder stub for San Antonio, TX."""
    def geocode(place: str):
        return {"lat": 29.4241, "lng": -98.4936, "display_name": "San Antonio, Texas, United States",
                "source": "stub"}
    return geocode
