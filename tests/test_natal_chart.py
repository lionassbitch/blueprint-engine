from datetime import datetime, timezone

import pytest

from natal_chart import (
    compute_natal_chart,
    design_datetime_utc,
    parse_birth_time,
    planetary_longitudes_utc,
)

SAN_ANTONIO = {"lat": 29.4241, "lng": -98.4936, "tz_str": "America/Chicago",
               "display_name": "San Antonio, Texas, United States"}


@pytest.mark.parametrize("raw,expected", [
    ("06:40", (6, 40)), ("18:05", (18, 5)), ("6:40 AM", (6, 40)), ("6:40pm", (18, 40)),
    ("12:00 AM", (0, 0)), ("0640", (6, 40)), ("", None), (None, None), ("unknown", None), ("noonish", None),
])
def test_parse_birth_time(raw, expected):
    assert parse_birth_time(raw) == expected


def test_exact_chart_has_angles_and_houses():
    chart = compute_natal_chart("1991-11-04", "06:40", SAN_ANTONIO)

    assert chart["available"] is True
    assert chart["precision"] == "exact"
    assert chart["house_system"] == "Placidus"
    assert chart["planets"]["Sun"]["sign"] == "Scorpio"
    assert chart["planets"]["Moon"]["sign"] == "Libra"
    assert chart["ascendant"]["sign"] == "Scorpio"
    assert chart["midheaven"]["sign"] == "Leo"
    assert chart["planets"]["Sun"]["house"] == 1
    assert len(chart["houses"]) == 12
    assert chart["big_three"] == "Scorpio Sun, Libra Moon, Scorpio Rising"
    assert chart["chart_ruler"] == "Pluto"
    assert chart["dominant_element"] in {"Fire", "Earth", "Air", "Water"}
    assert chart["birth"]["tz_str"] == "America/Chicago"
    assert chart["birth"]["utc_datetime"].startswith("1991-11-04T12:40")
    assert "Ascendant in Scorpio" in chart["summary"]


def test_missing_birth_time_drops_angles_and_flags_moon():
    chart = compute_natal_chart("1991-11-04", None, SAN_ANTONIO)

    assert chart["precision"] == "no_birth_time"
    assert chart["ascendant"] is None
    assert chart["houses"] is None
    assert chart["house_system"] is None
    assert "house" not in chart["planets"]["Sun"]
    assert chart["planets"]["Sun"]["sign"] == "Scorpio"
    assert chart["planets"]["Moon"]["uncertain"] is False
    assert any("Birth time unknown" in n for n in chart["notes"])
    assert "Rising" not in chart["big_three"]


def test_moon_sign_change_detected_without_birth_time():
    # 1991-11-05: Moon crosses from Libra into Scorpio during the day.
    chart = compute_natal_chart("1991-11-05", None, SAN_ANTONIO)
    moon = chart["planets"]["Moon"]
    assert moon["uncertain"] is True
    assert moon["possible_signs"] == ["Libra", "Scorpio"]
    assert "Libra or Scorpio Moon (time needed)" in chart["big_three"]


def test_missing_birth_place_uses_utc_noon():
    chart = compute_natal_chart("1991-11-04", "06:40", None)
    assert chart["precision"] == "no_birth_place"
    assert chart["ascendant"] is None
    assert chart["birth"]["place"] is None
    assert chart["birth"]["utc_datetime"].startswith("1991-11-04T12:00")
    assert chart["planets"]["Sun"]["sign"] == "Scorpio"


def test_date_only_chart():
    chart = compute_natal_chart("1991-11-04", "", None)
    assert chart["precision"] == "date_only"
    assert chart["planets"]["Sun"]["sign"] == "Scorpio"
    assert chart["ascendant"] is None


def test_unparseable_time_is_reported_not_fatal():
    chart = compute_natal_chart("1991-11-04", "around dawn", SAN_ANTONIO)
    assert chart["precision"] == "no_birth_time"
    assert any("could not be parsed" in n for n in chart["notes"])


def test_invalid_birthday():
    chart = compute_natal_chart("11/04/1991", "06:40", SAN_ANTONIO)
    assert chart["available"] is False
    assert "Invalid birthday" in chart["reason"]


def test_design_datetime_is_88_degrees_of_solar_arc_before_birth():
    birth = datetime(1991, 11, 4, 12, 40, tzinfo=timezone.utc)
    natal = planetary_longitudes_utc(birth)
    design = design_datetime_utc(birth, natal["Sun"])
    design_sun = planetary_longitudes_utc(design)["Sun"]

    arc = (natal["Sun"] - design_sun) % 360
    assert abs(arc - 88.0) < 0.01
    assert 80 < (birth - design).days < 95
    assert natal["Earth"] == pytest.approx((natal["Sun"] + 180) % 360)
    assert natal["South Node"] == pytest.approx((natal["North Node"] + 180) % 360)
