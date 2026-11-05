"""Swim lanes alongside the rest of the plugin.

tests/test_swimlanes.py proves the lane maths. These tests prove the feature is safe to have switched on in a plugin that
also does everything else:

* lanes are layout only: the steps, conditions and inputs a Process runs are identical with and without them;
* the checker and the warnings say nothing new about any Process we have saved, and lanes never turn a runnable Process into one
  that is saved with errors;
* the tools that edit a loaded Process (`parts`, `find_step`, `clone_step`, `walk`) still work on a Process with lanes, and
  editing one keeps its lanes when they are asked for again;
* the new module stays pure computation (no network, files, processes) and a Process without lanes never loads it;
* these tests, and the lane tests, are in the capability's test set and in what CI runs.
"""
import ast
import copy
import json
from pathlib import Path

import pytest

from scripts import forms as F, process_builder as P, swimlanes as sl

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "process"
SAVED = sorted(p.name for p in FIXTURES.glob("*.json") if p.name not in ("start_form_one_textbox.json", "process_with_swimlanes.json"))
LANES = ["Requester", "Automations", "Manager"]
ASSIGN = {"ProcessRequest": LANES[0], "Check": LANES[1], "Review": LANES[2]}
BASE = "Automation Anywhere/Bots/Claude/Lanes"


def _parts(lanes=None, assign=None):
    io = [{"name": "sResult", "type": "STRING", "defaultValue": {"type": "STRING", "string": ""}, "output": True}]
    review = P.form_step("Review", f"{BASE}/Review", F.new_form("Review", [F.textbox("T1", "Note")]), ["Approve", "Reject"])
    steps = [P.api("Check", f"{BASE}/Check", io),
             P.if_(P.ref("Check", "sResult"), "EQ", "REVIEW", [review, P.end()],
                   [P.split({"Money": [P.api("Pay", f"{BASE}/Pay", io)], "Message": [P.bot("Notify", f"{BASE}/Notify", io)]}), P.end()])]
    root = P.root("Lanes", f"{BASE}/Start", F.new_form("Start", [F.textbox("TextBox0", "Item")]))
    return root, steps


def _build(lanes=None, assign=None):
    root, steps = _parts()
    return P.build(root, steps, lanes=lanes, assign=assign)


def _what_runs(node):
    """A node without the parts that only say where it is drawn."""
    if isinstance(node, dict):
        return {k: _what_runs(v) for k, v in node.items() if k not in ("layout", "uid")}
    if isinstance(node, list):
        return [_what_runs(v) for v in node]
    return node


# ------------------------------------------------------------------ lanes are layout only
def test_lanes_change_where_steps_are_drawn_and_nothing_that_runs():
    plain, laned = _build(), _build(LANES, ASSIGN)
    assert _what_runs(plain["nodes"]) == _what_runs(laned["nodes"])
    assert plain["variables"] == laned["variables"] and plain["properties"] == laned["properties"] and plain["triggers"] == laned["triggers"]
    assert [p for p in laned["packages"] if p["name"] != "Swimlane"] == plain["packages"]
    assert laned["swimlanes"] and not plain["swimlanes"]


def test_a_process_with_lanes_is_valid_json_and_survives_a_save_and_reload():
    laned = _build(LANES, ASSIGN)
    again = json.loads(json.dumps(laned))
    assert again == laned
    assert P.check(again) == [] and sl.check_swimlanes(again) == []


def test_two_builds_of_the_same_request_have_the_same_lanes_and_positions():
    a, b = _build(LANES, ASSIGN), _build(LANES, ASSIGN)
    assert [l["layout"] for l in a["swimlanes"]] == [l["layout"] for l in b["swimlanes"]]
    place = lambda p: [(n["commandName"], n["layout"]["x"], n["layout"]["y"]) for n, _, _ in sl._flow(p)]
    assert place(a) == place(b)


# ------------------------------------------------------------------ the checker and the warnings
@pytest.mark.parametrize("name", SAVED)
def test_putting_a_saved_process_in_lanes_adds_no_problem_and_no_new_warning(name):
    proc = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    problems, notes = P.check(copy.deepcopy(proc)), P.warnings(copy.deepcopy(proc))
    sl.add_swimlanes(proc, ["First", "Second"], {})
    sl.auto_layout(proc)
    assert P.check(proc) == problems
    assert [w for w in P.warnings(proc) if not w.startswith("Layout: ")] == notes


def test_a_layout_finding_is_a_warning_and_never_a_reason_to_save_with_errors():
    class Client:
        saved = []

        def save_bot_content(self, file_id, content, kind, has_errors=False):
            self.saved.append((file_id, kind, has_errors, content))

    proc = _build(LANES, ASSIGN)
    split = next(n for n, _, _ in sl._flow(proc) if n["commandName"] == "Split")
    split["layout"]["x"] += sl.ROW_Y                                 # the Split moves right, so its line to a branch now runs through another step
    assert P.check(proc) == []
    assert any(w.startswith("Layout: ") for w in P.warnings(proc))
    client = Client()
    assert P.save_process(client, "123", proc) == []
    file_id, kind, has_errors, content = client.saved[0]
    assert (file_id, kind, has_errors) == ("123", "process", False) and content["swimlanes"]


