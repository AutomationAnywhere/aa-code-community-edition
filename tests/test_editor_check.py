"""The editor's own validation, read back from an open editor tab (scripts/editor_check.py)."""
import json

from scripts import editor_check as ec

# What the snippet returned on a real API Task whose Authentication step stored its credential fields the way the editor flags.
FLAGGED = {
    "hasErrors": True,
    "nodes": [{"uid": "623d5681", "line": 7, "title": "Claude eBay: Authentication",
               "errors": {"baseUrl": {"credentialPicker": "Cannot be empty"},
                          "token": {"credentialExpression": "Invalid expression\n(hover for details)"},
                          "_error": "baseUrl.credentialPicker", "_taskbotDetails": "baseUrl.credentialPicker"}}],
    "variables": [], "packages": [], "triggers": [],
}


def test_summary_names_the_step_the_field_and_the_editors_message():
    lines = ec.summarize(FLAGGED)
    assert lines == ["line 7 Claude eBay: Authentication -- baseUrl: Cannot be empty; token: Invalid expression"]


def test_a_clean_report_summarizes_to_nothing():
    assert ec.summarize({"hasErrors": False, "nodes": [], "variables": [], "packages": [], "triggers": []}) == []


def test_package_and_variable_errors_are_reported_too():
    r = {"hasErrors": True, "nodes": [], "variables": ["sBad"], "packages": ["Rest"], "triggers": []}
    out = "\n".join(ec.summarize(r))
    assert "sBad" in out and "Rest" in out


def test_url_points_at_the_editor_of_a_file_in_either_workspace():
    assert ec.editor_url("https://cr.example.com/", 101627421) == "https://cr.example.com/index.html#/bots/repository/private/files/task/101627421/edit"
    assert ec.editor_url("https://cr.example.com", 7, workspace="public").endswith("/public/files/task/7/edit")


def test_snippet_reads_the_report_the_editor_computed_and_never_a_secret():
    js = ec.REPORT_JS
    assert "automationReport" in js and "errors" in js
    assert not any(w in js.lower() for w in ("cookie", "localstorage", "sessionstorage", "fetch("))   # reads the page's own state, nothing else


def test_cli_summarizes_a_saved_result(tmp_path, capsys):
    f = tmp_path / "r.json"
    f.write_text(json.dumps(FLAGGED))
    assert ec.main(["summarize", str(f)]) == 1
    assert "Authentication" in capsys.readouterr().out
    f.write_text(json.dumps({"hasErrors": False, "nodes": [], "variables": [], "packages": [], "triggers": []}))
    assert ec.main(["summarize", str(f)]) == 0


def test_a_process_opens_under_its_own_route():
    assert ec.editor_url("https://cr.example.com", 7, kind="process") == "https://cr.example.com/index.html#/bots/repository/private/files/process/7/edit"


def test_tree_errors_are_named_in_plain_words():
    """A Process node can be flagged by its place in the tree (nothing in its attributes): the editor reports codes such as LEAF__NOT_LEAF."""
    result = {"hasErrors": True, "nodes": [{"line": 11, "title": "AfterEnd", "errors": {}, "tree": ["LEAF__NOT_LEAF"]},
                                           {"line": 5, "title": "Split", "errors": {}, "tree": ["SPLIT__CONDITION_COUNT"]}]}
    lines = ec.summarize(result)
    assert "after an End" in lines[0] and "at least 2 branches" in lines[1]


def test_the_snippet_reads_tree_errors_too():
    assert "treeErrors" in ec.REPORT_JS


def test_the_snippet_returns_the_page_title_so_a_stale_tab_is_noticed():
    """After navigating, the tab can still hold the previous bot: the title says which bot the report is for."""
    assert "title: document.title" in ec.REPORT_JS
    assert "title: document.title" in ec.REPORT_JS and ec.summarize({"nodes": [], "title": "Foo | Edit Process | Control Room"}) == []
