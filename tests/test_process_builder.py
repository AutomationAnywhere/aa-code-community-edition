"""Native Process building. Node shapes were read from Processes the Control Room editor saved (tests/fixtures/process/)."""
import json
import os

import pytest

from scripts import forms as F
from scripts import process_builder as P

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "process")
BASE = "Automation Anywhere/Bots/Claude/Invoices"


def _interface():
    return [{"name": "sVendor", "type": "STRING", "defaultValue": {"type": "STRING", "string": ""}, "input": True},
            {"name": "sResult", "type": "STRING", "defaultValue": {"type": "STRING", "string": ""}, "output": True},
            {"name": "bSuccess", "type": "BOOLEAN", "defaultValue": {"type": "BOOLEAN", "boolean": "true"}, "output": True}]


def _start_form():
    return F.new_form("Invoice", [F.textbox("TextBox0", "Vendor")])


def _simple(steps=None):
    root = P.root("Invoice intake", f"{BASE}/StartForm", _start_form())
    return P.build(root, steps if steps is not None else [P.end()])


def test_paths_use_the_plain_url_form_the_editor_writes():
    assert P.automation_path("Automation Anywhere\\Bots\\Claude\\My Folder\\Task") == "repository:///Automation%20Anywhere/Bots/Claude/My%20Folder/Task"
    assert P.automation_path("Bots/Claude/Task") == "repository:///Automation%20Anywhere/Bots/Claude/Task"


def test_reference_to_an_earlier_steps_output():
    assert P.ref("Validate", "sResult") == "$&Validate{output}{sResult}$"
    assert P.ref("ProcessRequest", "TextBox0", "input") == "$&ProcessRequest{input}{TextBox0}$"


def test_root_matches_the_editor_saved_start_form_step():
    saved = json.load(open(os.path.join(FIX, "process_form_split_join_bots.json")))["nodes"][0]
    mine = P.root("Number Manipulation", "Automation Anywhere/Bots/Claude/ProcessGuidance/Startform",
                  json.load(open(os.path.join(FIX, "start_form_one_textbox.json"))))
    def attrs(n): return {a["name"]: a["value"] for a in n["attributes"]}
    assert attrs(mine)["startWith"] == attrs(saved)["startWith"] == {"type": "STRING", "string": "FORM"}
    assert attrs(mine)["automation"] == attrs(saved)["automation"]
    assert mine["anchor"] == saved["anchor"] and mine["packageName"] == saved["packageName"] == "AutomationAnywhereWorkflowEvent"


def test_a_bot_step_matches_the_editor_saved_shape():
    saved = json.load(open(os.path.join(FIX, "process_form_split_join_bots.json")))
    multiply = saved["nodes"][1]["children"][1]                      # the TaskBot after the join
    assert multiply["commandName"] == "Bot"
    mine = P.bot("Bot", "Automation Anywhere/Bots/Claude/ProcessGuidance/Multiply",
                 [{"name": "nValue1", "type": "NUMBER", "defaultValue": {"type": "NUMBER", "number": "0"}, "input": True},
                  {"name": "nFinalValue", "type": "NUMBER", "defaultValue": {"type": "NUMBER", "number": "0"}, "output": True}],
                 {"nValue1": "$&InputValue1{output}{nValueforOutput}$"})
    def attrs(n): return {a["name"]: a["value"] for a in n["attributes"]}
    assert attrs(mine)["executionMode"] == attrs(multiply)["executionMode"]
    assert attrs(mine)["queueTimeout"] == attrs(multiply)["queueTimeout"]
    a = attrs(mine)["automation"]["automation"]
    assert a["inputVariables"] == [{"key": "nValue1", "value": {"type": "NUMBER", "expression": "$&InputValue1{output}{nValueforOutput}$"}}]
    assert a["file"] == {"type": "FILE", "string": "repository:///Automation%20Anywhere/Bots/Claude/ProcessGuidance/Multiply"}


def test_build_gives_every_node_a_unique_uid_and_the_editor_packages():
    proc = _simple([P.api("Validate", f"{BASE}/Validate", _interface(), {"sVendor": P.ref("ProcessRequest", "TextBox0", "input")}), P.end()])
    uids = [n["uid"] for n in P.walk(proc["nodes"])]
    assert len(uids) == len(set(uids))
    assert {p["name"] for p in proc["packages"]} == {"AutomationAnywhereWorkflowEvent", "AutomationAnywhereWorkflowTask"}
    assert proc["properties"] == {"processCodeVersion": "2"} and proc["triggers"] == [] and proc["swimlanes"] == []


