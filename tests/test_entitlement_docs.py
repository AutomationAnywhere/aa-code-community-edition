"""The skills must actually tell the assistant to use the entitlement check and to build Process-first."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_onboarding_has_the_entitlement_step_with_its_commands():
    text = (ROOT / "skills/onboarding/SKILL.md").read_text()
    assert "Step 4c" in text
    for command in ("entitlements.py check", "entitlements.py attest", "entitlements.py test"):
        assert command in text
    assert "ask first" in text.lower() or "ask them first" in text.lower() or "and ask first" in text.lower()


def test_the_build_skill_is_process_first_and_points_at_the_reference():
    text = (ROOT / "skills/build/SKILL.md").read_text()
    assert "Process first" in text and "references/process-first.md" in text
    assert (ROOT / "skills/build/references/process-first.md").exists()


def test_every_capability_name_in_the_docs_is_a_real_one():
    from scripts.entitlements import CAPABILITIES
    onboarding = (ROOT / "skills/onboarding/SKILL.md").read_text()
    for cap in CAPABILITIES:
        assert f"`{cap}`" in onboarding
