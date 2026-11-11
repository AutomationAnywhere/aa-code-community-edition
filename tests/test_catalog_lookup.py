"""The catalog lookup (scripts/catalog.py) and what the catalog now keeps (scripts/build_catalog.py).

The promise under test: an agent can find and understand a built-in action without reading a package file, and nothing
the file holds is out of reach. The last tests check that promise against the real catalog when this machine has one."""

from __future__ import annotations
import json

import pytest

from scripts import catalog as C
from scripts.bot_builder import compile_steps, validate_step_fields
from scripts.build_catalog import CATALOG_FORMAT, load_catalog, write_catalog
from tests.sample_catalog import catalog as sample_catalog


@pytest.fixture(scope="module")
def cat():
    return sample_catalog()


# ---------------------------------------------------------------- what the catalog keeps

def test_catalog_keeps_what_explains_a_package_and_an_action(cat):
    rest = cat["Rest"]
    assert rest["catalogFormat"] == CATALOG_FORMAT
    assert rest["label"] == "REST Web Services" and "REST API" in rest["description"] and rest["documentationUrl"].startswith("https://")
    get = rest["commands"]["rest#restget"]
    assert get["description"].startswith("Retrieves information") and get["documentationUrl"]
    assert get["returnType"] == "DICTIONARY" and get["returnSubtype"] == "STRING" and get["returnRequired"] is True
    assert get["returnDescription"].startswith("Use 'Body'")


def test_catalog_keeps_field_labels_help_text_and_defaults(cat):
    fields = {a["name"]: a for a in cat["Rest"]["commands"]["rest#restget"]["attributes"]}
    assert fields["uriOption"]["label"] == "URI" and fields["uriOption"]["default"] == {"type": "STRING", "string": "text"}
    uri = fields["uriOption"]["options"][0]["attributes"][0]
    assert uri["name"] == "uri" and uri["required"] is True and uri["description"].startswith("e.g https://")
    assert fields["timeOut"]["default"] == {"type": "NUMBER", "number": "60000"}
    assert "label" not in fields["uriOption"]["options"][0]["attributes"][0]          # an empty label is left out, not stored as ""


def test_catalog_keeps_conditions_iterators_triggers_and_package_variables(cat):
    cond = cat["String"]["conditionals"]["stringVariable"]
    assert cond["label"] == "String condition" and [o["value"] for o in cond["attributes"][1]["options"]] == ["EQ", "NEQ", "INCLUDE", "NOTINCLUDE"]
    assert cat["Excel_MS"]["iterators"]["loop.iterators.excel"]["returnType"] == "RECORD"
    assert cat["Emailtrigger"]["triggers"]["EmailTrigger"]["attributes"][0]["required"] is True
    assert [v["name"] for v in cat["String"]["variables"]] == ["Newline"]              # the deprecated variable is dropped
    assert "conditionals" not in cat["Rest"] and "triggers" not in cat["Rest"]         # absent parts are absent, not empty


def test_deprecated_actions_are_marked(cat):
    assert cat["Rest"]["commands"]["rest#restold"]["deprecated"] is True
    assert "deprecated" not in cat["Rest"]["commands"]["rest#restget"]


def test_the_new_keys_do_not_disturb_compiling(cat):
    nodes = compile_steps("api_task", cat, [{"package": "Rest", "command_key": "rest#restget", "return_to": "dResponse", "fields": {
        "uriOption": "text", "uri": "https://example.com", "authenticationMode": "NoAuthentication", "timeOut": 30000}}])
    assert nodes[0]["commandName"] == "restGet" and nodes[0]["returnTo"] == {"type": "VARIABLE", "variableName": "dResponse"}


# ---------------------------------------------------------------- level 1: packages

def test_packages_lists_every_package_once_with_counts(cat):
    rows = {r["package"]: r for r in C.packages(cat)}
    assert set(rows) == set(cat)
    assert rows["Rest"]["actions"] == 1                       # the deprecated action is not counted
    assert rows["String"]["conditions"] == 1 and rows["Excel_MS"]["iterators"] == 1 and rows["Emailtrigger"]["triggers"] == 1
    assert rows["Python"]["script"] is True and rows["Rest"]["script"] is False


def test_packages_for_a_target_leaves_out_what_that_target_cannot_use(cat):
    api = {r["package"]: r for r in C.packages(cat, target="api_task")}
    assert "Rest" in api and "Json" in api
    assert "Excel_MS" not in api and "PDF" not in api and "Emailtrigger" not in api      # device-only
    windows = {r["package"] for r in C.packages(cat, target="taskbot_windows")}
    assert {"Excel_MS", "PDF", "Rest", "Emailtrigger"} <= windows                         # HEADLESS actions run on Windows too
    mac = {r["package"] for r in C.packages(cat, target="taskbot_macos")}
    assert "Excel_MS" in mac and "PDF" not in mac


