import json
import subprocess

import pytest

from scripts import review, capabilities


def make(tmp_path, rel, text="x"):
    p = tmp_path / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return p


# ---------------------------------------------------------------- changelog
def test_changelog_requires_entry_for_version(tmp_path):
    f = make(tmp_path, "CHANGELOG.md", "# Changelog\n\n## 1.2.0\n* thing\n")
    assert review.check_changelog("1.2.0", f) == []
    assert "1.3.0" in review.check_changelog("1.3.0", f)[0]


def test_changelog_missing_file(tmp_path):
    assert "missing" in review.check_changelog("1.0.0", tmp_path / "nope.md")[0]


def test_changelog_does_not_match_prefix(tmp_path):
    f = make(tmp_path, "CHANGELOG.md", "## 1.12.50\n")
    assert review.check_changelog("1.12.5", f)  # 1.12.5 must not match 1.12.50... heading requires exact version


def test_repo_changelog_has_current_version():
    assert review.check_changelog() == []


# ---------------------------------------------------------------- forbidden files
def test_forbidden_files_flagged():
    paths = [review.ROOT / "a.env", review.ROOT / "capture.har", review.ROOT / "k.pem", review.ROOT / "x.zip", review.ROOT / "ok.py"]
    problems = review.check_forbidden_files(paths)
    assert len(problems) == 4 and not any("ok.py" in p for p in problems)


def test_javadoc_zip_allowlisted():
    assert review.check_forbidden_files([review.ROOT / "package-sdk/javadoc/type-search-index.zip"]) == []


# ---------------------------------------------------------------- credentials
def test_credential_in_any_tracked_file_is_caught():
    leaked = review.ROOT / "tests" / "_tmp_leak_fixture.json"
    fake_secret = "sk_live_" + "abcdefghijklmnop1234"          # assembled at runtime: no secret-shaped literal lives in this file
    leaked.write_text(json.dumps({"name": "naradaApiKey", "value": {"type": "STRING", "string": fake_secret}}))
    try:
        problems = review.check_credentials([leaked])
        assert problems and "credential" in problems[0]
    finally:
        leaked.unlink()


def test_redacted_credential_passes():
    ok = review.ROOT / "tests" / "_tmp_ok_fixture.json"
    ok.write_text('{"name": "naradaApiKey", "value": {"type": "STRING", "string": "REDACTED-NARADA-API-KEY"}}')
    try:
        assert review.check_credentials([ok]) == []
    finally:
        ok.unlink()


def test_tenant_url_caught():
    f = review.ROOT / "tests" / "_tmp_url.md"
    f.write_text("see https://" + "acme-corp" + ".cloud.automationanywhere" + ".digital/ for details")
    try:
        assert review.check_credentials([f])
    finally:
        f.unlink()


# ---------------------------------------------------------------- version bump
def _fake_git(old_version):
    def run(cmd, **kw):
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps({"version": old_version}), stderr="")
    return run


def test_version_must_increase(monkeypatch):
    current = capabilities.core_version()
    monkeypatch.setattr(review.subprocess, "run", _fake_git(current))
    assert "not greater" in review.check_version_bumped("origin/main")[0]
    monkeypatch.setattr(review.subprocess, "run", _fake_git("0.0.1"))
    assert review.check_version_bumped("origin/main") == []


def test_version_check_unreadable_base(monkeypatch):
    monkeypatch.setattr(review.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 128, stdout="", stderr="bad ref"))
    assert "could not read" in review.check_version_bumped("nope")[0]


# ---------------------------------------------------------------- end to end
def test_run_reports_each_check():
    results = review.run()
    assert set(results) == {"capabilities", "credentials", "forbidden files", "changelog"}
    assert results["capabilities"] == [] and results["credentials"] == [] and results["changelog"] == []
