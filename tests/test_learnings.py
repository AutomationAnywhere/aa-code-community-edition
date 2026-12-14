from __future__ import annotations

import json

import pytest

from scripts import learnings as L


def test_add_is_idempotent_and_validated(tmp_path):
    log = tmp_path / "l.jsonl"
    e1 = L.add("taskbot", "A macOS bot needs the INTENDED_TARGET tag at creation", "symptom -> cause -> fix", "ran it", path=log)
    e2 = L.add("taskbot", "a macos BOT needs the intended_target tag at creation!", path=log)
    assert e1["id"] == e2["id"] and len(L.read_log(log)) == 1
    with pytest.raises(ValueError):
        L.add("nonsense", "some full sentence about nothing at all", path=log)
    with pytest.raises(ValueError):
        L.add("taskbot", "too short", path=log)


def test_show_filters(tmp_path):
    log = tmp_path / "l.jsonl"
    L.add("rest", "REST PUT bodies need headerContentType application/json", path=log)
    L.add("json", "Json filter predicates silently return nothing here", path=log)
    assert "REST PUT" in L.show(area="rest", path=log) and "predicates" not in L.show(area="rest", path=log)
    assert "predicates" in L.show(search="predicates", path=log)


def test_scrub_removes_tenant_and_person_data(monkeypatch):
    monkeypatch.setattr(L, "load_config", lambda: {"base_url": "https://example.cloud.automationanywhere.digital", "username": "jdoe_api", "api_key": "S3cretKey123"})
    t = L.scrub("host example.cloud.automationanywhere.digital user jdoe_api key S3cretKey123 mail a.b@corp.com id 101571934 "
                "url https://example.cloud.automationanywhere.digital/v2/x token: abc123")
    for bad in ("example", "jdoe_api", "S3cretKey123", "corp.com", "101571934", "abc123"):
        assert bad not in t


def test_export_and_merge_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "load_config", lambda: {})
    log = tmp_path / "l.jsonl"
    L.add("platform", "HEADLESS commands also run on Windows TaskBots", "tag undercount", "ran on windows", path=log)
    exp = tmp_path / "x.md"
    exp.write_text(L.export_markdown(log))
    comm = tmp_path / "community.md"
    assert L.merge([str(exp)], community=comm) == 1
    assert L.merge([str(exp)], community=comm) == 0          # deduped
    assert "HEADLESS commands also run on Windows" in comm.read_text()


def test_contribute_adds_scrubbed_new_entries_once(tmp_path):
    from scripts import learnings as L
    log = tmp_path / "learnings.jsonl"
    community = tmp_path / "community.md"
    community.write_text("# Community learnings\n\n### [taskbot] Already known thing\n- x\n")
    L.add("ai_skill", "A model that fences JSON needs the fences stripped", "symptom -> cause -> fix", "run 1", path=log)
    L.add("taskbot", "Already known thing", "dup", "run 2", path=log)
    L.add("rest", "Contact me at someone@" + "gmail.com about it", "d", "e", path=log)
    r = L.contribute(path=log, community=community)
    text = community.read_text()
    assert r["added"] == 2 and r["capabilities"] == ["ai-skill", "taskbot"]
    assert "fences" in text and ("someone@" + "gmail.com") not in text
    assert L.contribute(path=log, community=community)["added"] == 0   # idempotent


def test_contribute_with_empty_log(tmp_path):
    from scripts import learnings as L
    r = L.contribute(path=tmp_path / "none.jsonl", community=tmp_path / "c.md")
    assert r["added"] == 0 and "no local learnings" in r["message"]


# ---- submit: the one-command way to send learnings to the repo as an issue (no files to pass around)
class _Runner:
    """Stands in for the `gh` command line: records calls and answers like a signed-in gh."""
    def __init__(self, signed_in=True, fail_create=False):
        self.calls, self.signed_in, self.fail_create = [], signed_in, fail_create

    def __call__(self, args, **kw):
        import subprocess
        self.calls.append(args)
        if args[:2] == ["gh", "auth"]:
            return subprocess.CompletedProcess(args, 0 if self.signed_in else 1, "", "")
        if args[:3] == ["gh", "issue", "create"]:
            if self.fail_create:
                return subprocess.CompletedProcess(args, 1, "", "GraphQL: Could not resolve to a Repository")
            body = open(args[args.index("--body-file") + 1], encoding="utf-8").read()
            self.body, self.kwargs = body, kw
            return subprocess.CompletedProcess(args, 0, "https://github.com/o/r/issues/7\n", "")
        return subprocess.CompletedProcess(args, 0, "", "")