def test_an_if_has_then_children_and_an_else_branch():
    proc = _simple([P.api("Validate", f"{BASE}/Validate", _interface()),
                    P.if_(P.ref("Validate", "sResult"), "EQ", "EXCEPTION", [P.end("FAIL")], [P.end()], label="Exception?")])
    top = proc["nodes"][2]
    assert top["commandName"] == "If" and top["packageName"] == "AutomationAnywhereWorkflowLogic"
    assert [c["commandName"] for c in top["children"]] == ["End"]
    assert [b["commandName"] for b in top["branches"]] == ["Else"] and [c["commandName"] for c in top["branches"][0]["children"]] == ["End"]
    cond = next(a for a in top["attributes"] if a["name"] == "conditional")
    assert {x["name"]: x["value"].get("expression") or x["value"]["string"] for x in cond["attributes"] if x["name"] != "caseSensitive"} == {
        "source": "$&Validate{output}{sResult}$", "operator": "EQ", "target": "EXCEPTION"}


def test_a_split_puts_its_merge_first_in_children_and_the_steps_after_it_follow():
    proc = _simple([P.split({"A": [P.api("StepA", f"{BASE}/A", _interface())], "B": [P.api("StepB", f"{BASE}/B", _interface())]}), P.end()])
    split = proc["nodes"][1]
    assert [c["commandName"] for c in split["children"]] == ["SplitMerge", "End"]
    assert [b["commandName"] for b in split["branches"]] == ["SplitBranchStart"] * 2
    assert [c["commandName"] for c in split["branches"][0]["children"]] == ["Api", "SplitBranchEnd"]


def test_a_form_step_carries_buttons_assignee_and_the_forms_variables():
    form = F.new_form("Review", [F.textbox("TextBox0", "Vendor", read_only=True), F.textarea("TextArea0", "Comment")])
    step = P.form_step("Review", f"{BASE}/Review", form, ["Approve", "Reject"], {"TextBox0": P.ref("ProcessRequest", "TextBox0", "input")})
    a = {x["name"]: x["value"] for x in step["attributes"]}
    assert a["taskContributor"] == {"type": "STRING", "string": "CREATOR"} and a["formMode"] == {"type": "STRING", "string": "INTERACTIVE"}
    labels = [[d for d in b["dictionary"] if d["key"] == "label"][0]["value"]["string"] for b in a["formButtons"]["list"]]
    assert labels == ["Approve", "Reject"]
    auto = a["automation"]["automation"]
    assert [v["name"] for v in auto["variables"]] == ["TextBox0", "TextArea0"]
    assert auto["inputVariables"][0]["key"] == "TextBox0"


def test_the_button_a_person_pressed_is_read_from_the_steps_meta_status():
    """Confirmed live: `{output}{status}` fails the run ("No 'output' variable named 'status'"), `$Step.status$` fails the start; `{meta}{status}`
    holds the label of the pressed button (Approve took one branch, Reject the other)."""
    assert P.button("Review") == "$&Review{meta}{status}$"


def test_a_decision_on_a_pressed_button_passes_check_after_that_form_step():
    form = F.new_form("Review", [F.textbox("TextBox0", "Vendor")])
    steps = [P.form_step("Review", f"{BASE}/Review", form, ["Approve", "Reject"]),
             P.if_(P.button("Review"), "EQ", "Approve", [P.end()], [P.end()])]
    assert P.check(_simple(steps)) == []


def test_steps_can_be_given_a_name_that_people_see_in_the_request():
    form = F.new_form("Review", [F.textbox("TextBox0", "Vendor")])
    for step in (P.api("A", f"{BASE}/A", _interface(), task_name="Validate the invoice"),
                 P.bot("B", f"{BASE}/B", _interface(), task_name="Archive the record"),
                 P.form_step("C", f"{BASE}/C", form, ["OK"], task_name="Review the exception")):
        assert {x["name"]: x["value"] for x in step["attributes"]}["taskName"]["string"] in ("Validate the invoice", "Archive the record", "Review the exception")