def test_a_process_with_a_broken_lane_structure_is_saved_with_errors():
    class Client:
        flags = []

        def save_bot_content(self, file_id, content, kind, has_errors=False):
            self.flags.append(has_errors)

    proc = _build(LANES, ASSIGN)
    proc["swimlanes"].pop()                                          # a step now points at a lane that is not there
    client = Client()
    assert P.save_process(client, "1", proc) != [] and client.flags == [True]


# ------------------------------------------------------------------ editing a Process that already has lanes
def test_the_editing_helpers_see_the_same_steps_with_and_without_lanes():
    plain, laned = _build(), _build(LANES, ASSIGN)
    names = lambda p: sorted(P._anchors_in(p["nodes"]))
    assert names(plain) == names(laned)
    assert len(list(P.walk(plain["nodes"]))) == len(list(P.walk(laned["nodes"])))
    assert P.find_step(laned, "Pay")["commandName"] == P.find_step(plain, "Pay")["commandName"]
    start, steps = P.parts(laned)
    assert _what_runs(start) == _what_runs(P.parts(plain)[0]) and len(steps) == len(P.parts(plain)[1])


def test_rebuilding_a_loaded_process_asks_for_its_lanes_again_and_gets_them_back():
    laned = _build(LANES, ASSIGN)
    titles = [l["attributes"][0]["value"]["string"] for l in laned["swimlanes"]]
    assign = {a: sl.lane_of(laned, a) for a in ("ProcessRequest", "Check", "Review")}
    start, steps = P.parts(laned)
    assert P.build(start, steps)["swimlanes"] == []                  # rebuilding without lanes gives a plain Process (by design)
    back = P.build(start, steps, lanes=titles, assign=assign)
    assert [l["attributes"][0]["value"]["string"] for l in back["swimlanes"]] == LANES
    assert {a: sl.lane_of(back, a) for a in assign} == assign
    assert P.check(back) == [] and sl.check_layout(back)["errors"] == []


def test_a_step_cloned_from_a_laned_process_joins_the_lane_of_the_step_before_it():
    laned = _build(LANES, ASSIGN)
    start, steps = P.parts(laned)
    copy_of_check = P.clone_step(P.find_step(laned, "Check"), "CheckAgain")
    assert copy_of_check["layout"] == {}                             # clone_step does not carry the lane over
    rebuilt = P.build(start, [steps[0], copy_of_check] + steps[1:], lanes=LANES, assign=ASSIGN)
    assert sl.lane_of(rebuilt, "CheckAgain") == LANES[1]             # unassigned steps follow the one before
    assert P.check(rebuilt) == [] and sl.check_swimlanes(rebuilt) == [] and sl.check_layout(rebuilt)["errors"] == []


@pytest.mark.parametrize("lanes", [["Same", "Same"], [""], ["A", "   "]])
def test_lane_titles_that_repeat_or_are_blank_are_refused_before_anything_is_built(lanes):
    with pytest.raises(sl.EditError):
        _build(lanes, {})


def test_an_empty_lane_list_means_no_lanes():
    assert _build([], {})["swimlanes"] == []


# ------------------------------------------------------------------ the module stays pure computation
def _imports(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            found |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            found.add(n.module.split(".")[0])
    return found


def test_the_lane_module_only_computes_it_never_reaches_out():
    allowed = {"__future__", "uuid", "copy", "math", "re", "json", "collections", "itertools", "typing", "functools"}
    used = _imports(ROOT / "scripts" / "swimlanes.py")
    assert used <= allowed, f"swimlanes.py imports {sorted(used - allowed)}"
    source = (ROOT / "scripts" / "swimlanes.py").read_text(encoding="utf-8")
    for call in ("open(", "eval(", "exec(", "__import__", "os.system", "Popen", "urlopen"):
        assert call not in source


def test_a_process_without_lanes_never_loads_the_lane_module():
    top_level = {n.module.split(".")[-1] for n in ast.parse((ROOT / "scripts" / "process_builder.py").read_text()).body
                 if isinstance(n, ast.ImportFrom) and n.module} | \
                {a.name for n in ast.parse((ROOT / "scripts" / "process_builder.py").read_text()).body
                 if isinstance(n, ast.ImportFrom) for a in n.names}
    assert "swimlanes" not in top_level


# ------------------------------------------------------------------ these tests run, now and in future
def test_the_lane_tests_are_in_the_process_capabilitys_test_set():
    cap = json.loads((ROOT / "capabilities" / "process" / "capability.json").read_text())
    for name in ("tests/test_swimlanes.py", "tests/test_swimlanes_integration.py"):
        assert name in cap["tests"] and (ROOT / name).is_file()
    assert "swimlanes.add_swimlanes" in json.dumps(cap) and "skills/build/references/swimlanes.md" in cap["docs"]
    assert (ROOT / "skills" / "build" / "references" / "swimlanes.md").is_file()


def test_every_test_listed_by_every_capability_exists():
    for manifest in (ROOT / "capabilities").glob("*/capability.json"):
        for name in json.loads(manifest.read_text()).get("tests", []):
            assert (ROOT / name).is_file(), f"{manifest.parent.name} lists {name}, which does not exist"


def test_the_full_suite_is_what_ci_and_the_release_run():
    assert "testpaths = tests" in (ROOT / "pytest.ini").read_text()
    for flow in ("ci.yml", "release.yml"):
        assert "scripts/review.py --tests" in (ROOT / ".github" / "workflows" / flow).read_text()
    review = (ROOT / "scripts" / "review.py").read_text()
    assert '"-m", "pytest", "-q", "-x"' in review and "--ignore" not in review and "-k " not in review