def _log_with_two(tmp_path):
    log = tmp_path / "l.jsonl"
    L.add("rest", "REST PUT bodies need headerContentType application/json", "symptom -> cause -> fix", "ran it", path=log)
    L.add("json", "Json filter predicates silently return nothing here", "symptom -> cause -> fix", "ran it", path=log)
    return log, tmp_path / "submitted.json"


def test_submit_shows_a_preview_and_sends_nothing_until_confirmed(tmp_path):
    log, done = _log_with_two(tmp_path)
    run = _Runner()
    result = L.submit(repo="o/r", path=log, submitted_path=done, confirmed=False, runner=run)
    assert result["sent"] is False and "REST PUT" in result["preview"] and "Json filter" in result["preview"]
    assert not any(c[:3] == ["gh", "issue", "create"] for c in run.calls) and not done.exists()


def test_submit_opens_one_issue_with_the_scrubbed_learnings_and_remembers_what_it_sent(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "load_config", lambda: {"base_url": "https://example.cloud.automationanywhere.digital", "username": "jdoe_api", "api_key": "S3cretKey123"})
    log, done = _log_with_two(tmp_path)
    L.add("platform", "Tenant example.cloud.automationanywhere.digital lists jdoe_api first", path=log)
    run = _Runner()
    result = L.submit(repo="o/r", path=log, submitted_path=done, confirmed=True, note="Built a three-step process; the form was easy.", runner=run)
    assert result["sent"] and result["url"].endswith("/issues/7") and result["count"] == 3
    create = next(c for c in run.calls if c[:3] == ["gh", "issue", "create"])
    assert "--repo" in create and "o/r" in create and "--label" not in create   # outsiders cannot set labels; the marker + workflow do it
    assert run.body.startswith(L.MARKER)
    assert "example.cloud.automationanywhere.digital" not in run.body and "jdoe_api" not in run.body and "REST PUT" in run.body and "three-step process" in run.body
    again = L.submit(repo="o/r", path=log, submitted_path=done, confirmed=True, runner=_Runner())
    assert again["sent"] is False and "nothing new" in again["message"]
    L.add("rest", "REST DELETE needs no body but still wants the header set", path=log)
    third = L.submit(repo="o/r", path=log, submitted_path=done, confirmed=True, runner=_Runner())
    assert third["sent"] and third["count"] == 1


def test_submit_without_a_signed_in_gh_gives_a_prefilled_link_and_a_saved_file_instead_of_failing(tmp_path):
    log, done = _log_with_two(tmp_path)
    result = L.submit(repo="o/r", path=log, submitted_path=done, confirmed=True, runner=_Runner(signed_in=False), fallback_dir=tmp_path)
    assert result["sent"] is False and result["link"].startswith("https://github.com/o/r/issues/new") and "labels=" not in result["link"]
    assert "REST+PUT" in result["link"] and "automation-anywhere%3Alearning" in result["link"] and not result.get("paste_file")
    assert (tmp_path / "aa-learnings.md").read_text().count("REST PUT") == 1 and not done.exists()


def test_submit_reports_a_refused_issue_with_the_reason_and_does_not_mark_anything_sent(tmp_path):
    log, done = _log_with_two(tmp_path)
    result = L.submit(repo="o/r", path=log, submitted_path=done, confirmed=True, runner=_Runner(fail_create=True), fallback_dir=tmp_path)
    assert result["sent"] is False and "Could not resolve" in result["message"] and not done.exists()


def test_pull_folds_open_learning_issues_into_the_community_file_and_closes_them_only_when_asked(tmp_path):
    import json as _json, subprocess
    log, done = _log_with_two(tmp_path)
    body = L.build_issue_body(L.read_log(log), note="note")
    community = tmp_path / "community.md"
    community.write_text("# Community learnings\n\n")
    calls = []

    def run(args, **kw):
        calls.append(args)
        if args[:3] == ["gh", "issue", "list"]:
            return subprocess.CompletedProcess(args, 0, _json.dumps([{"number": 7, "title": "t", "body": body, "labels": [{"name": "learning"}, {"name": "approved"}]}]), "")
        return subprocess.CompletedProcess(args, 0, "", "")

    got = L.pull(repo="o/r", community=community, close=False, runner=run)
    assert got == {"issues": 1, "added": 2, "waiting": []} and community.read_text().count("### [") == 2
    assert not any(c[:3] == ["gh", "issue", "close"] for c in calls)
    again = L.pull(repo="o/r", community=community, close=True, runner=run)
    assert again["added"] == 0 and any(c[:3] == ["gh", "issue", "close"] and "7" in c for c in calls)


