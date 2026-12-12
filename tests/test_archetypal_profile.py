from datetime import date

from task2_archetypal_profile import (
    calculate_chinese_zodiac,
    calculate_expression_number,
    calculate_life_path,
    calculate_personal_year,
    run_archetypal_profile,
    self_reported_hd_type,
)


def test_life_path_preserves_master_numbers():
    assert calculate_life_path("1981-07-14")["life_path_number"] == 4
    assert calculate_life_path("1991-11-04")["life_path_number"] == 8
    assert calculate_life_path("1971-07-17")["life_path_number"] == 33  # digits sum to 33 (master)
    assert calculate_life_path("1990-01-09")["life_path_number"] == 11  # 29 → 11 (master)
    assert calculate_life_path("not-a-date")["error"].startswith("Invalid birthday")


def test_numerology_extras():
    assert calculate_expression_number("Marcus Rivera") == 4  # 21 + 37 = 58 → 13 → 4
    assert calculate_expression_number("Ada") == 6            # 1 + 4 + 1
    assert calculate_expression_number("") is None
    assert calculate_personal_year(date(1991, 11, 4), today=date(2026, 12, 12)) == 7
    assert calculate_personal_year(date(1991, 11, 4), today=date(2026, 6, 1)) == 6


def test_chinese_zodiac():
    assert calculate_chinese_zodiac(date(1991, 11, 4)) == {"animal": "Goat", "element": "Metal", "polarity": "yin", "approximate": False}
    assert calculate_chinese_zodiac(date(1984, 6, 1))["animal"] == "Rat"
    assert calculate_chinese_zodiac(date(1984, 6, 1))["element"] == "Wood"
    early = calculate_chinese_zodiac(date(1992, 1, 15))
    assert early["animal"] == "Goat" and early["approximate"] is False
    boundary = calculate_chinese_zodiac(date(1992, 2, 2))
    assert boundary["approximate"] is True


def test_self_reported_type_detection():
    assert self_reported_hd_type("Scorpio sun, I think I'm a Generator") == "Generator"
    assert self_reported_hd_type("I'm a manifesting generator 3/5") == "Manifesting Generator"
    assert self_reported_hd_type("projector, life path 7") == "Projector"
    assert self_reported_hd_type("") is None


def test_full_profile_with_exact_birth_data(payload_v2, san_antonio):
    cosmic = payload_v2["cosmic"]
    profile = run_archetypal_profile("1991-11-04", "06:40", "San Antonio, Texas, USA",
                                     cosmic=cosmic, full_name="Marcus Rivera", geocode=san_antonio)

    assert profile["available"] is True
    assert profile["systems_computed"] == ["numerology", "chinese_zodiac", "astrology", "human_design", "gene_keys"]
    assert profile["data_quality"] == {
        "birthday": True, "birth_time": True, "birth_place": True,
        "notes": ["Subject believes they are a Generator; the computed chart says Reflector. "
                  "Address the discrepancy gently — birth-time accuracy matters."],
    }
    assert profile["birth_place"]["tz_str"] == "America/Chicago"

    # Chat-side values merged, not recomputed
    num = profile["numerology"]
    assert (num["life_path_number"], num["birthday_number"], num["expression_number"], num["personal_year"]) == (8, 4, 5, 7)
    assert profile["chinese_zodiac"]["source"] == "blueprint-chat"

    assert profile["astrology"]["precision"] == "exact"
    assert profile["astrology"]["big_three"] == "Scorpio Sun, Libra Moon, Scorpio Rising"
    assert profile["human_design"]["available"] is True
    assert profile["human_design"]["self_reported_type"] == "Generator"
    assert profile["gene_keys"]["activation_sequence"]["lifes_work"]["key"] == 44
    assert "Human Design: Reflector 5/1" in profile["summary"]
    assert "Gene Key 44" in profile["summary"]
    assert "birth_year" not in str(profile)  # the old placeholder is gone


def test_profile_without_birth_time_degrades_honestly(san_antonio):
    profile = run_archetypal_profile("1991-11-04", None, "San Antonio, Texas, USA",
                                     cosmic={"systems_requested": ["numerology", "astrology", "human_design"]},
                                     geocode=san_antonio)
    assert profile["data_quality"]["birth_time"] is False
    assert any("No birth time" in n for n in profile["data_quality"]["notes"])
    assert profile["astrology"]["precision"] == "no_birth_time"
    assert profile["astrology"]["ascendant"] is None
    hd = profile["human_design"]
    assert hd["available"] is False and hd["partial"] is True
    assert "type" not in hd
    assert "not determinable" in profile["summary"]
    assert profile["gene_keys"] is None  # not requested
    assert profile["chinese_zodiac"] is None  # not requested


def test_profile_without_place_uses_self_reported_type():
    profile = run_archetypal_profile("1991-11-04", "06:40", None,
                                     cosmic={"systems_requested": ["human_design"], "known_data": "I'm a Projector"})
    hd = profile["human_design"]
    assert hd["available"] is False
    assert hd["type"] == "Projector"
    assert hd["type_source"] == "self_reported"
    assert hd["strategy"] == "Wait for the invitation"
    assert "self-reported" in profile["summary"]
    assert any("No birth place" in n for n in profile["data_quality"]["notes"])


def test_profile_when_geocoding_fails():
    profile = run_archetypal_profile("1991-11-04", "06:40", "Nowhere, Atlantis",
                                     cosmic={"systems_requested": ["astrology"]}, geocode=lambda place: None)
    assert profile["data_quality"]["birth_place"] is False
    assert any("could not be geocoded" in n for n in profile["data_quality"]["notes"])
    assert profile["astrology"]["precision"] == "no_birth_place"


def test_profile_without_birthday():
    profile = run_archetypal_profile(None, None, None)
    assert profile["available"] is False
    assert "No birthday" in profile["summary"]


def test_profile_with_invalid_birthday():
    profile = run_archetypal_profile("04/11/1991", None, None)
    assert profile["available"] is False
    assert "not a valid" in profile["summary"]


def test_v1_payload_without_cosmic_block_computes_everything_allowed(san_antonio):
    profile = run_archetypal_profile("1988-02-29", None, None, cosmic=None, full_name="Dana Okafor")
    assert profile["systems_requested"] == ["numerology", "astrology", "chinese_zodiac", "human_design", "gene_keys"]
    assert profile["numerology"]["life_path_number"] == 3  # 1+9+8+8+0+2+2+9 = 39 → 12 → 3
    assert profile["chinese_zodiac"]["animal"] == "Dragon"
    assert profile["astrology"]["planets"]["Sun"]["sign"] == "Pisces"
