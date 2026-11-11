"""Each shipped community-learnings.md is generated from a community-learnings.jsonl beside it; the two must always agree."""
import json

import pytest

from scripts import learnings as L
from scripts import learnings_store as S

SAMPLE = """# Community learnings -- Sample

A header paragraph.
It spans two lines.

### [taskbot] An entry with every kind of bullet and a wrapped line
- symptom -> something broke -> fix it
- Recipe: do this first
  then this, on a wrapped line
- evidence: a run that proved it
- status: verified 2026-11-06 on a live tenant

### [taskbot] An entry with only evidence
- evidence: one observation

### [rest] An entry with no bullets at all
"""


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A scratch capabilities folder with two claimed areas, a general file and a Document Automation file."""
    caps = tmp_path / "capabilities"
    for cap, name, areas in (("taskbot", "TaskBot", ["taskbot"]), ("api-task", "API Task", ["api_task"])):
        (caps / cap).mkdir(parents=True)
        (caps / cap / "capability.json").write_text(json.dumps({"id": cap, "name": name, "learning_areas": areas}))
    monkeypatch.setattr(L, "CAPS_DIR", caps)
    monkeypatch.setattr(L, "ROOT", tmp_path)
    monkeypatch.setattr(L, "load_config", lambda: {})
    monkeypatch.setitem(L.DOMAINS["build"], "community", tmp_path / "skills" / "build" / "references" / "community-learnings.md")
    monkeypatch.setitem(L.DOMAINS["da"], "community", caps / "document-automation" / "references" / "community-learnings.md")
    monkeypatch.setitem(L.DOMAINS["build"], "log", tmp_path / "learnings.jsonl")
    monkeypatch.setitem(L.DOMAINS["da"], "log", tmp_path / "learnings-da.jsonl")
    return tmp_path


def _export(tmp_path, rows):
    log = tmp_path / "log.jsonl"
    log.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    out = tmp_path / "export.md"
    out.write_text(L.export_markdown(path=log), encoding="utf-8")
    return out


def _row(area, summary):
    return {"id": L.entry_id(summary), "date": "2026-11-09", "area": area, "summary": summary, "detail": "symptom -> cause -> fix", "evidence": "a run"}


def test_markdown_round_trips_through_a_record_list_without_loss():
    header, records = S.parse_markdown(SAMPLE)
    assert [r["area"] for r in records] == ["taskbot", "taskbot", "rest"]
    assert records[0]["detail"] == ["symptom -> something broke -> fix it", "Recipe: do this first\n  then this, on a wrapped line"]
    assert records[0]["status"].startswith("verified 2026-11-06")
    assert "evidence" not in records[2] and records[2]["detail"] == []
    assert S.render(header, records) == SAMPLE


def test_an_entry_id_is_a_hash_of_its_summary_and_is_unique_per_entry():
    _, records = S.parse_markdown(SAMPLE)
    assert [r["id"] for r in records] == [S.entry_id(r["summary"]) for r in records]
    assert len({r["id"] for r in records}) == 3


def test_merge_writes_the_store_and_regenerates_the_markdown(repo):
    exp = _export(repo, [_row("taskbot", "Execute JavaScript needs a trailing return statement"),
                         _row("rest", "REST PUT bodies need headerContentType application/json")])
    n, touched = L._merge([str(exp)])
    assert n == 2 and len(touched) == 2
    md = repo / "capabilities" / "taskbot" / "references" / "community-learnings.md"
    store = repo / "capabilities" / "taskbot" / "references" / "community-learnings.jsonl"
    rows = [json.loads(line) for line in store.read_text(encoding="utf-8").splitlines()]
    assert rows[0]["header"].startswith("# Community learnings -- TaskBot")
    assert rows[1]["summary"] == "Execute JavaScript needs a trailing return statement" and rows[1]["id"] == S.entry_id(rows[1]["summary"])
    assert md.read_text(encoding="utf-8") == S.render(rows[0]["header"], rows[1:])
    assert L.merge([str(exp)]) == 0                                   # known by id and summary in the store


def test_merge_converts_a_hand_written_markdown_file_before_adding_to_it(tmp_path):
    comm = tmp_path / "community.md"
    comm.write_text("# Community learnings\n\n### [taskbot] Already known thing in the older layout\n- x\n", encoding="utf-8")
    exp = _export(tmp_path, [_row("taskbot", "Already known thing in the older layout"), _row("taskbot", "A genuinely new taskbot lesson")])
    assert L.merge([str(exp)], community=comm) == 1
    assert (tmp_path / "community.jsonl").exists()
    text = comm.read_text(encoding="utf-8")
    assert text.count("### [") == 2 and "- x\n" in text


def test_render_reports_a_hand_edit_and_a_render_puts_the_markdown_back(repo):
    exp = _export(repo, [_row("taskbot", "Execute JavaScript needs a trailing return statement")])
    L.merge([str(exp)])
    assert L.render_all(check=True)["ok"]
    md = repo / "capabilities" / "taskbot" / "references" / "community-learnings.md"
    md.write_text(md.read_text(encoding="utf-8") + "\n### [taskbot] Added by hand\n- nope\n", encoding="utf-8")
    bad = L.render_all(check=True)
    assert not bad["ok"] and "differs from what" in bad["problems"][0]
    L.render_all()
    assert L.render_all(check=True)["ok"] and "Added by hand" not in md.read_text(encoding="utf-8")


def test_the_command_line_reports_a_hand_edited_file_as_an_error_not_a_traceback(repo, capsys):
    exp = _export(repo, [_row("taskbot", "Execute JavaScript needs a trailing return statement")])
    L.merge([str(exp)])
    md = repo / "capabilities" / "taskbot" / "references" / "community-learnings.md"
    md.write_text(md.read_text(encoding="utf-8") + "\n### [taskbot] Added by hand\n- nope\n", encoding="utf-8")
    exp2 = _export(repo, [_row("taskbot", "A second lesson that would be merged")])
    with pytest.raises(SystemExit) as stopped:
        L.main(["merge", str(exp2)])
    assert stopped.value.code == 2 and "edited by hand" in capsys.readouterr().err


def test_a_markdown_file_with_no_store_is_reported_and_then_converted(repo):
    md = repo / "capabilities" / "taskbot" / "references" / "community-learnings.md"
    md.parent.mkdir(parents=True)
    md.write_text(SAMPLE, encoding="utf-8")
    assert "no community-learnings.jsonl" in L.render_all(check=True)["problems"][0]
    L.render_all()
    assert (md.parent / "community-learnings.jsonl").exists() and md.read_text(encoding="utf-8") == SAMPLE
    assert L.render_all(check=True)["ok"]


def test_refile_moves_a_record_to_the_file_of_its_new_area_and_keeps_its_id(repo):
    exp = _export(repo, [_row("rest", "A lesson that was filed under the wrong area")])
    L.merge([str(exp)])
    eid = S.entry_id("A lesson that was filed under the wrong area")
    got = L.refile(eid, "taskbot")
    assert got["from"] == "skills/build/references/community-learnings.md"
    assert got["to"] == "capabilities/taskbot/references/community-learnings.md"
    general = S.read_store(L.DOMAINS["build"]["community"])
    taskbot = S.read_store(repo / "capabilities" / "taskbot" / "references" / "community-learnings.md")
    assert general[1] == [] and [r["id"] for r in taskbot[1]] == [eid] and taskbot[1][0]["area"] == "taskbot"
    assert L.render_all(check=True)["ok"]
    assert L.refile(eid, "taskbot")["from"] == L.refile(eid, "taskbot")["to"]       # same file: only the area changes


def test_refile_refuses_an_unknown_id_and_an_area_that_does_not_exist(repo):
    exp = _export(repo, [_row("rest", "A lesson that was filed under the wrong area")])
    L.merge([str(exp)])
    with pytest.raises(ValueError, match="no shared learning"):
        L.refile("0000000000", "taskbot")
    with pytest.raises(ValueError, match="area for domain"):
        L.refile(S.entry_id("A lesson that was filed under the wrong area"), "not_an_area")


def test_the_same_summary_in_two_files_is_reported(repo):
    for cap in ("taskbot", "api-task"):
        md = repo / "capabilities" / cap / "references" / "community-learnings.md"
        md.parent.mkdir(parents=True, exist_ok=True)
        md.write_text("# H\n\n### [other] The same lesson filed twice\n- x\n", encoding="utf-8")
    L.render_all()
    assert any("The same lesson" in p or "is in both" in p for p in L.render_all(check=True)["problems"])


# ---------------------------------------------------------------- the real repository
def test_every_shipped_community_file_matches_its_store():
    """The markdown is generated: change the record in the .jsonl (or use learnings.py merge / refile) and run `learnings.py render`."""
    got = L.render_all(check=True)
    assert got["ok"], "\n".join(got["problems"])
    assert got["files"], "no shared community-learnings files found"


def test_every_shipped_community_file_has_a_store_and_ids_are_unique_across_files():
    files = [f for f in L.all_community_files() if f.exists()]
    assert files and all(S.store_path(f).exists() for f in files)
    assert S.duplicate_ids(files) == []


def test_adding_a_learning_whose_local_record_has_a_legacy_id_does_not_duplicate_it(tmp_path):
    log = tmp_path / "learnings.jsonl"
    summary = "A lesson recorded before the id hash changed"
    log.write_text(json.dumps({"id": "0123456789", "area": "taskbot", "summary": summary, "detail": "", "evidence": ""}) + "\n")
    got = L.add("taskbot", summary, path=log)
    assert got["id"] == "0123456789" and len(log.read_text().splitlines()) == 1