# ---------------------------------------------------------------- the rules that make publish answer only "Process validation failed"
def test_check_passes_a_sound_process():
    proc = _simple([P.api("Validate", f"{BASE}/Validate", _interface()),
                    P.if_(P.ref("Validate", "sResult"), "EQ", "EXCEPTION", [P.end("FAIL")], [P.end()])])
    assert P.check(proc) == []


def test_check_flags_an_if_directly_after_an_if():
    two = [P.if_("$a$", "EQ", "1", [P.end()], [P.end()]), P.if_("$b$", "EQ", "2", [P.end()], [P.end()])]
    assert any("directly followed" in p for p in P.check(_simple(two)))


def test_check_flags_an_if_that_starts_another_ifs_branch():
    inner = P.if_("$b$", "EQ", "2", [P.end()], [P.end()])
    assert any("first step" in p for p in P.check(_simple([P.if_("$a$", "EQ", "1", [inner], [P.end()])])))


# An If that ends a Split branch (a review gate inside one branch). The three shapes were read in the Process editor on 2026-11-05.
def _review_form():
    return F.new_form("Review", [F.textbox("TextBox0", "Comment")])


def _gate_split(then, otherwise):
    route = [P.api("Route", f"{BASE}/Route", _interface()),
             P.if_(P.ref("Route", "sResult"), "EQ", "REVIEW", then, otherwise, label="Needs review?")]
    return P.split({"RouteBranch": route, "NotifyBranch": [P.api("Notify", f"{BASE}/Notify", _interface())]})


def _cmds(nodes):
    return [n["commandName"] for n in nodes]


def test_an_if_ending_a_split_branch_gets_a_branch_exit_inside_each_path_and_passes_check():
    # Valid in the editor: If [Form, SplitBranchEnd] Else [SplitBranchEnd]; an Else path that is only the exit is fine.
    review = P.form_step("Review", f"{BASE}/Review", _review_form(), ["Done"])
    proc = _simple([_gate_split([review], []), P.end()])
    branch = proc["nodes"][1]["branches"][0]
    gate = branch["children"][-1]
    assert _cmds(branch["children"]) == ["Api", "If"]
    assert _cmds(gate["children"]) == ["Form", "SplitBranchEnd"]
    assert _cmds(gate["branches"][0]["children"]) == ["SplitBranchEnd"]
    assert P.check(proc) == []


def test_check_flags_an_if_whose_then_path_is_only_the_branch_exit():
    # Invalid in the editor ("End node not allowed"): If [SplitBranchEnd] Else [Form, SplitBranchEnd].
    review = P.form_step("Review", f"{BASE}/Review", _review_form(), ["Done"])
    proc = _simple([_gate_split([], [review]), P.end()])
    gate = proc["nodes"][1]["branches"][0]["children"][-1]
    assert _cmds(gate["children"]) == ["SplitBranchEnd"] and _cmds(gate["branches"][0]["children"]) == ["Form", "SplitBranchEnd"]
    problems = P.check(proc)
    assert any("Then path needs at least one step before its Branch exit" in p and "swap the condition" in p for p in problems), problems


def test_check_flags_a_branch_exit_placed_after_an_if_and_says_where_it_goes():
    # Invalid in the editor: If [Form] Else [] followed by SplitBranchEnd, outside both paths.
    review = P.form_step("Review", f"{BASE}/Review", _review_form(), ["Done"])
    proc = _simple([_gate_split([review], []), P.end()])
    branch = proc["nodes"][1]["branches"][0]
    gate = branch["children"][-1]
    gate["children"] = gate["children"][:-1]
    gate["branches"][0]["children"] = []
    branch["children"].append({"uid": P.uid(), "layout": {}, "commandName": "SplitBranchEnd",
                               "packageName": "AutomationAnywhereWorkflowLogic", "disabled": False, "attributes": []})
    problems = P.check(proc)
    assert any("directly followed by SplitBranchEnd" in p and "inside each of its paths (Then and Else), not after the If" in p
               for p in problems), problems
    assert not any("Then path needs" in p for p in problems)


def test_check_flags_a_path_that_does_not_end():
    assert any("end" in p.lower() for p in P.check(_simple([P.api("Validate", f"{BASE}/Validate", _interface())])))


def test_check_flags_a_duplicate_step_name():
    steps = [P.api("Same", f"{BASE}/A", _interface()), P.api("Same", f"{BASE}/B", _interface()), P.end()]
    assert any("Same" in p and "twice" in p for p in P.check(_simple(steps)))