def test_packages_grep_narrows_by_name_label_or_description(cat):
    assert [r["package"] for r in C.packages(cat, grep="excel")] == ["Excel_MS"]
    assert [r["package"] for r in C.packages(cat, grep="REST API")] == ["Rest"]
    assert C.packages(cat, grep="no such thing") == []


# ---------------------------------------------------------------- level 2: search

@pytest.mark.parametrize("query, package, label", [
    ("call a rest api", "Rest", "Get method"),
    ("read rows from a spreadsheet", "Excel_MS", "Read row"),
    ("read a pdf", "PDF", "Extract text"),
    ("convert string to number", "String", "To number"),
    ("wait 5 seconds", "Delay", "Delay"),
    ("parse json response", "Json", "Get node value"),
])
def test_search_puts_the_built_in_action_first(cat, query, package, label):
    rows = C.search(cat, query)
    assert rows, query
    assert rows[0]["package"] == package, [(r["package"], r["label"], r["score"]) for r in rows[:4]]
    assert label in [r["label"] for r in rows if r["package"] == package]


def test_search_finds_conditions_iterators_and_triggers_not_only_actions(cat):
    assert C.search(cat, "check if text contains a word")[0]["kind"] == "condition"
    assert C.search(cat, "for each row in the worksheet")[0]["kind"] == "iterator"
    assert C.search(cat, "when an email arrives")[0]["kind"] == "trigger"


def test_search_matches_whole_words_only(cat):
    assert not any(r["package"] == "Rest" for r in C.search(cat, "restart the machine"))     # "rest" is not "restart"


def test_search_respects_the_target(cat):
    assert all("api_task" in r["targets"] for r in C.search(cat, "read rows from a spreadsheet", target="api_task"))
    assert not any(r["package"] == "Excel_MS" for r in C.search(cat, "read rows from a spreadsheet", target="api_task"))


def test_search_never_returns_a_deprecated_action(cat):
    assert not any(r["key"] == "rest#restold" for r in C.search(cat, "get method legacy rest", limit=50))


def test_script_packages_rank_below_built_in_actions_and_can_be_left_out(cat):
    rows = C.search(cat, "run python script to convert a string to a number", limit=50)
    kinds = [r["script"] for r in rows]
    assert True in kinds and kinds == sorted(kinds)                                           # every built-in hit comes before Python
    assert not any(r["script"] for r in C.python_alternatives(cat, "run python script to convert a string to a number"))
    assert C.python_alternatives(cat, "convert string to number")[0]["label"] == "To number"


def test_search_with_nothing_to_look_for_returns_nothing(cat):
    assert C.search(cat, "") == [] and C.search(cat, "the of a") == []
    assert C.search(cat, "zzzz qqqq") == []


def test_search_limit(cat):
    assert len(C.search(cat, "string number json rest excel", limit=3)) == 3


# ---------------------------------------------------------------- level 3: one package

def test_actions_lists_each_action_with_what_it_returns_and_needs(cat):
    rows = {r["label"]: r for r in C.actions(cat, "Json")}
    assert set(rows) == {"Start session", "Get node value", "End session"}
    node = rows["Get node value"]
    assert node["returns"] == "STRING" and node["return_required"] is True and node["required"] == ["session", "nodePath"]
    assert rows["Start session"]["required"] == ["inputType", "data"]            # the default choice's own required field is included


def test_actions_hides_deprecated_unless_asked(cat):
    assert [r["key"] for r in C.actions(cat, "Rest")] == ["rest#restget"]
    assert {r["key"] for r in C.actions(cat, "Rest", include_deprecated=True)} == {"rest#restget", "rest#restold"}


def test_actions_for_a_target(cat):
    assert C.actions(cat, "Excel_MS", target="api_task") == []
    assert len(C.actions(cat, "Excel_MS", target="taskbot_windows")) == 3


@pytest.mark.parametrize("given", ["Rest", "rest", "REST Web Services", "rest web services", " Rest "])
def test_a_package_is_found_by_name_label_or_key_in_any_case(cat, given):
    assert C.resolve_package(cat, given) == "Rest"


@pytest.mark.parametrize("given", ["rest#restget", "restget", "restGet", "Get method", "get method"])
def test_an_action_is_found_by_key_name_or_label(cat, given):
    assert C.resolve_action(cat, "Rest", given)[0] == "rest#restget"