def test_pull_ignores_learning_issues_a_maintainer_has_not_approved(tmp_path):
    """Anyone can open a `learning` issue on a public repo; only approved ones may reach the shipped files."""
    import json as _json, subprocess
    log, _ = _log_with_two(tmp_path)
    body = L.build_issue_body(L.read_log(log))
    community = tmp_path / "community.md"
    community.write_text("# Community learnings\n\n")
    calls = []

    def run(args, **kw):
        calls.append(args)
        if args[:3] == ["gh", "issue", "list"]:
            return subprocess.CompletedProcess(args, 0, _json.dumps([{"number": 11, "title": "t", "body": body, "labels": [{"name": "learning"}]}]), "")
        return subprocess.CompletedProcess(args, 0, "", "")

    got = L.pull(repo="o/r", community=community, close=True, runner=run)
    assert got == {"issues": 0, "added": 0, "waiting": [11]}
    assert community.read_text().count("### [") == 0
    assert not any(c[:3] == ["gh", "issue", "close"] for c in calls)


def test_submit_preview_warns_that_the_issue_is_public(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(L, "submit", lambda **kw: {"sent": False, "count": 1, "preview": "body", "title": "t"})
    L.main(["submit"])
    assert "PUBLIC" in capsys.readouterr().out


def test_a_long_submission_gives_a_short_link_that_asks_for_the_saved_file(tmp_path):
    log, done = _log_with_two(tmp_path)
    for i in range(40):
        L.add("rest", f"REST quirk number {i} " + "x" * 150, path=log)
    result = L.submit(repo="o/r", path=log, submitted_path=done, confirmed=True, runner=_Runner(signed_in=False), fallback_dir=tmp_path)
    assert result["paste_file"] and len(result["link"]) < L.LINK_LIMIT and "aa-learnings.md" in result["link"]
    assert (tmp_path / "aa-learnings.md").read_text().count("REST quirk number") == 40


def test_a_learning_with_non_ascii_text_is_written_and_sent_as_utf8(tmp_path):
    log = tmp_path / "l.jsonl"
    L.add("rest", "Costs \u2192 \u20ac5 for \u65e5\u672c\u8a9e rows, the quirk is real", "symptom -> cause -> fix", "ran it", path=log)
    done = tmp_path / "submitted.json"
    run = _Runner(signed_in=False)
    result = L.submit(repo="o/r", path=log, submitted_path=done, confirmed=True, runner=run, fallback_dir=tmp_path)
    assert "\u65e5\u672c\u8a9e" in (tmp_path / "aa-learnings.md").read_bytes().decode("utf-8") and result["file"]
    signed = _Runner()
    sent = L.submit(repo="o/r", path=log, submitted_path=done, confirmed=True, runner=signed, fallback_dir=tmp_path)
    assert sent["sent"] and "\u20ac5" in signed.body
    assert signed.kwargs.get("encoding") == "utf-8"


def test_scrub_removes_the_profile_folder_and_the_onedrive_company():
    for path in (r"C:\Users\jane.doe\Desktop\aa-learnings.md", "/Users/jane.doe/Desktop/aa-learnings.md", "/home/jane.doe/aa-learnings.md"):
        assert "jane.doe" not in L.scrub("saved to " + path)
    out = L.scrub(r"D:\Users\jane.doe\OneDrive - Acme Corp\Documents\x.md")
    assert "jane.doe" not in out and "Acme" not in out


def test_scrub_covers_git_bash_wsl_and_unc_paths():
    for path in ("/c/Users/jane.doe/Desktop/x", "/mnt/c/Users/jane.doe/x", r"\\fileserver\home\jane.doe\x", "C:/Users/jane.doe/x", r"c:\users\jane.doe\x",
                 r"C:\Users\Jane Doe\Desktop\x"):
        out = L.scrub("saved to " + path)
        assert "jane" not in out.lower() and "doe" not in out.lower() and "<user-folder>" in out, (path, out)


def test_scrub_keeps_the_rest_of_the_sentence():
    assert L.scrub(r"C:\Users\jane.doe saved the file and then it failed with error 5") == "<user-folder> saved the file and then it failed with error 5"
    assert L.scrub("OneDrive - Acme Corp is slow so uploads time out, fix: retry") == "OneDrive - Acme Corp is slow so uploads time out, fix: retry"
    assert L.scrub("it failed at 5 o'clock") == "it failed at 5 o'clock"


def test_printing_a_learning_works_on_a_cp1252_stdout(monkeypatch):
    import io, sys
    raw = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(raw, encoding="cp1252", write_through=True))
    monkeypatch.setattr(L, "submit", lambda **kw: {"sent": False, "count": 1, "preview": "arrow \u2192 and \u65e5\u672c\u8a9e", "title": "t"})
    L.main(["submit"])
    sys.stdout.flush()
    assert "\u65e5\u672c\u8a9e" in raw.getvalue().decode("utf-8")


