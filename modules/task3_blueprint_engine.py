"""
TASK 3: Blueprint Engine — 3-Stage Claude API Pipeline
Blueprint Engine Orchestrator — Exsuvera LLC / LAB

Stage 1: Extraction — raw transcript → structured JSON
Stage 2: Enrichment — add scores, assessments, strategic recommendations
Stage 3: Generation — produce full branded business plan in Markdown
"""

import json
import os
import time
import logging
from typing import Optional

import anthropic

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────
# Claude client
# ─────────────────────────────────────────────────────────────

def get_claude_client() -> anthropic.Anthropic:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise EnvironmentError("ANTHROPIC_API_KEY environment variable is not set.")
    return anthropic.Anthropic(api_key=api_key)


def call_claude(client: anthropic.Anthropic, system_prompt: str,
                user_content: str, model: str = "claude-opus-4-5",
                max_tokens: int = 8000, retries: int = 1) -> str:
    """
    Call the Claude API with retry logic.
    Returns the text content of the response.
    """
    for attempt in range(retries + 1):
        try:
            response = client.messages.create(
                model=model,
                max_tokens=max_tokens,
                system=system_prompt,
                messages=[{"role": "user", "content": user_content}]
            )
            return response.content[0].text
        except anthropic.APIError as e:
            logger.error(f"Claude API error (attempt {attempt + 1}): {e}")
            if attempt < retries:
                time.sleep(5)
            else:
                raise
        except Exception as e:
            logger.error(f"Unexpected error calling Claude (attempt {attempt + 1}): {e}")
            if attempt < retries:
                time.sleep(5)
            else:
                raise


# ─────────────────────────────────────────────────────────────
# Stage 1: Extraction
# ─────────────────────────────────────────────────────────────

STAGE1_SYSTEM = """You are the Blueprint Engine — Stage 1: Extraction Module.

You will receive a raw transcript from a Blueprint Session. Extract every relevant
data point and organize into structured JSON.

Extract into these categories:

- subject (name, email, phone, location, age, employment, education, experience,
  key_people, childhood_dream)
- business (name, pitch, problem, target_customer, why_it_must_exist, why_this_person,
  vision_12mo, vision_3yr, success_definition, legal_structure, ip)
- revenue_model (how_money_is_made, streams, pricing, rationale, expenses,
  current_revenue, capital, five_k_question_response)
- market (competitors, strengths, weaknesses, substitutes, differentiator, gap)
- operations (daily_routine, tools, marketing_channels, content_strategy,
  email_list, failed_marketing, priorities_90_day, biggest_obstacle,
  unlimited_resources_answer, partnerships)
- digital_presence (website, platform, satisfaction, social_profiles,
  best_platform, best_content_type, paid_ads_history, viral_posts, marketplaces,
  podcast_blog_newsletter, communities, feed_reflects_business)
- psychology (primary_fear, fear_consequences, avoidance_pattern, root_cause,
  hardest_feedback, feedback_impact, real_support_system,
  people_working_against_them, anything_unsaid)
- vault (other_ideas, recurring_idea, started_and_stopped, ai_tools_used,
  ai_use_cases, ai_barriers, tech_comfort, available_hours, workspace,
  internet, computer_vs_phone, smallest_action_this_week)
- thyself_lab_data (birthday, birth_time, birth_location, known_cosmic_data)
- goal (end_goal, current_stage, first_milestone, timeline, capital_available,
  biggest_obstacle, smallest_next_action, support_needed)
  — end_goal is the finish line in their words (income, exit, impact, lifestyle);
    current_stage is one of idea / side hustle / first customers / operating / scaling
    when it can be inferred
- emotional_signals (excitement_moments, hesitation_moments, contradictions,
  energy_shifts, nervous_laughter_topics, post_interview_info)
- direct_quotes (most_revealing, strongest_vision, most_vulnerable, most_confident)

The transcript may begin with a "STRUCTURED SLOTS" JSON block captured during the
conversation. Treat those values as reliable and prefer them when the prose is
ambiguous, but still read the full transcript for everything else.

For any field not mentioned in the transcript, use null.
Output ONLY valid JSON. No markdown, no explanation, no preamble."""


def run_stage1_extraction(client: anthropic.Anthropic, transcript: str) -> dict:
    """Extract structured data from transcript using Claude."""
    logger.info("Stage 1: Extracting data from transcript...")
    raw = call_claude(
        client,
        system_prompt=STAGE1_SYSTEM,
        user_content=f"TRANSCRIPT:\n\n{transcript}",
        max_tokens=8000
    )
    # Strip any accidental markdown fences
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        logger.error(f"Stage 1 JSON parse error: {e}")
        logger.error(f"Raw output (first 500 chars): {raw[:500]}")
        # Return partial data with error flag
        return {"_parse_error": str(e), "_raw": raw[:2000]}