def test_check_flags_a_reference_to_a_step_that_does_not_exist():
    steps = [P.api("Validate", f"{BASE}/Validate", _interface(), {"sVendor": P.ref("Nowhere", "x")}), P.end()]
    assert any("Nowhere" in p for p in P.check(_simple(steps)))


def test_check_allows_a_step_after_a_join_to_use_values_from_inside_the_branches():
    steps = [P.split({"A": [P.api("InA", f"{BASE}/A", _interface(), {"sVendor": "x"})], "B": [P.api("InB", f"{BASE}/B", _interface(), {"sVendor": "y"})]}),
             P.api("After", f"{BASE}/C", _interface(), {"sVendor": P.ref("InA", "sResult") + P.ref("InB", "sResult")}), P.end()]
    assert P.check(_simple(steps)) == []


def test_check_still_flags_a_branch_that_uses_a_value_from_its_sibling_branch():
    steps = [P.split({"A": [P.api("InA", f"{BASE}/A", _interface(), {"sVendor": P.ref("InB", "sResult")})], "B": [P.api("InB", f"{BASE}/B", _interface())]}), P.end()]
    assert any("InB" in p for p in P.check(_simple(steps)))


def test_check_flags_a_condition_on_a_step_that_comes_later():
    steps = [P.if_(P.ref("Later", "sResult"), "EQ", "x", [P.end()], [P.end()])]
    assert any("Later" in p for p in P.check(_simple(steps)))


def test_check_flags_a_step_name_with_a_space_because_references_to_it_break_the_run():
    """Found live: a step named "Validate invoice" published, but any step that read its output made the run fail preprocessing."""
    steps = [P.api("Validate invoice", f"{BASE}/Validate", _interface()), P.end()]
    assert any("Validate invoice" in p and "letters" in p for p in P.check(_simple(steps)))


def test_a_reference_in_a_condition_is_saved_as_an_expression_and_plain_text_as_a_string():
    """The editor-saved If (hybrid fixture) writes source as `expression` and target as `string`; a reference stored as a string is
    compared as literal text, so the If silently takes its else branch on every run (found live)."""
    n = P.if_(P.ref("Validate", "sResult"), "EQ", "EXCEPTION", [P.end()], [P.end()])
    attrs = {a["name"]: a["value"] for a in next(a for a in n["attributes"] if a["name"] == "conditional")["attributes"]}
    assert attrs["source"] == {"type": "STRING", "expression": "$&Validate{output}{sResult}$"}
    assert attrs["target"] == {"type": "STRING", "string": "EXCEPTION"}


# ---------------------------------------------------------------- the editor's own validation rules (read from its rule catalog)
def _form():
    return F.new_form("Review", [F.textbox("TextBox0", "Vendor")])


def test_check_flags_an_end_status_the_editor_does_not_offer():
    """The editor offers SUCCESS, FAIL and CANCEL only."""
    assert any("ERROR" in p for p in P.check(_simple([P.end("ERROR")])))
    for status in ("SUCCESS", "FAIL", "CANCEL"):
        assert P.check(_simple([P.end(status)])) == []


def test_check_flags_a_step_placed_after_an_end():
    assert any("after" in p and "End" in p for p in P.check(_simple([P.end(), P.api("Late", f"{BASE}/L", _interface())])))


def test_check_flags_form_buttons_the_editor_rejects():
    """At most 4 buttons, each unique and made of letters, digits, hyphens and spaces."""
    for buttons in (["A", "B", "C", "D", "E"], ["Yes", "Yes"], ["Approve!"], [""], []):
        steps = [P.form_step("Review", f"{BASE}/Review", _form(), buttons), P.end()]
        assert P.check(_simple(steps)), buttons
    assert P.check(_simple([P.form_step("Review", f"{BASE}/Review", _form(), ["Approve", "Reject-it", "Ask 2"]), P.end()])) == []


def test_check_flags_a_bot_queue_timeout_outside_one_minute_to_24_hours():
    bot = P.bot("B", f"{BASE}/B", _interface())
    for a in bot["attributes"]:
        if a["name"] == "queueTimeout":
            a["value"]["string"] = "172800s"
    assert any("queue" in p.lower() for p in P.check(_simple([bot, P.end()])))