def test_the_short_link_never_carries_the_local_path(tmp_path):
    import urllib.parse
    log, done = _log_with_two(tmp_path)
    for i in range(40):
        L.add("rest", f"REST quirk number {i} " + "x" * 150, path=log)
    home = tmp_path / "jane.doe" / "Desktop"
    result = L.submit(repo="o/r", path=log, submitted_path=done, confirmed=True, runner=_Runner(signed_in=False), fallback_dir=home)
    link = urllib.parse.unquote_plus(result["link"])
    assert result["paste_file"] and "jane.doe" not in link and str(tmp_path) not in link and "aa-learnings.md" in link


def _pull_with(tmp_path, issues_by_label):
    import json as _json, subprocess
    community = tmp_path / "community.md"
    community.write_text("# Community learnings\n\n")

    def run(args, **kw):
        if args[:3] == ["gh", "issue", "list"]:
            label = args[args.index("--label") + 1]
            return subprocess.CompletedProcess(args, 0, _json.dumps(issues_by_label.get(label, [])), "")
        return subprocess.CompletedProcess(args, 0, "", "")
    return L.pull(repo="o/r", community=community, runner=run), community


def test_pull_takes_an_approved_issue_the_labelling_workflow_missed(tmp_path):
    log, _ = _log_with_two(tmp_path)
    issue = {"number": 5, "title": "t", "body": L.build_issue_body(L.read_log(log)), "labels": [{"name": "approved"}]}
    got, community = _pull_with(tmp_path, {"approved": [issue]})
    assert got == {"issues": 1, "added": 2, "waiting": []} and community.read_text().count("### [") == 2


def test_pull_ignores_approved_issues_that_are_not_learnings(tmp_path):
    issue = {"number": 6, "title": "bug", "body": "## [rest] not a learning issue", "labels": [{"name": "approved"}]}
    got, _ = _pull_with(tmp_path, {"approved": [issue]})
    assert got == {"issues": 0, "added": 0, "waiting": []}


def test_pull_reads_an_issue_opened_with_the_github_issue_form(tmp_path):
    body = ("### Area\n\nrest\n\n### What is true (one standalone sentence)\n\nREST PUT needs the JSON content type\n\n"
            "### Symptom, real cause, fix\n\n415 until the header was set\n\n### Evidence: the run or response that proved it (scrubbed)\n\n_No response_\n")
    issue = {"number": 8, "title": "t", "body": body, "labels": [{"name": "learning"}, {"name": "approved"}]}
    got, community = _pull_with(tmp_path, {"learning": [issue], "approved": [issue]})
    assert got == {"issues": 1, "added": 1, "waiting": []} and "REST PUT needs the JSON content type" in community.read_text()


def test_posted_by_hand_marks_the_learnings_sent_so_they_are_not_offered_again(tmp_path):
    log, done = _log_with_two(tmp_path)
    assert L.mark_posted(path=log, submitted_path=done) == 2 and L.mark_posted(path=log, submitted_path=done) == 0
    again = L.submit(repo="o/r", path=log, submitted_path=done, confirmed=False, runner=_Runner())
    assert again["count"] == 0 and "nothing new" in again["message"]