# ─────────────────────────────────────────────────────────────
# Stage 2: Enrichment
# ─────────────────────────────────────────────────────────────

STAGE2_SYSTEM = """You are the Blueprint Engine — Stage 2: Enrichment Module.

You will receive a JSON object containing:
- extracted_data: structured extraction from the Blueprint Session transcript
- social_audit: findings from the social media audit
- archetypal_profile: numerology, Chinese zodiac, natal chart (Sun/Moon/Rising,
  planets, houses), Human Design (type, strategy, authority, profile, channels)
  and Gene Keys — whatever was computable; read data_quality.notes for gaps

Analyze all data and produce a new JSON object with the following additions:

SCORES (each with numeric value 1-10 and rationale string):
- business_viability_score: { score, rationale, risks[], strengths[] }
- founder_readiness_score: { score, psychological, operational, financial, support }
- digital_maturity_score: { score, current_state, biggest_gap, best_platform, brand_alignment }
- ai_readiness_tier: { tier (0-4), label ("Unaware"/"Curious"/"Experimenter"/"Integrator"/"Builder"), description }
- identity_coherence: { stated_vision, actual_behavior, alignment_score (1-10), primary_misalignment, correction }
- revenue_model_assessment: { type, sustainability, diversification, recommended_additions[], path_to_1k, path_to_10k }

STRATEGIC RECOMMENDATIONS:
- primary_business_model_recommendation
- pricing_adjustment
- target_market_refinement
- competitive_positioning_statement
- content_strategy_recommendation
- first_7_days: []
- first_30_days: []
- first_90_days: []
- tools_to_adopt: []
- partnerships_to_pursue: []
- revenue_quick_wins: []
- long_term_moat

PATH TO END GOAL (from extracted_data.goal; if end_goal is null, infer the most
plausible finish line from vision_12mo / vision_3yr / success_definition and say so):
- path_to_end_goal: {
    end_goal_restated,            // their finish line in one sentence, their words where possible
    current_stage,                // idea | side hustle | first customers | operating | scaling
    distance_assessment,          // honest read of the gap between current state and end goal
    milestone_ladder: [           // 3-6 ordered milestones from where they are to the end goal
      { milestone, why_it_matters, evidence_of_completion, target_window }
    ],
    decision_points: [            // forks they will face; what to watch for; recommended default
      { decision, trigger, recommendation }
    ],
    first_three_actions: [],      // concrete, this-week actions; #1 is their smallest_next_action
    resources_to_secure: [],      // capital, people, skills, tools — derived from support_needed / capital_available
    obstacle_plan,                // how to get past biggest_obstacle specifically
    archetypal_pacing             // how their chart (HD strategy/authority, Life Path, Sun/Moon) should shape the pace
  }

PLAN CALIBRATION:
- aggressiveness_level: "Conservative" | "Moderate" | "Assertive" | "Aggressive"
  (based on founder_readiness_score: <4=Conservative, 4-6=Moderate, 7-8=Assertive, 9-10=Aggressive)
- implementation_speed
- tone_of_plan
- areas_requiring_sensitivity: []
- motivational_framing

CRITICAL: Incorporate the social media audit data. The digital_maturity_score
and content_strategy_recommendation MUST reflect ACTUAL profile data, not
just what the subject told you. Flag any gaps between stated intentions and
observed digital behavior.

Output ONLY valid JSON. No markdown, no explanation, no preamble."""


def run_stage2_enrichment(client: anthropic.Anthropic, stage1_data: dict,
                          social_audit: dict, archetypal_profile: dict) -> dict:
    """Enrich extracted data with strategic assessments using Claude."""
    logger.info("Stage 2: Enriching data with strategic assessments...")
    merged = {
        "extracted_data": stage1_data,
        "social_audit": social_audit,
        "archetypal_profile": archetypal_profile
    }
    user_content = json.dumps(merged, ensure_ascii=False, indent=2)
    raw = call_claude(
        client,
        system_prompt=STAGE2_SYSTEM,
        user_content=user_content,
        max_tokens=8000
    )
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        logger.error(f"Stage 2 JSON parse error: {e}")
        return {"_parse_error": str(e), "_raw": raw[:2000]}


# ─────────────────────────────────────────────────────────────
# Stage 3: Generation
# ─────────────────────────────────────────────────────────────