def test_check_flags_a_split_with_fewer_than_two_branches():
    assert any("2" in p and "branch" in p for p in P.check(_simple([P.split({"Only": [P.api("A", f"{BASE}/A", _interface())]}), P.end()])))


def test_check_flags_a_step_that_names_no_automation():
    api = P.api("A", f"{BASE}/A", _interface())
    for a in api["attributes"]:
        if a["name"] == "automation":
            a["value"]["automation"]["file"]["string"] = ""
    assert any("automation" in p for p in P.check(_simple([api, P.end()])))


def test_check_flags_an_if_without_an_else_or_with_the_else_not_last():
    iff = P.if_("a", "EQ", "b", [P.end()], [P.end()])
    iff["branches"] = []
    assert any("Else" in p for p in P.check(_simple([iff])))
    iff2 = P.if_("a", "EQ", "b", [P.end()], [P.end()], elifs=[("c", "EQ", "d", [P.end()])])
    iff2["branches"].reverse()
    assert any("Else" in p for p in P.check(_simple([iff2])))


def test_check_flags_a_start_with_no_request_title():
    proc = _simple()
    for a in proc["nodes"][0]["attributes"]:
        if a["name"] == "requestTitle":
            a["value"]["string"] = ""
    assert any("title" in p.lower() for p in P.check(proc))


def test_save_process_tells_the_control_room_the_truth_about_errors():
    """The editor saves hasErrors=true when its rules fail; we do the same instead of always claiming false."""
    saved = []

    class Client:
        def save_bot_content(self, file_id, content, target="api_task", has_errors=False):
            saved.append((file_id, target, has_errors)); return {}

    assert P.save_process(Client(), "1", _simple([P.end()])) == []
    problems = P.save_process(Client(), "2", _simple([P.end("ERROR")]))
    assert problems and saved == [("1", "process", False), ("2", "process", True)]


TEAM = {"team": ["Claude Test Team"]}


def _agent_interface():
    return [{"name": "sSupplier", "type": "STRING", "defaultValue": {"type": "STRING", "string": ""}, "input": True},
            {"name": "sAssessment", "type": "STRING", "defaultValue": {"type": "STRING", "string": ""}, "output": True}]


def _goto_process(target="Commit", before_commit_uses=None):
    """Review path loops into the commit step that the clean path owns: the commit step appears once."""
    commit = P.api("Commit", f"{BASE}/Commit", _interface(), {"sVendor": P.ref("ProcessRequest", "TextBox0", "input")})
    check_step = P.api("Check", f"{BASE}/Check", _interface(), {"sVendor": P.ref("ProcessRequest", "TextBox0", "input")})
    review = P.if_(P.ref("Check", "sResult"), "EQ", "REVIEW", [P.goto(target)], [commit, P.end()])
    return _simple([check_step, review])


def test_a_goto_names_the_step_it_continues_at():
    g = P.goto("Commit")
    assert (g["commandName"], g["packageName"], g["attributes"]) == ("Goto", "AutomationAnywhereWorkflowEvent",
                                                                       [{"name": "target", "value": {"type": "STRING", "string": "Commit"}}])
    assert "anchor" not in g


def test_a_goto_ends_its_path_so_the_branch_needs_no_end():
    assert P.check(_goto_process()) == []


def test_check_flags_a_goto_to_a_step_that_does_not_exist():
    assert any("Nowhere" in p for p in P.check(_goto_process("Nowhere")))


def test_check_flags_a_goto_to_the_start():
    assert any("start" in p for p in P.check(_goto_process(P.ROOT_ANCHOR)))


def _goto_into_shared_step(commit_reads):
    """The clean path runs Prep and then Commit; the review path jumps straight to Commit, so Prep never ran there."""
    uses_form = {"sVendor": P.ref("ProcessRequest", "TextBox0", "input")}
    prep = P.api("Prep", f"{BASE}/Prep", _interface(), uses_form)
    commit = P.api("Commit", f"{BASE}/Commit", _interface(), {"sVendor": commit_reads})
    check_step = P.api("Check", f"{BASE}/Check", _interface(), uses_form)
    top = P.if_(P.ref("Check", "sResult"), "EQ", "REVIEW", [P.goto("Commit")], [prep, commit, P.end()])
    return _simple([check_step, top])