def test_an_unknown_name_says_what_is_near(cat):
    with pytest.raises(C.CatalogLookupError) as e:
        C.resolve_package(cat, "Jsn")
    assert "Json" in str(e.value)
    with pytest.raises(C.CatalogLookupError) as e:
        C.resolve_action(cat, "Json", "get node")
    assert "Get node value" in str(e.value) and "catalog.py actions" in str(e.value)


def test_members_and_package_variables(cat):
    assert [(r["package"], r["key"]) for r in C.members(cat, "conditions")] == [("String", "stringVariable")]
    assert C.members(cat, "iterators", "Excel_MS")[0]["label"] == "For each row in worksheet"
    assert C.members(cat, "triggers", target="api_task") == []
    assert C.package_variables(cat, "String") == [{"package": "String", "name": "Newline", "type": "STRING", "description": "A line break",
                                                  "allowedAgentTargets": ["HEADLESS"], "token": "$String:Newline$"}]


# ---------------------------------------------------------------- level 4: one action

def test_show_explains_an_action_in_full(cat):
    text = C.describe_action(cat, "Rest", "Get method")
    for expected in ("Rest > Get method", "[rest#restget]", "Retrieves information", "runs in: API Task, Windows, macOS",
                     "returns: DICTIONARY of STRING (must be assigned to a variable)", "Use 'Body' as key", "docs: https://",
                     '* uriOption  RADIO  "URI"  default "text"', '= "text"  "Enter the URI"', "* uri  TEXT", "e.g https://domainname.com/resource",
                     '= "Basic"  "Basic"', '* basicUserName  CREDENTIAL  "Username"', "(group", "when ticked:", "* downloadFileName  TEXT",
                     "[GREATER_THAN=0]", "default 60000", "note: Some authentication modes"):
        assert expected in text, expected
    assert "macNote" not in text                                   # a help text is shown as a note, not as a field to fill


def _field_names(attrs):
    for a in attrs or []:
        if a.get("type") not in ("HELP", "DIVIDER", "GROUP"):
            yield a["name"]
        yield from _field_names(a.get("attributes"))
        for o in a.get("options") or []:
            yield from _field_names(o.get("attributes"))


def test_show_loses_no_field_of_any_action(cat):
    for pkg, entry in cat.items():
        for key, command in entry["commands"].items():
            text = C.describe_action(cat, pkg, key)
            assert [n for n in _field_names(command["attributes"]) if n not in text] == [], (pkg, key)


def test_step_skeleton_holds_the_required_fields_at_the_default_choices(cat):
    step = C.step_skeleton(cat, "Rest", "restget")
    assert step == {"package": "Rest", "command_key": "rest#restget", "return_to": "<DICTIONARY of STRING variable, must be assigned>", "fields": {
        "uriOption": "text", "uri": "<TEXT: uri>", "authenticationMode": "NoAuthentication", "captureFailureResponse": False,
        "downloadFile": False, "timeOut": 60000}}


def test_step_skeleton_follows_a_choice(cat):
    fields = C.step_skeleton(cat, "Rest", "restget", {"authenticationMode": "Basic", "uriOption": "credential"})["fields"]
    assert fields["authenticationMode"] == "Basic" and fields["basicUserName"] == "<CREDENTIAL: Username>" and "basicPassword" in fields
    assert "uriCV" in fields and "uri" not in fields


def test_step_skeleton_always_validates_as_printed(cat):
    for pkg, entry in cat.items():
        for key, command in entry["commands"].items():
            validate_step_fields(command, pkg, C.step_skeleton(cat, pkg, key)["fields"])       # raises on an unknown or missing field


def test_a_filled_skeleton_compiles(cat):
    step = C.step_skeleton(cat, "Json", "getnodevalue")
    step["fields"].update(session="Answer", nodePath="$.id")
    step["return_to"] = "sId"
    node = compile_steps("api_task", cat, [step])[0]
    assert node["commandName"] == "getNodeValue" and {a["name"] for a in node["attributes"]} == {"session", "nodePath"}


def test_usable_targets_matches_what_the_builder_accepts():
    assert C.usable_targets(["HEADLESS", "MAC_OS"]) == ["api_task", "taskbot_windows", "taskbot_macos"]
    assert C.usable_targets(["WINDOWS"]) == ["taskbot_windows"] and C.usable_targets([]) == []


# ---------------------------------------------------------------- the command line

@pytest.fixture()
def catalog_dir(tmp_path, cat):
    write_catalog(cat, str(tmp_path))
    return str(tmp_path)