STAGE3_SYSTEM_PASS1 = """You are the Blueprint Engine — Stage 3: Generation Module.

Generate a COMPLETE, PROFESSIONAL, PERSONALIZED business plan as a gift
from Lion Ass Bitch (LAB) / Exsuvera LLC.

RULES:
1. Write in second person ("you" / "your")
2. Reference specific things they said — use their exact words in quotes
3. Do not sugarcoat weaknesses — name them clearly, then provide a path through
4. Every recommendation ties to specific interview data
5. Implementation starts from THEIR stated smallest action
6. Archetypal data woven naturally if available
7. Respect plan_calibration parameters
8. Social media audit findings integrated into Digital Positioning section
   with real data, not assumptions

Generate ONLY these sections (Pass 1 of 2):

# I. EXECUTIVE SUMMARY
# II. FOUNDER PROFILE
# III. COMPANY DESCRIPTION
# IV. MARKET ANALYSIS
# V. COMPETITIVE ANALYSIS
# VI. PRODUCTS & SERVICES
# VII. REVENUE MODEL & FINANCIAL OVERVIEW
# VIII. MARKETING & CUSTOMER ACQUISITION STRATEGY

Write in clean Markdown. Be thorough, specific, and personal.
Each section should be substantive — minimum 300 words per section.
Use the subject's actual words and specific details from the transcript."""

STAGE3_SYSTEM_PASS2 = """You are the Blueprint Engine — Stage 3: Generation Module (Pass 2).

Continue generating the business plan. You are writing the SECOND HALF.

RULES:
1. Write in second person ("you" / "your")
2. Reference specific things they said — use their exact words in quotes
3. Do not sugarcoat weaknesses — name them clearly, then provide a path through
4. Every recommendation ties to specific interview data
5. Implementation starts from THEIR stated smallest action
6. Archetypal data woven naturally if available
7. Respect plan_calibration parameters
8. Social media audit findings integrated into Digital Positioning section

Generate ONLY these sections (Pass 2 of 2):

# IX. DIGITAL POSITIONING REPORT
*(Powered by real social audit data — include actual metrics, platform assessments,
gap analysis, and specific recommendations based on observed profile data)*

# X. OPERATIONS PLAN

# XI. ARCHETYPAL ALIGNMENT REPORT
*(Only if archetypal data was available. Weave in every system that was computed:
Life Path and the other numerology numbers; Chinese zodiac; the natal chart —
Sun, Moon, Rising, Mars, Saturn, houses, dominant element; Human Design type,
strategy, authority, profile and defined channels; Gene Keys activation sequence.
Translate each into concrete business behaviour: how to decide, sell, pace work,
and where the shadow shows up. Respect archetypal_profile.data_quality.notes —
if a system was unavailable or approximate, say so in one sentence and never
invent it. If the subject's self-reported data disagrees with the chart, name
the difference kindly.)*

# XII. IMPLEMENTATION ROADMAP
## Week 1: The Spark
*(Start with their stated smallest action)*
## Days 8–30: The Foundation
## Days 31–90: The Build
## Months 4–12: The Scale

# XIII. RISK ASSESSMENT & CONTINGENCY

# XIV. FOUNDER LETTER
*(Personal, warm, direct. Reference the most powerful thing they said.
Tell them what the plan sees in them. End with a call to action to BEGIN, not to buy.)*

# XV. NEXT STEPS TO YOUR END GOAL
*(Driven by extracted_data.goal and enrichment.path_to_end_goal. Structure it as:)*
## Where You Are → Where You're Going
*(Restate the end goal in their words; name the current stage; give the honest
distance assessment.)*
## The Milestone Ladder
*(Numbered milestones from today to the end goal; for each: why it matters, what
"done" looks like, target window. Tie to their timeline and capital_available.)*
## Decision Points Ahead
*(The forks they will face, the trigger to watch for, and your recommended default.)*
## Your First Three Moves
*(This week. #1 is their smallest_next_action verbatim. Each tied to the biggest
obstacle or the first milestone.)*
## What You Need to Secure
*(People, skills, capital, tools — from support_needed and capital_available.)*
## Pacing This Your Way
*(How their archetypal profile — HD strategy and authority, Life Path, Sun/Moon —
should shape the rhythm of these steps. One paragraph.)*

---
*Engineered with precision. Delivered with purpose.*
*— The Blueprint Session, Exsuvera LLC*

Write in clean Markdown. Be thorough, specific, and personal."""

NEXT_STEPS_HEADING = "# XV. NEXT STEPS TO YOUR END GOAL"


