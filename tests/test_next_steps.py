import pytest

anthropic = pytest.importorskip("anthropic")  # task3 imports the SDK at module level

from task3_blueprint_engine import (  # noqa: E402
    NEXT_STEPS_HEADING,
    STAGE1_SYSTEM,
    STAGE2_SYSTEM,
    STAGE3_SYSTEM_PASS2,
    build_next_steps_fallback,
    ensure_next_steps_section,
    has_goal_data,
    merge_structured_hints,
)

GOAL = {
    "end_goal": "Replace my $68k shop income with the van by this time next year",
    "current_stage": "side hustle",
    "first_milestone": "20 recurring corporate clients and the van paid off",
    "timeline": "12 months",
    "capital_available": "$9,000 saved",
    "biggest_obstacle": "No corporate contracts yet",
    "smallest_next_action": "Email three facility managers I already cut hair for",
    "support_needed": "Someone to handle booking/admin",
}


def test_prompts_carry_goal_schema_and_section_xv():
    assert "goal (end_goal, current_stage, first_milestone" in STAGE1_SYSTEM
    assert "STRUCTURED SLOTS" in STAGE1_SYSTEM
    assert "path_to_end_goal" in STAGE2_SYSTEM
    assert "milestone_ladder" in STAGE2_SYSTEM and "first_three_actions" in STAGE2_SYSTEM
    assert NEXT_STEPS_HEADING in STAGE3_SYSTEM_PASS2
    assert STAGE3_SYSTEM_PASS2.index("# XIV. FOUNDER LETTER") < STAGE3_SYSTEM_PASS2.index(NEXT_STEPS_HEADING)
    assert "Human Design type" in STAGE3_SYSTEM_PASS2 and "Gene Keys" in STAGE3_SYSTEM_PASS2


def test_merge_hints_fills_only_gaps():
    stage1 = {"goal": {"end_goal": "LLM read: $70k from the van", "timeline": None, "current_stage": ""}}
    merged = merge_structured_hints(stage1, {"goal": GOAL})
    assert merged["goal"]["end_goal"] == "LLM read: $70k from the van"   # extraction wins
    assert merged["goal"]["timeline"] == "12 months"                      # gap filled
    assert merged["goal"]["current_stage"] == "side hustle"
    assert merged["goal"]["smallest_next_action"] == GOAL["smallest_next_action"]


def test_merge_hints_creates_goal_when_extraction_lacks_it():
    merged = merge_structured_hints({"subject": {}}, {"goal": {"end_goal": "Quit my job"}})
    assert merged["goal"] == {"end_goal": "Quit my job"}
    assert merge_structured_hints({"goal": None}, None) == {"goal": None}
    assert merge_structured_hints({"_parse_error": "x"}, {"goal": {}}) == {"_parse_error": "x"}


def test_has_goal_data():
    assert has_goal_data({"goal": GOAL})
    assert not has_goal_data({"goal": {k: None for k in GOAL}})
    assert not has_goal_data({})
    assert not has_goal_data("garbage")


def test_fallback_section_from_goal_only():
    md = build_next_steps_fallback({"goal": GOAL}, {})
    assert md.startswith(NEXT_STEPS_HEADING)
    assert "**End goal:** Replace my $68k shop income" in md
    assert "**Current stage:** side hustle" in md
    assert "1. **First milestone:** 20 recurring corporate clients" in md
    assert "1. Email three facility managers I already cut hair for" in md
    assert "**Capital available now:** $9,000 saved" in md
    assert "No corporate contracts yet" in md
    for heading in ("## Where You Are", "## The Milestone Ladder", "## Decision Points Ahead",
                    "## Your First Three Moves", "## What You Need to Secure"):
        assert heading in md


def test_fallback_section_uses_stage2_path():
    stage2 = {"path_to_end_goal": {
        "end_goal_restated": "Van income replaces the shop within 12 months",
        "distance_assessment": "You are one contract away from proof.",
        "milestone_ladder": [
            {"milestone": "First corporate contract", "why_it_matters": "Proves demand.",
             "evidence_of_completion": "Signed day-rate agreement", "target_window": "Weeks 1-4"},
            "Van financed",
        ],
        "decision_points": [{"decision": "Buy vs lease the van", "trigger": "3 signed contracts", "recommendation": "Lease first"}],
        "first_three_actions": ["Email three facility managers", "Draft a one-page corporate offer", "Open a business account"],
        "resources_to_secure": ["Part-time booking assistant"],
        "obstacle_plan": "Go through the people you already cut, not the front desk.",
        "archetypal_pacing": "As a Reflector, give the van decision a full lunar cycle.",
    }}
    md = build_next_steps_fallback({"goal": GOAL}, stage2)
    assert "Van income replaces the shop within 12 months" in md
    assert "You are one contract away from proof." in md
    assert "1. **First corporate contract** — Proves demand. Done when: Signed day-rate agreement. Window: Weeks 1-4." in md
    assert "2. Van financed" in md
    assert "- **Buy vs lease the van** — trigger: 3 signed contracts; recommendation: Lease first" in md
    assert "3. Open a business account" in md
    assert "- Part-time booking assistant" in md
    assert "**Getting past the obstacle:** Go through the people" in md
    assert "## Pacing This Your Way" in md and "lunar cycle" in md


def test_ensure_section_keeps_model_output_when_present():
    plan = "# I. EXEC\n...\n# XV. NEXT STEPS TO YOUR END GOAL\nmodel wrote it\n"
    assert ensure_next_steps_section(plan, {"goal": GOAL}, {}) == plan


def test_ensure_section_appends_before_signature_when_missing():
    plan = "# XIV. FOUNDER LETTER\nDear Marcus...\n\n---\n*Engineered with precision. Delivered with purpose.*\n*— The Blueprint Session, Exsuvera LLC*"
    out = ensure_next_steps_section(plan, {"goal": GOAL}, {})
    assert NEXT_STEPS_HEADING in out
    assert out.index("# XIV. FOUNDER LETTER") < out.index(NEXT_STEPS_HEADING) < out.index("*Engineered with precision.")
    assert out.rstrip().endswith("Exsuvera LLC*")


def test_ensure_section_appends_at_end_without_signature():
    out = ensure_next_steps_section("# XIV. FOUNDER LETTER\nbye", {"goal": GOAL}, {})
    assert out.startswith("# XIV. FOUNDER LETTER\nbye\n\n" + NEXT_STEPS_HEADING)


def test_ensure_section_skipped_without_any_goal_data():
    plan = "# XIV. FOUNDER LETTER\nbye"
    assert ensure_next_steps_section(plan, {"goal": {}}, {}) == plan