def test_a_goto_into_a_step_that_reads_a_value_only_the_other_path_produced_is_a_warning_not_an_error():
    """Confirmed live: the editor accepts it and at run time the value from the step that never ran is an empty text, so a shared commit can read
    'corrected value, if any' that way. It is worth a warning (the value will be empty on the Go to path), not a failed check."""
    proc = _goto_into_shared_step(P.ref("Prep", "sResult"))
    assert P.check(proc) == []
    notes = P.warnings(proc)
    assert any("Commit" in n and "Prep" in n and "Go to" in n and "empty" in n for n in notes), notes


def test_the_shared_step_on_the_direct_path_may_read_what_only_the_review_path_before_the_goto_produced():
    """The natural way round: the clean path runs Commit inline, the review path asks a person and jumps to Commit, and Commit reads the person's
    correction. On the clean path that value is an empty text (agent run F built it this way and it ran), so it is a warning, not a failed check."""
    uses_form = {"sVendor": P.ref("ProcessRequest", "TextBox0", "input")}
    review = P.form_step("Review", f"{BASE}/Review", F.new_form("Review", [F.textbox("TextBox0", "Vendor"), F.textarea("TextArea0", "Comment")]), ["Approve"])
    commit = P.api("Commit", f"{BASE}/Commit", _interface(), {"sVendor": P.ref("Review", "TextArea0", "output")})
    check_step = P.api("Check", f"{BASE}/Check", _interface(), uses_form)
    top = P.if_(P.ref("Check", "sResult"), "EQ", "REVIEW", [review, P.goto("Commit")], [commit, P.end()])
    proc = _simple([check_step, top])
    assert P.check(proc) == []
    assert any("Commit" in n and "Review" in n and "empty" in n for n in P.warnings(proc))


def test_a_value_from_a_step_no_goto_path_ran_is_still_an_error():
    commit = P.api("Commit", f"{BASE}/Commit", _interface(), {"sVendor": P.ref("Review", "TextBox0", "output")})
    check_step = P.api("Check", f"{BASE}/Check", _interface(), {"sVendor": P.ref("ProcessRequest", "TextBox0", "input")})
    top = P.if_(P.ref("Check", "sResult"), "EQ", "REVIEW", [P.end()], [commit, P.end()])
    assert any("Review" in p for p in P.check(_simple([check_step, top])))


def test_a_goto_into_a_step_that_reads_only_what_both_paths_have_is_fine():
    uses_form = {"sVendor": P.ref("ProcessRequest", "TextBox0", "input")}
    prep = P.api("Prep", f"{BASE}/Prep", _interface(), uses_form)
    commit = P.api("Commit", f"{BASE}/Commit", _interface(), {"sVendor": P.ref("Check", "sResult")})
    check_step = P.api("Check", f"{BASE}/Check", _interface(), uses_form)
    top = P.if_(P.ref("Check", "sResult"), "EQ", "REVIEW", [P.goto("Commit")], [prep, commit, P.end()])
    proc = _simple([check_step, top])
    assert P.check(proc) == [] and P.warnings(proc) == []


def test_an_agent_step_matches_the_shape_the_editor_saves():
    a = P.agent_step("Assess", f"{BASE}/RiskAgent", _agent_interface(), {"sSupplier": "Acme"}, task_name="Assess the supplier", assign_to=TEAM)
    assert (a["commandName"], a["packageName"], a["anchor"]["string"]) == ("Agent", "AutomationAnywhereWorkflowTask", "Assess")
    attrs = {x["name"]: x["value"] for x in a["attributes"]}
    assert list(attrs) == ["automation", "taskName", "hideTask", "targetUsers"] or set(attrs) == {"automation", "taskName", "hideTask", "targetUsers"}
    assert attrs["taskName"]["string"] == "Assess the supplier"
    assert attrs["targetUsers"] == {"type": "USERGROUP", "userGroup": {"type": "TEAM", "names": ["Claude Test Team"]}}
    auto = attrs["automation"]["automation"]
    assert auto["file"]["string"] == "repository:///Automation%20Anywhere/Bots/Claude/Invoices/RiskAgent"
    assert [(v["name"], "input" in v, "output" in v) for v in auto["variables"]] == [("sSupplier", True, False), ("sAssessment", False, True)]
    assert auto["inputVariables"] == [{"key": "sSupplier", "value": {"type": "STRING", "string": "Acme"}}]