def run(capsys, catalog_dir, *argv):
    code = C.main(["--catalog-dir", catalog_dir, *argv])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_cli_packages_search_actions_show_step(capsys, catalog_dir):
    code, out, _ = run(capsys, catalog_dir, "packages", "--target", "api_task")
    assert code == 0 and "Rest (REST Web Services): 1 actions" in out and "Excel_MS" not in out and "[script: last resort]" in out
    code, out, _ = run(capsys, catalog_dir, "search", "call a rest api")
    assert code == 0 and out.startswith("action    Rest > Get method  [rest#restget] -> DICTIONARY")
    code, out, _ = run(capsys, catalog_dir, "actions", "json")
    assert code == 0 and "Get node value  [getnodevalue] -> STRING (required)" in out and "needs: session, nodePath" in out
    code, out, _ = run(capsys, catalog_dir, "show", "Rest", "Get method", "--choose", "authenticationMode=Basic")
    assert code == 0 and '"basicUserName": "<CREDENTIAL: Username>"' in out
    code, out, _ = run(capsys, catalog_dir, "step", "Delay", "delay")
    assert code == 0 and json.loads(out)["fields"]["delayType"] == "regular"


def test_cli_conditions_iterators_triggers_variables(capsys, catalog_dir):
    code, out, _ = run(capsys, catalog_dir, "conditions", "String")
    assert code == 0 and '= "INCLUDE"  "Includes"' in out
    code, out, _ = run(capsys, catalog_dir, "iterators")
    assert code == 0 and "Excel_MS > For each row in worksheet" in out
    code, out, _ = run(capsys, catalog_dir, "triggers")
    assert code == 0 and "Emailtrigger > Email event" in out
    code, out, _ = run(capsys, catalog_dir, "variables", "String")
    assert code == 0 and out.startswith("$String:Newline$  STRING")


def test_cli_says_what_is_near_for_a_wrong_name_and_exits_1(capsys, catalog_dir):
    code, out, err = run(capsys, catalog_dir, "show", "Jsn", "x")
    assert code == 1 and out == "" and "Json" in err
    code, _, err = run(capsys, catalog_dir, "show", "Json", "nope")
    assert code == 1 and "List them" in err


def test_cli_marks_script_packages_as_a_last_resort(capsys, catalog_dir):
    _, out, _ = run(capsys, catalog_dir, "show", "Python", "runscript")
    assert "Use it only when no built-in action fits" in out
    _, out, _ = run(capsys, catalog_dir, "actions", "Python")
    assert "Use a built-in action when one fits" in out


def test_cli_without_a_catalog_points_at_onboarding(capsys, tmp_path):
    code, out, err = run(capsys, str(tmp_path), "packages")
    assert code == 2 and "onboarding" in err


def test_cli_tells_an_old_catalog_to_refresh_but_still_answers(capsys, tmp_path):
    old = {"Json": {"packageKey": "json", "packageVersion": "1.0.0", "commands": {"json#endsession": {
        "commandName": "endSession", "label": "End session", "allowedAgentTargets": ["HEADLESS"], "attributes": []}}}}
    write_catalog(old, str(tmp_path))
    assert C.is_old_format(load_catalog(str(tmp_path))) is True
    code, out, err = run(capsys, str(tmp_path), "actions", "Json")
    assert code == 0 and "End session" in out and "older plugin version" in err


def test_a_reply_is_a_fraction_of_the_package_file(cat, capsys, catalog_dir):
    """The point of the lookup: one action costs a few hundred characters, not the whole package file."""
    whole = len(json.dumps(cat["Rest"], indent=2))
    _, out, _ = run(capsys, catalog_dir, "show", "Rest", "restget")
    assert len(out) < whole / 2


# ---------------------------------------------------------------- the same promises, on this machine's real catalog

@pytest.fixture(scope="module")
def real():
    try:
        found = load_catalog()
    except OSError:
        found = {}
    if not found or C.is_old_format(found):
        pytest.skip("no current catalog on this machine (onboard, or refresh the catalog, to run the whole-tenant checks)")
    return found


def test_real_catalog_every_step_skeleton_validates(real):
    for pkg, entry in real.items():
        for key, command in entry["commands"].items():
            validate_step_fields(command, pkg, C.step_skeleton(real, pkg, key)["fields"])


def test_real_catalog_show_loses_no_field(real):
    for pkg, entry in real.items():
        for key, command in entry["commands"].items():
            text = C.describe_action(real, pkg, key)
            assert [n for n in _field_names(command["attributes"]) if n not in text] == [], (pkg, key)


def test_real_catalog_every_package_is_reachable_from_the_package_list(real):
    assert {r["package"] for r in C.packages(real)} == set(real)
