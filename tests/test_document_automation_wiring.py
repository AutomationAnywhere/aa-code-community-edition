"""Document Automation wiring in CE: the sub-process step that calls a generated Document Workspace Process, the separate
`da` learnings domain, the stop-hook nudge, the capability route and the build skill's routing rule."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import capabilities as CAP
from scripts import learnings as L
from scripts import process_builder as P
from scripts.hooks import session_hooks as H

ROOT = Path(__file__).resolve().parent.parent
DWP = r"Bots\Document Workspace Processes\Invoices_LI\Invoices_LI"


def _generated_interface():
    """The six inputs a generated Document Workspace Process declares (as read from one the import created)."""
    names = [("LearningInstanceName", "STRING"), ("InputFile", "FILE"), ("InputFileName", "STRING"),
             ("OutputFolder", "STRING"), ("GroupLabel", "STRING"), ("Version", "STRING")]
    return [{"type": t, "name": n, "subType": "ANY", "readOnly": False, "aariLabel": n, "input": True, "output": False,
             "key": ""} for n, t in names]


# ---------------------------------------------------------------- process_step
def test_process_step_matches_the_editor_saved_shape():
    step = P.process_step("ExtractDocs", DWP, _generated_interface(), {
        "LearningInstanceName": "Invoices_LI",
        "InputFile": P.ref("ProcessRequest", "File0", "input"),
        "OutputFolder": r"C:\Temp\Invoices"})
    assert (step["packageName"], step["commandName"]) == ("AutomationAnywhereWorkflowTask", "Process")
    assert step["anchor"] == {"type": "STRING", "string": "ExtractDocs"}
    attrs = {a["name"]: a["value"] for a in step["attributes"]}
    assert attrs["taskName"]["string"] == "ExtractDocs"
    assert attrs["hideTask"] == {"type": "BOOLEAN", "boolean": False}
    assert "targetUsers" not in attrs
    auto = attrs["automation"]["automation"]
    assert auto["file"]["string"] == ("repository:///Automation%20Anywhere/Bots/Document%20Workspace%20Processes/"
                                      "Invoices_LI/Invoices_LI")
    inputs = {i["key"]: i["value"] for i in auto["inputVariables"]}
    assert inputs["LearningInstanceName"] == {"type": "STRING", "string": "Invoices_LI"}
    assert inputs["InputFile"] == {"type": "FILE", "expression": "$&ProcessRequest{input}{File0}$"}
    assert [v["name"] for v in auto["variables"]] == [v["name"] for v in _generated_interface()]


def test_process_step_target_roles_and_unknown_inputs():
    step = P.process_step("ExtractDocs", DWP, _generated_interface(), target_roles=["Default Role"])
    attrs = {a["name"]: a["value"] for a in step["attributes"]}
    assert attrs["targetUsers"] == {"type": "USERGROUP", "userGroup": {"type": "ROLE", "names": ["Default Role"]}}
    with pytest.raises(ValueError, match="not an input"):
        P.process_step("ExtractDocs", DWP, _generated_interface(), {"Nope": "x"})


def test_a_process_with_a_process_step_passes_check():
    from scripts import forms as F
    root = P.root("Invoice intake", "Bots/Claude/Inv/StartForm", F.new_form("Invoice", [F.textbox("TextBox0", "Path")]))
    steps = [P.process_step("ExtractDocs", DWP, _generated_interface(),
                            {"LearningInstanceName": "Invoices_LI", "InputFileName": P.ref("ProcessRequest", "TextBox0", "input")}),
             P.end()]
    proc = P.build(root, steps)
    assert P.check(proc) == []


# ---------------------------------------------------------------- learnings: the da domain
@pytest.fixture
def logs(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "load_config", lambda: {})
    build, da = tmp_path / "learnings.jsonl", tmp_path / "learnings-da.jsonl"
    monkeypatch.setitem(L.DOMAINS["build"], "log", build)
    monkeypatch.setitem(L.DOMAINS["da"], "log", da)
    return {"build": build, "da": da}


def test_da_learnings_use_their_own_log_and_areas(logs):
    L.add("tuning", "An alias match bypasses the GenAI prompt entirely", "symptom -> cause -> fix", "runs", domain="da")
    assert len(L.read_log(logs["da"])) == 1 and not L.read_log(logs["build"])
    assert "alias match" in L.show(domain="da") and "alias match" not in L.show()
    with pytest.raises(ValueError, match="domain 'da'"):
        L.add("taskbot", "A taskbot area is not a Document Automation area", domain="da")
    with pytest.raises(ValueError, match="domain must be"):
        L.add("other", "An unknown domain is refused outright here", domain="nope")


def test_da_scrub_hides_document_names_and_quoted_values(logs):
    t = L.scrub('invoice_0042.pdf extracted "INV-2291" and \'12/03/2025\' from scan.TIFF; label "Total"', domain="da")
    assert "invoice_0042" not in t and "INV-2291" not in t and "12/03/2025" not in t and "scan.TIFF" not in t
    assert '"Total"' in t                                   # quoted text without digits is left for a person to review
    assert "invoice_0042.pdf" in L.scrub("invoice_0042.pdf")  # the build domain keeps its existing behaviour


def test_da_export_merges_into_the_doc_automation_community_file(logs, tmp_path, monkeypatch):
    build_comm, da_comm = tmp_path / "build.md", tmp_path / "da.md"
    monkeypatch.setitem(L.DOMAINS["build"], "community", build_comm)
    monkeypatch.setitem(L.DOMAINS["da"], "community", da_comm)
    L.add("import", "Importing a .dw also creates the generated process set", "d", "e", domain="da")
    L.add("rest", "REST PUT bodies need headerContentType application/json", "d", "e")
    da_exp, build_exp = tmp_path / "da-export.md", tmp_path / "build-export.md"
    da_exp.write_text(L.export_markdown(domain="da"), encoding="utf-8")
    build_exp.write_text(L.export_markdown(), encoding="utf-8")
    assert L.export_domain(da_exp.read_text(encoding="utf-8")) == "da"
    assert L.merge([str(da_exp), str(build_exp)]) == 2
    assert "generated process" in da_comm.read_text(encoding="utf-8")
    assert da_comm.read_text(encoding="utf-8").startswith("# Community learnings -- Document Automation")
    assert "REST PUT" in build_comm.read_text(encoding="utf-8") and "REST PUT" not in da_comm.read_text(encoding="utf-8")
    assert L.merge([str(da_exp)]) == 0                      # deduped


def test_issue_body_for_da_declares_the_domain_so_pull_routes_it(logs):
    L.add("extraction", "MRC scans extract mostly empty in batch mode", "d", "e", domain="da")
    body = L.build_issue_body(L.read_log(logs["da"]), domain="da")
    assert L.export_domain(body) == "da"
    assert L.export_domain(L.build_issue_body(L.read_log(logs["da"]))) == "build"


def test_move_between_domains(logs):
    e = L.add("other", "This learning belongs to Document Automation really", domain="build")
    moved = L.move(e["id"], "da", area="tuning")
    assert moved["area"] == "tuning"
    assert not L.read_log(logs["build"]) and L.read_log(logs["da"])[0]["id"] == e["id"]


def test_contribute_covers_both_domains(logs, tmp_path, monkeypatch):
    monkeypatch.setitem(L.DOMAINS["build"], "community", tmp_path / "build.md")
    monkeypatch.setitem(L.DOMAINS["da"], "community", tmp_path / "da.md")
    L.add("rest", "REST DELETE needs no body but still wants the header", "d", "e")
    L.add("truth_data", "Truth values must match the normalized output format", "d", "e", domain="da")
    r = L.contribute()
    assert r["added"] == 2 and "document-automation" in r["capabilities"]
    assert (tmp_path / "da.md").exists() and (tmp_path / "build.md").exists()


# ---------------------------------------------------------------- hooks
def _call(cmd):
    return json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": cmd}}]}})


def _result(text):
    return json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "content": text}]}})


def test_stop_hook_points_da_work_at_the_da_domain():
    text = "\n".join([_call('python3 "scripts/doc_automation.py" build-li --name X'),
                      _call('python3 "scripts/doc_automation.py" import x.dw --yes'),
                      _result("Traceback (most recent call last)")])
    reason, _ = H.decide_stop({"session_id": "s"}, text, {})
    assert reason and "--domain da" in reason and "truth_data" in reason


def test_stop_hook_without_da_work_does_not_mention_the_da_domain():
    text = "\n".join([_call("client.save_bot_content(x)"), _call("client.run_cases(y)"), _result("RUN_FAILED")])
    reason, _ = H.decide_stop({"session_id": "s"}, text, {})
    assert reason and "--domain da" not in reason


# ---------------------------------------------------------------- routing
def test_document_extraction_routes_to_the_document_automation_capability():
    caps = {c["id"]: c for c in CAP.load_all()}
    assert caps["document-automation"]["_usable"], caps["document-automation"].get("_reason")
    assert "process_step" in caps["process"]["entrypoints"]["functions"]


def test_build_skill_defaults_document_extraction_to_document_automation():
    text = (ROOT / "skills" / "build" / "SKILL.md").read_text(encoding="utf-8")
    assert "Document extraction defaults to Document Automation" in text
    assert "instead of the basic PDF package" in text and "capabilities/document-automation/ROLE.md" in text
    assert not (ROOT / "skills" / "doc-automation").exists(), "Document Automation is a capability of build, not its own skill"
    da = (ROOT / "capabilities" / "document-automation" / "ROLE.md").read_text(encoding="utf-8")
    assert "a fixed-layout text PDF with one or two fields is a fair reason to switch" in da
    assert "hybrid" not in da.lower() and "aacodemcp" not in da and "process-builder" not in da
