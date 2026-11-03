"""The explain skill promises a design document that ends in recommendations: the skill says so and its worked examples show it."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "skills" / "explain"


def test_the_skill_requires_a_final_recommendations_section_with_skills_agents_and_before_and_after():
    text = (ROOT / "SKILL.md").read_text()
    assert "Recommendations (always the final section" in text
    for needle in ("Where an AI Skill would help", "Where an AI Agent would help", "Before and after this process"):
        assert needle in text, needle


def test_every_worked_example_ends_with_its_recommendations_and_covers_each_kind():
    for path in sorted((ROOT / "examples").glob("*-PDD.md")):
        text = path.read_text()
        last_heading = [l for l in text.splitlines() if l.startswith("## ")][-1]
        assert "Recommendations" in last_heading, f"{path.name} must end with Recommendations, ends with {last_heading!r}"
        for needle in ("Where an AI Skill would help", "Where an AI Agent would help", "Before and after this process"):
            assert needle in text, f"{path.name}: {needle}"