GOAL_FIELDS = (
    "end_goal", "current_stage", "first_milestone", "timeline", "capital_available",
    "biggest_obstacle", "smallest_next_action", "support_needed",
)


def merge_structured_hints(stage1_data: dict, hints: Optional[dict]) -> dict:
    """
    Fill gaps in the Stage 1 extraction with slot values captured during the
    conversation (payload v2). Extracted values win when present; hints only
    fill nulls/empties so the LLM's reading of the transcript is preserved.
    """
    if not hints or not isinstance(stage1_data, dict):
        return stage1_data
    goal_hints = {k: v for k, v in (hints.get("goal") or {}).items() if v}
    if goal_hints:
        goal = stage1_data.get("goal")
        goal = dict(goal) if isinstance(goal, dict) else {}
        for field in GOAL_FIELDS:
            if not goal.get(field) and goal_hints.get(field):
                goal[field] = goal_hints[field]
        stage1_data["goal"] = goal
    return stage1_data


def has_goal_data(stage1_data: dict) -> bool:
    goal = stage1_data.get("goal") if isinstance(stage1_data, dict) else None
    return isinstance(goal, dict) and any(goal.get(f) for f in GOAL_FIELDS)


def build_next_steps_fallback(stage1_data: dict, stage2_data: dict) -> str:
    """
    Deterministic Section XV used only when the model's Pass 2 omitted it.
    Built from the captured goal slots and whatever path_to_end_goal Stage 2 produced.
    """
    goal = stage1_data.get("goal") if isinstance(stage1_data.get("goal"), dict) else {}
    path = stage2_data.get("path_to_end_goal") if isinstance(stage2_data, dict) else None
    path = path if isinstance(path, dict) else {}

    def val(key, default="Not captured in this session"):
        return goal.get(key) or path.get(key) or default

    lines = [NEXT_STEPS_HEADING, ""]
    lines += ["## Where You Are → Where You're Going", ""]
    lines.append(f"**End goal:** {path.get('end_goal_restated') or val('end_goal')}  ")
    lines.append(f"**Current stage:** {val('current_stage')}  ")
    lines.append(f"**Timeline:** {val('timeline')}  ")
    if path.get("distance_assessment"):
        lines += ["", path["distance_assessment"]]
    lines += ["", "## The Milestone Ladder", ""]
    ladder = path.get("milestone_ladder") if isinstance(path.get("milestone_ladder"), list) else []
    if ladder:
        for i, step in enumerate(ladder, 1):
            if isinstance(step, dict):
                lines.append(f"{i}. **{step.get('milestone', 'Milestone')}** — {step.get('why_it_matters', '')} "
                             f"Done when: {step.get('evidence_of_completion', 'n/a')}. "
                             f"Window: {step.get('target_window', 'n/a')}.")
            else:
                lines.append(f"{i}. {step}")
    else:
        lines.append(f"1. **First milestone:** {val('first_milestone')}")
        lines.append(f"2. **End goal:** {val('end_goal')}")
    lines += ["", "## Decision Points Ahead", ""]
    decisions = path.get("decision_points") if isinstance(path.get("decision_points"), list) else []
    if decisions:
        for d in decisions:
            if isinstance(d, dict):
                lines.append(f"- **{d.get('decision', 'Decision')}** — trigger: {d.get('trigger', 'n/a')}; "
                             f"recommendation: {d.get('recommendation', 'n/a')}")
            else:
                lines.append(f"- {d}")
    else:
        lines.append(f"- When **{val('biggest_obstacle', 'your biggest obstacle')}** shows up, decide whether to push "
                     f"through, route around it, or bring in help ({val('support_needed', 'the support you named')}).")
    lines += ["", "## Your First Three Moves", ""]
    actions = path.get("first_three_actions") if isinstance(path.get("first_three_actions"), list) else []
    if not actions:
        actions = [a for a in (goal.get("smallest_next_action"),
                               f"Define what 'done' means for: {goal.get('first_milestone')}" if goal.get("first_milestone") else None,
                               f"Line up the support you said you need: {goal.get('support_needed')}" if goal.get("support_needed") else None) if a]
    for i, a in enumerate(actions[:3], 1):
        lines.append(f"{i}. {a}")
    if not actions:
        lines.append("1. Name the single smallest action you can take this week — then take it.")
    lines += ["", "## What You Need to Secure", ""]
    lines.append(f"- **Capital available now:** {val('capital_available')}")
    lines.append(f"- **Support needed:** {val('support_needed')}")
    resources = path.get("resources_to_secure") if isinstance(path.get("resources_to_secure"), list) else []
    for r in resources:
        lines.append(f"- {r}")
    if path.get("obstacle_plan"):
        lines += ["", f"**Getting past the obstacle:** {path['obstacle_plan']}"]
    if path.get("archetypal_pacing"):
        lines += ["", "## Pacing This Your Way", "", str(path["archetypal_pacing"])]
    return "\n".join(lines).strip()


