"""Ask mode: a reminder every 14 days to look at sharing learnings. It only asks; it never sends. GitHub setup is checked and explained."""
import datetime as dt
import json
import subprocess

import pytest

from scripts import learnings as L
from scripts.hooks import session_hooks as H

NOW = dt.datetime(2026, 11, 10, 9, 0, 0)


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "AA_HOME", tmp_path)
    monkeypatch.setattr(L, "load_config", lambda: {})
    monkeypatch.setattr(H, "STATE", tmp_path / "hook_state.json")
    monkeypatch.setitem(L.DOMAINS["build"], "log", tmp_path / "learnings.jsonl")
    monkeypatch.setitem(L.DOMAINS["da"], "log", tmp_path / "learnings-da.jsonl")
    monkeypatch.setattr(L, "SUBMITTED", tmp_path / "submitted.json")
    return tmp_path


def _learn(n, domain="build"):
    area = "rest" if domain == "build" else "tuning"
    for i in range(n):
        L.add(area, f"Learning number {i} about a thing that was confirmed by a run", "d", "e", domain=domain)


def test_not_due_with_too_few_unsent_learnings(home):
    _learn(2)
    d = L.share_due(NOW)
    assert not d["due"] and d["unsent"] == 2 and "fewer than 3" in d["reason"]


def test_due_the_first_time_with_enough_learnings_counting_both_domains(home):
    _learn(2)
    _learn(1, "da")
    d = L.share_due(NOW)
    assert d["due"] and d["unsent"] == 3 and d["reason"] == "first ask"


def test_asked_once_then_quiet_for_14_days_then_due_again(home):
    _learn(3)
    L.mark_asked(NOW)
    assert not L.share_due(NOW + dt.timedelta(days=13))["due"]
    assert L.share_due(NOW + dt.timedelta(days=14))["due"]


def test_a_send_also_resets_the_clock_and_sent_learnings_are_not_counted(home):
    _learn(4)
    (home / "submitted.json").write_text(json.dumps([r["id"] for r in L.read_log(L.DOMAINS["build"]["log"])[:2]]))
    assert L.unsent_count() == 2
    _learn(2)                       # two more, different ids
    L.mark_sent(NOW)
    assert not L.share_due(NOW + dt.timedelta(days=3))["due"]


def test_switching_it_off_stops_the_reminders_and_on_restores_them(home):
    _learn(5)
    L.set_share_mode("off")
    assert L.share_mode() == "off" and not L.share_due(NOW)["due"]
    L.set_share_mode("ask")
    assert L.share_due(NOW)["due"]
    with pytest.raises(ValueError):
        L.set_share_mode("auto")            # there is deliberately no automatic mode


def test_a_successful_submit_records_the_send_date(home):
    _learn(3)

    class Run:
        def __call__(self, args, **kw):
            return subprocess.CompletedProcess(args, 0, "https://github.com/o/r/issues/1\n", "")

    r = L.submit(repo="o/r", confirmed=True, runner=Run(), submitted_path=home / "submitted.json")
    assert r["sent"] and "last_sent" in json.loads((home / "share.json").read_text())


def test_a_preview_does_not_count_as_a_send(home):
    _learn(3)
    L.submit(repo="o/r", confirmed=False, submitted_path=home / "submitted.json")
    assert not (home / "share.json").exists() or "last_sent" not in json.loads((home / "share.json").read_text())


# ---------------------------------------------------------------- the session-start hook
def _hook_text(capsys):
    H.session_start()
    out = capsys.readouterr().out
    return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out else ""


def test_the_hook_asks_claude_to_ask_once_and_then_stays_quiet(home, capsys):
    _learn(3)
    first = _hook_text(capsys)
    assert "sharing reminder" in first and "NOTHING is sent without the user's yes" in first
    assert "NEVER" in first and "share --off" in first and "improve skill" in first
    assert "sharing reminder" not in _hook_text(capsys)                    # a resumed or cleared session does not repeat it


def test_the_hook_is_silent_when_off_or_when_nothing_is_due(home, capsys):
    assert _hook_text(capsys) == ""
    _learn(5)
    L.set_share_mode("off")
    assert "sharing reminder" not in _hook_text(capsys)


def test_the_hook_never_breaks_the_session_if_the_reminder_fails(home, capsys, monkeypatch):
    _learn(1)
    monkeypatch.setattr(L, "share_due", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    assert "recorded learnings" in _hook_text(capsys)                       # the learnings still load


# ---------------------------------------------------------------- GitHub setup
class _Runner:
    def __init__(self, auth=0, view=0):
        self.codes = {"auth": auth, "repo": view}

    def __call__(self, args, **kw):
        return subprocess.CompletedProcess(args, self.codes[args[1]], "", "")


def test_github_not_installed_says_how_to_install_per_platform():
    mac = L.github_status(which=lambda _: None, platform="darwin")
    win = L.github_status(which=lambda _: None, platform="win32")
    assert mac["stage"] == win["stage"] == "install" and not mac["ready"]
    assert "brew install gh" in mac["steps"][0] and "winget install" in win["steps"][0]
    assert "optional" in mac["message"] and "link" in mac["message"]


def test_github_installed_but_not_signed_in():
    r = L.github_status(runner=_Runner(auth=1), which=lambda _: "/usr/bin/gh")
    assert r["stage"] == "login" and "gh auth login" in r["steps"][0]


def test_signed_in_but_the_public_repository_cannot_be_reached():
    r = L.github_status(repo="o/r", runner=_Runner(view=1), which=lambda _: "/usr/bin/gh")
    assert r["stage"] == "access" and not r["ready"] and any("browser link" in s for s in r["steps"])
    assert not any("add you to the repository" in s for s in r["steps"])   # the repository is public: nobody needs adding


def test_github_ready():
    r = L.github_status(runner=_Runner(), which=lambda _: "/usr/bin/gh")
    assert r["ready"] and r["stage"] == "ready" and r["steps"] == []