def test_an_agent_step_must_say_who_the_agent_task_is_assigned_to():
    """`$createdByUser$` (what a Form step accepts) is an invalid expression for an agent's task assignment in the editor."""
    with pytest.raises(ValueError, match="assign"):
        P.agent_step("A", "x/Agent", _agent_interface())


def test_an_agent_can_be_assigned_to_a_role_or_a_team():
    role = P.agent_step("A", "x/Agent", _agent_interface(), assign_to={"role": ["AAA_Agent"]})
    team = P.agent_step("A", "x/Agent", _agent_interface(), assign_to={"team": ["TeamJames"]})
    get = lambda n: next(a["value"] for a in n["attributes"] if a["name"] == "targetUsers")
    assert get(role) == {"type": "USERGROUP", "userGroup": {"type": "ROLE", "names": ["AAA_Agent"]}}
    assert get(team) == {"type": "USERGROUP", "userGroup": {"type": "TEAM", "names": ["TeamJames"]}}


def test_an_agents_output_can_feed_a_later_step():
    agent = P.agent_step("Assess", f"{BASE}/RiskAgent", _agent_interface(), {"sSupplier": P.ref("ProcessRequest", "TextBox0", "input")}, assign_to=TEAM)
    use = P.api("Use", f"{BASE}/Use", _interface(), {"sVendor": P.ref("Assess", "sAssessment")})
    assert P.check(_simple([agent, use, P.end()])) == []


def test_check_flags_an_agent_step_that_names_no_agent_or_no_assignee():
    agent = P.agent_step("Assess", f"{BASE}/RiskAgent", _agent_interface(), assign_to=TEAM)
    for a in agent["attributes"]:
        if a["name"] == "automation":
            a["value"]["automation"]["file"]["string"] = ""
    assert any("automation" in p for p in P.check(_simple([agent, P.end()])))
    agent = P.agent_step("Assess", f"{BASE}/RiskAgent", _agent_interface(), assign_to=TEAM)
    agent["attributes"] = [a for a in agent["attributes"] if a["name"] != "targetUsers"]
    assert any("assign" in p for p in P.check(_simple([agent, P.end()])))


@pytest.mark.parametrize("name", ["invoice_intake_exception_form", "employee_onboarding_split_form", "customer_refund_three_way", "process_form_split_join_bots", "supplier_onboarding_goto_agent"])
def test_every_process_that_ran_on_the_tenant_passes_check(name):
    """These ran to SUCCESS on the tenant (every branch of each was exercised), so `check` must not flag them."""
    assert P.check(json.load(open(os.path.join(FIX, name + ".json")))) == []


def test_steps_are_named_after_their_anchor_unless_given_a_task_name():
    """A blank task name shows as an unnamed step in the request."""
    form = F.new_form("Review", [F.textbox("TextBox0", "Vendor")])
    steps = [P.api("A", f"{BASE}/A", _interface()), P.bot("B", f"{BASE}/B", _interface()),
             P.form_step("C", f"{BASE}/C", form, ["Ok"]), P.agent_step("D", f"{BASE}/D", _agent_interface(), assign_to=TEAM), P.api("E", f"{BASE}/E", _interface(), task_name="Named")]
    names = [next(a["value"]["string"] for a in s["attributes"] if a["name"] == "taskName") for s in steps]
    assert names == ["A", "B", "C", "D", "Named"]


def test_a_saved_process_splits_back_into_its_start_and_steps_and_rebuilds_the_same():
    proc = _goto_process()
    root, steps = P.parts(proc)
    assert root["commandName"] == "Root" and [s["commandName"] for s in steps] == ["Api", "If"]
    again = P.build(root, steps)
    assert P.check(again) == [] and [n["commandName"] for n in again["nodes"]] == [n["commandName"] for n in proc["nodes"]]


