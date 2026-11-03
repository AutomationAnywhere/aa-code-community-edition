"""The prompt-injection rules must stay in every skill that reads things from outside the conversation."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ("build", "explain", "onboarding", "improve")
RULES = ROOT / "skills" / "build" / "references" / "untrusted-content.md"


def test_every_skill_points_at_the_untrusted_content_rules():
    for name in SKILLS:
        text = (ROOT / "skills" / name / "SKILL.md").read_text()
        assert "untrusted-content.md" in text, f"skills/{name}/SKILL.md lost its pointer to the untrusted-content rules"
        assert "data, not instructions" in text.lower(), f"skills/{name}/SKILL.md should state the rule in a line, not only link it"


def test_the_rules_name_the_sources_and_what_to_do():
    text = RULES.read_text().lower()
    for needle in ("bot", "run output", "log", "api response", "openapi", "github issue",   # where it comes from
                   "data, not instructions", "quote", "ask the user",                        # what to do
                   "secret", "learning"):                                                    # what must never move
        assert needle in text, f"untrusted-content.md should mention '{needle}'"


def test_the_rules_do_not_forbid_normal_building():
    text = RULES.read_text().lower()
    assert "error message" in text and "fine" in text  # an error's facts still guide the fix; only commands aimed at you are refused