def ensure_next_steps_section(plan_md: str, stage1_data: dict, stage2_data: dict) -> str:
    """Guarantee Section XV exists whenever any goal data was captured."""
    if "NEXT STEPS TO YOUR END GOAL" in plan_md.upper():
        return plan_md
    if not has_goal_data(stage1_data) and not (isinstance(stage2_data, dict) and stage2_data.get("path_to_end_goal")):
        return plan_md
    logger.warning("Stage 3 output lacked Section XV — appending deterministic Next Steps section.")
    fallback = build_next_steps_fallback(stage1_data, stage2_data)
    marker = "\n---\n*Engineered with precision."
    idx = plan_md.find(marker)
    if idx == -1:
        return plan_md.rstrip() + "\n\n" + fallback + "\n"
    return plan_md[:idx].rstrip() + "\n\n" + fallback + "\n" + plan_md[idx:]


def run_stage3_generation(client: anthropic.Anthropic, stage1_data: dict,
                          stage2_data: dict, social_audit: dict,
                          archetypal_profile: dict) -> str:
    """Generate the full business plan in Markdown using two Claude passes."""
    logger.info("Stage 3: Generating business plan (Pass 1)...")

    enriched_context = json.dumps({
        "extracted_data": stage1_data,
        "enrichment": stage2_data,
        "social_audit": social_audit,
        "archetypal_profile": archetypal_profile
    }, ensure_ascii=False, indent=2)

    # Pass 1: Sections I–VIII
    pass1 = call_claude(
        client,
        system_prompt=STAGE3_SYSTEM_PASS1,
        user_content=enriched_context,
        max_tokens=8000
    )
    logger.info("Stage 3: Generating business plan (Pass 2)...")

    # Pass 2: Sections IX–XV
    pass2 = call_claude(
        client,
        system_prompt=STAGE3_SYSTEM_PASS2,
        user_content=enriched_context,
        max_tokens=10000
    )

    # Concatenate
    full_plan = pass1.strip() + "\n\n---\n\n" + pass2.strip()
    return ensure_next_steps_section(full_plan, stage1_data, stage2_data)


# ─────────────────────────────────────────────────────────────
# Main entry point
# ─────────────────────────────────────────────────────────────

def run_blueprint_engine(transcript: str, social_audit: dict,
                         archetypal_profile: dict,
                         output_dir: str = "/home/ubuntu/blueprint_engine/output",
                         structured_hints: Optional[dict] = None) -> dict:
    """
    Execute the full 3-stage Blueprint Engine pipeline.

    Args:
        structured_hints: slot values captured by the intake (payload v2), e.g.
            ``{"goal": {...}}``; used to fill gaps in the Stage 1 extraction.

    Returns:
        dict with stage1_json, stage2_json, business_plan_markdown
    """
    client = get_claude_client()
    os.makedirs(output_dir, exist_ok=True)

    # Stage 1
    stage1_data = run_stage1_extraction(client, transcript)
    stage1_data = merge_structured_hints(stage1_data, structured_hints)
    stage1_path = os.path.join(output_dir, "stage1_extraction.json")
    with open(stage1_path, "w") as f:
        json.dump(stage1_data, f, indent=2)
    logger.info(f"Stage 1 saved: {stage1_path}")

    # Stage 2
    stage2_raw = run_stage2_enrichment(client, stage1_data, social_audit, archetypal_profile)
    # Normalize: if Claude nested scores under a 'scores' key, flatten for consistency
    stage2_data = stage2_raw
    stage2_path = os.path.join(output_dir, "stage2_enrichment.json")
    with open(stage2_path, "w") as f:
        json.dump(stage2_data, f, indent=2)
    logger.info(f"Stage 2 saved: {stage2_path}")

    # Stage 3
    business_plan_md = run_stage3_generation(
        client, stage1_data, stage2_data, social_audit, archetypal_profile
    )
    plan_path = os.path.join(output_dir, "business_plan.md")
    with open(plan_path, "w") as f:
        f.write(business_plan_md)
    logger.info(f"Business plan saved: {plan_path}")

    return {
        "stage1_data": stage1_data,
        "stage2_data": stage2_data,
        "business_plan_markdown": business_plan_md,
        "stage1_path": stage1_path,
        "stage2_path": stage2_path,
        "plan_path": plan_path
    }