def test_find_step_and_clone_step_make_a_changed_copy_of_an_existing_step():
    proc = _goto_process()
    original = P.find_step(proc, "Commit")
    assert original["commandName"] == "Api"
    twin = P.clone_step(original, "CommitTwin", inputs={"sVendor": "Acme"}, task_name="Write it again")
    assert twin["anchor"]["string"] == "CommitTwin" and twin["uid"] != original["uid"]
    auto = next(a["value"]["automation"] for a in twin["attributes"] if a["name"] == "automation")
    assert auto["inputVariables"] == [{"key": "sVendor", "value": {"type": "STRING", "string": "Acme"}}]
    assert next(a["value"]["string"] for a in twin["attributes"] if a["name"] == "taskName") == "Write it again"
    assert next(a["value"]["string"] for a in P.find_step(proc, "Commit")["attributes"] if a["name"] == "taskName") == "Commit"   # the original is untouched
    with pytest.raises(KeyError):
        P.find_step(proc, "Nope")


# ---------------------------------------------------------------- Boolean conditions (shape read back from an If the editor accepted)
def _cond(node):
    return next(a for a in node["attributes"] if a["name"] == "conditional")


def test_if_with_a_python_bool_target_builds_a_boolean_condition():
    n = P.if_(P.ref("GetNextAlert", "bSuccess"), "EQ", True, [P.end()], [P.end("FAIL")])
    c = _cond(n)
    assert c["value"] == {"type": "CONDITIONAL", "conditionalName": "Boolean", "packageName": "AutomationAnywhereWorkflowLogic"}
    parts = {a["name"]: a["value"] for a in c["attributes"]}
    assert parts["source"] == {"type": "BOOLEAN", "expression": "$&GetNextAlert{output}{bSuccess}$"}
    assert parts["operator"] == {"type": "STRING", "string": "EQ"}
    assert parts["target"] == {"type": "BOOLEAN", "boolean": True}
    assert "caseSensitive" not in parts


def test_boolean_condition_rejects_other_operators_and_plain_text_sources():
    import pytest
    with pytest.raises(ValueError):
        P.if_(P.ref("A", "bOk"), "GT", True, [P.end()], [P.end()])
    with pytest.raises(ValueError):
        P.if_("bOk", "EQ", True, [P.end()], [P.end()])


def test_a_process_with_a_boolean_if_passes_check():
    proc = _simple([P.api("Validate", f"{BASE}/Validate", _interface()),
                    P.if_(P.ref("Validate", "sResult"), "EQ", False, [P.end("FAIL")], [P.end()])])
    assert P.check(proc) == []


def test_warnings_flag_a_text_compare_of_a_reference_with_true():
    text = _simple([P.api("Validate", f"{BASE}/Validate", _interface()),
                    P.if_(P.ref("Validate", "sResult"), "EQ", "true", [P.end("FAIL")], [P.end()])])
    assert any("Boolean condition" in w for w in P.warnings(text))
    boolean = _simple([P.api("Validate", f"{BASE}/Validate", _interface()),
                       P.if_(P.ref("Validate", "sResult"), "EQ", True, [P.end("FAIL")], [P.end()])])
    assert not any("Boolean condition" in w for w in P.warnings(boolean))

def _file_task():
    return [{"name": "fFile", "type": "FILE", "input": True}, {"name": "sPath", "type": "STRING", "input": True},
            {"name": "sOut", "type": "STRING", "output": True}]


def test_check_flags_a_start_form_field_passed_into_an_api_tasks_file_input():
    """Verified live 2026-11-05: the task fails with "Path can't be not be null" while the request still ends SUCCESS."""
    bad = _simple([P.api("Echo", f"{BASE}/Echo", _file_task(), {"fFile": P.ref("ProcessRequest", "TextBox0", "input")}), P.end()])
    assert any("FILE input 'fFile'" in p and "make the input a STRING" in p for p in P.check(bad))
    good = _simple([P.api("Echo", f"{BASE}/Echo", _file_task(), {"sPath": P.ref("ProcessRequest", "TextBox0", "input")}), P.end()])
    assert P.check(good) == []


def test_check_flags_a_string_output_passed_into_a_file_input_but_not_a_file_output():
    first = P.api("Make", f"{BASE}/Make", [{"name": "sPath", "type": "STRING", "output": True}, {"name": "fOut", "type": "FILE", "output": True}])
    bad = _simple([first, P.api("Echo", f"{BASE}/Echo", _file_task(), {"fFile": P.ref("Make", "sPath")}), P.end()])
    assert any("FILE input" in p for p in P.check(bad))
    untested = _simple([first, P.api("Echo", f"{BASE}/Echo", _file_task(), {"fFile": P.ref("Make", "fOut")}), P.end()])
    assert not any("FILE input" in p for p in P.check(untested))
