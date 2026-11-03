"""explain.py turns the saved code of a Process and everything it calls into a plain evidence pack, so a design document can be written from the code alone."""
from scripts import explain as E
from scripts import forms as F
from scripts import process_builder as P

BASE = "Automation Anywhere/Bots/Claude/Invoices"
IFACE = [{"name": "sVendor", "type": "STRING", "input": True, "description": "Supplier"},
         {"name": "sResult", "type": "STRING", "output": True, "description": "MATCHED or EXCEPTION"}]


def _process():
    start = F.new_form("Invoice", [F.textbox("TextBox0", "Vendor", mandatory=True)])
    review = F.new_form("Review", [F.textbox("TextBox0", "Vendor", read_only=True), F.textarea("TextArea1", "Comment")])
    steps = [P.api("Validate", f"{BASE}/Validate", IFACE, {"sVendor": P.ref("ProcessRequest", "TextBox0", "input")}, task_name="Check the invoice"),
             P.if_(P.ref("Validate", "sResult"), "EQ", "EXCEPTION", [
                 P.form_step("Review", f"{BASE}/Review", review, ["Approve", "Reject"], {"TextBox0": P.ref("ProcessRequest", "TextBox0", "input")}, task_name="Decide"),
                 P.if_(P.button("Review"), "EQ", "Approve", [P.end()], [P.end("FAIL")], label="Approved?")],
                 [P.split({"Left": [P.api("L", f"{BASE}/L", IFACE, {})], "Right": [P.bot("R", f"{BASE}/R", IFACE, {})]}), P.end()], label="Exception?")]
    return P.build(P.root("Invoice intake", f"{BASE}/Start", start), steps), start, review


def test_a_reference_reads_as_words():
    labels = {"ProcessRequest": {"TextBox0": "Vendor"}}
    assert E.say_ref("$&Validate{output}{sResult}$", labels) == "Validate's output sResult"
    assert E.say_ref("$&ProcessRequest{input}{TextBox0}$", labels) == "the start form's Vendor field (TextBox0)"
    assert E.say_ref("$&Review{meta}{status}$", labels) == "the button pressed on Review"
    assert E.say_ref("plain", labels) == "'plain'"
    assert "Review's output TextArea1" in E.say_ref("Because $&Review{output}{TextArea1}$ said so", labels)


def test_the_process_outline_names_every_step_decision_form_and_branch():
    proc, start, review = _process()
    text = "\n".join(E.process_outline(proc, {f"{BASE}/Start": start, f"{BASE}/Review": review}))
    for needle in ("Start: a request opened by the form", "Vendor", "API Task step Validate", "Check the invoice", "If Validate's output sResult equals 'EXCEPTION'",
                   "Form step Review", "Approve", "Reject", "the button pressed on Review equals 'Approve'", "Else", "In parallel", "Left", "Right",
                   "TaskBot step R", "End (FAIL)"):
        assert needle in text, needle


def test_the_bot_outline_keeps_comments_assignments_and_conditions():
    bot = {"nodes": [{"commandName": "step", "packageName": "Step", "attributes": [{"name": "title", "value": {"type": "STRING", "string": "Match"}}], "children": [
        {"commandName": "Comment", "packageName": "Comment", "attributes": [{"name": "comment", "value": {"type": "STRING", "string": "Mock data"}}]},
        {"commandName": "assign", "packageName": "String", "attributes": [{"name": "source", "value": {"type": "STRING", "string": "EXCEPTION"}}],
         "returnTo": {"type": "VARIABLE", "string": "sResult"}}]}], "variables": []}
    text = "\n".join(E.bot_outline(bot))
    assert "Match" in text and "Mock data" in text and "EXCEPTION" in text and "sResult" in text


def test_gather_collects_the_process_and_every_asset_it_calls_once():
    proc, start, review = _process()
    files = {"Automation Anywhere\\Bots\\Claude\\Invoices\\" + n: (n, c) for n, c in
             (("Start", start), ("Review", review), ("Validate", {"nodes": [], "variables": IFACE}), ("L", {"nodes": [], "variables": IFACE}), ("R", {"nodes": [], "variables": IFACE}))}

    class Client:
        def find_file_by_path(self, path, workspace=None):
            name, _ = files[path]; return {"id": name, "name": name, "path": path, "type": "t", "description": "d " + name}

        def get_bot_content(self, file_id):
            return next(c for n, c in files.values() if n == file_id)

    pack = E.gather(Client(), {"id": "p", "name": "Invoice", "path": "x", "type": "application/vnd.aa.workflow", "description": ""}, proc)
    assert sorted(pack["assets"]) == sorted(files) and pack["assets"]["Automation Anywhere\\Bots\\Claude\\Invoices\\Validate"]["description"] == "d Validate"


def test_a_bot_decision_shows_its_condition_not_just_that_one_exists():
    cond = {"name": "condition", "value": {"type": "CONDITIONAL", "conditionalName": "stringVariable", "packageName": "String"},
            "attributes": [{"name": "variable", "value": {"type": "STRING", "expression": "$sPoNumber$"}},
                           {"name": "operator", "value": {"type": "STRING", "string": "EQ"}},
                           {"name": "value", "value": {"type": "STRING", "string": "none"}}]}
    bot = {"nodes": [{"commandName": "if", "packageName": "If", "attributes": [cond], "children": [
        {"commandName": "assign", "packageName": "String", "attributes": [], "returnTo": {"type": "VARIABLE", "string": "sReason"}}]}]}
    text = "\n".join(E.bot_outline(bot))
    assert "$sPoNumber$" in text and "EQ" in text and "none" in text
    assert "empty" in text   # an assignment with no source sets the variable to nothing


def test_the_outline_states_what_the_pack_must_support_a_document_claim_about():
    """Case sensitivity of a decision, which button is primary, and where a TaskBot runs are things a design document states, so the outline must carry them."""
    proc, start, review = _process()
    text = "\n".join(E.process_outline(proc, {f"{BASE}/Start": start, f"{BASE}/Review": review}))
    assert "case sensitive" in text and "Approve (PRIMARY)" in text and "Reject (SECONDARY)" in text and "runs on a device (REMOTE)" in text


AGENT_IFACE = [{"name": "sSupplier", "type": "STRING", "input": True, "description": "Supplier"},
               {"name": "sAssessment", "type": "STRING", "output": True, "description": "Three lines"}]


def _agent_process():
    start = F.new_form("Supplier", [F.textbox("TextBox0", "Supplier name")])
    steps = [P.agent_step("Assess", f"{BASE}/RiskAgent", AGENT_IFACE, {"sSupplier": P.ref("ProcessRequest", "TextBox0", "input")},
                          task_name="Assess the risk", assign_to={"team": ["Risk Team"]}),
             P.if_(P.ref("Assess", "sAssessment"), "EQ", "OK", [P.goto("Commit")], [P.api("Commit", f"{BASE}/Commit", IFACE, {}), P.end()], label="Fine?")]
    return P.build(P.root("Supplier", f"{BASE}/Start", start), steps), start


def test_the_outline_describes_an_agent_step_and_a_go_to():
    proc, start = _agent_process()
    text = "\n".join(E.process_outline(proc, {f"{BASE}/Start": start}))
    for needle in ("AI Agent step Assess (Assess the risk)", "RiskAgent", "team Risk Team", "sSupplier = the start form's Supplier name field",
                   "Go to Commit: the process continues at that step"):
        assert needle in text, needle


def _agent_content():
    tool = {"toolType": "USER_TOOL", "node": {"commandName": "Api", "attributes": [
        {"name": "automation", "value": {"type": "AUTOMATION", "automation": {"annotation": {"string": "Screens a name."}, "variables": [],
                                                                               "file": {"string": "repository:///Automation%20Anywhere/Bots/Claude/Invoices/Tools/Screen"}}}},
        {"name": "taskName", "value": {"string": "Screening the supplier"}}]}}
    return {"properties": [{"name": "USER_GOAL", "value": {"string": "Assess suppliers."}}],
            "variables": [{"name": "sSupplier", "description": "Supplier", "input": True, "output": False, "type": "STRING"},
                          {"name": "sAssessment", "description": "Three lines", "input": False, "output": True, "type": "STRING"}],
            "prompts": [{"type": "SYSTEM_PROMPT", "attributes": [{"name": "ROLE", "value": {"string": "You are an analyst."}}]},
                        {"type": "SYSTEM_PROMPT", "attributes": [{"name": "GOAL", "value": {"string": "Screen it."}}]},
                        {"type": "SYSTEM_PROMPT", "attributes": [{"name": "ACTION_PLAN", "value": {"string": "# Process\n1. Run [Screen]."}}]}],
            "tools": [tool, {"toolType": "HITL_TOOL", "node": {"commandName": "HITL", "attributes": []}}],
            "modelConnection": {"name": "AIAE - Agents", "vendor": "OpenAI", "modelName": "gpt-4.1"}}


def test_an_agent_is_explained_from_its_goal_prompt_variables_and_tools_and_its_tools_are_gathered():
    proc, start = _agent_process()
    files = {"Automation Anywhere\\Bots\\Claude\\Invoices\\" + n: (n, c) for n, c in
             (("Start", start), ("RiskAgent", _agent_content()), ("Commit", {"nodes": [], "variables": IFACE}))}
    files["Automation Anywhere\\Bots\\Claude\\Invoices\\Tools\\Screen"] = ("Screen", {"nodes": [], "variables": IFACE})

    class Client:
        def find_file_by_path(self, path, workspace=None):
            name, _ = files[path]; return {"id": name, "name": name, "path": path, "type": "t", "description": "d " + name}

        def get_bot_content(self, file_id):
            return next(c for n, c in files.values() if n == file_id)

    pack = E.gather(Client(), {"id": "p", "name": "Supplier", "path": "x", "type": "application/vnd.aa.workflow", "description": ""}, proc)
    agent = pack["assets"]["Automation Anywhere\\Bots\\Claude\\Invoices\\RiskAgent"]
    assert agent["kind"] == "agent"
    assert "Automation Anywhere\\Bots\\Claude\\Invoices\\Tools\\Screen" in pack["assets"], "an agent's tools are part of what the process runs"
    text = E.render(pack)
    for needle in ("Goal: Assess suppliers.", "You are an analyst.", "Screen it.", "# Process", "Run [Screen].", "output sAssessment", "AIAE - Agents",
                   "Screens a name.", "Screening the supplier", "Human in the loop"):
        assert needle in text, needle


def test_each_asset_is_labelled_by_what_it_really_is():
    proc, start = _agent_process()
    types = {"Start": ("Start", start, "application/vnd.aa.form"), "RiskAgent": ("RiskAgent", _agent_content(), "application/vnd.aa.aiagent"),
             "Commit": ("Commit", {"nodes": [], "variables": IFACE}, "application/vnd.aa.headlessbot"), "Screen": ("Screen", {"nodes": [], "variables": IFACE}, "application/vnd.aa.taskbot")}
    files = {"Automation Anywhere\\Bots\\Claude\\Invoices\\" + k: v for k, v in types.items()}
    files["Automation Anywhere\\Bots\\Claude\\Invoices\\Tools\\Screen"] = types["Screen"]

    class Client:
        def find_file_by_path(self, path, workspace=None):
            name, _, kind = files[path]; return {"id": name, "name": name, "path": path, "type": kind, "description": ""}

        def get_bot_content(self, file_id):
            return next(c for n, c, _ in files.values() if n == file_id)

    text = E.render(E.gather(Client(), {"id": "p", "name": "S", "path": "x", "type": "t", "description": ""}, proc))
    for needle in ("Asset: Commit  (API Task,", "Asset: Screen  (TaskBot,", "Asset: RiskAgent  (AI Agent,", "Asset: Start  (form,"):
        assert needle in text, needle


def _pack_for_observations():
    start = F.new_form("Supplier", [F.textbox("TextBox0", "Name"), F.textbox("TextBox1", "Unused field")])
    review = F.new_form("Review", [F.textbox("TextBox0", "Name", read_only=True)])
    bot_iface = [{"name": "sName", "type": "STRING", "input": True, "description": "n"}, {"name": "sSpare", "type": "STRING", "input": True, "description": "s"},
                 {"name": "sResult", "type": "STRING", "output": True, "description": "r"}, {"name": "sUnread", "type": "STRING", "output": True, "description": "u"},
                 {"name": "bSuccess", "type": "BOOLEAN", "output": True, "description": "ok"}]
    steps = [P.api("Check", f"{BASE}/Check", bot_iface, {"sName": P.ref("ProcessRequest", "TextBox0", "input"), "sSpare": "x"}),
             P.form_step("Review", f"{BASE}/Review", review, ["Ok"], {"TextBox0": P.ref("Check", "sResult")}),
             P.agent_step("Assess", f"{BASE}/Agent", AGENT_IFACE, {}, assign_to={"team": ["T"]}), P.end()]
    proc = P.build(P.root("S", f"{BASE}/Start", start), steps)
    check_bot = {"nodes": [{"commandName": "assign", "packageName": "String", "attributes": [{"name": "source", "value": {"type": "STRING", "expression": "$sName$"}}],
                            "returnTo": {"type": "VARIABLE", "string": "sResult"}}], "variables": bot_iface}
    agent = _agent_content()
    assets = {f"{BASE}/Check".replace("/", "\\"): {"id": 1, "name": "Check", "kind": "bot", "label": "API Task", "description": "", "content": check_bot},
              f"{BASE}/Agent".replace("/", "\\"): {"id": 2, "name": "Agent", "kind": "agent", "label": "AI Agent", "description": "", "content": agent}}
    return {"process": {"name": "S", "id": 0, "path": "x"}, "flow": [], "assets": assets}, proc


def test_the_pack_lists_the_observations_it_can_compute_from_the_code():
    pack, proc = _pack_for_observations()
    notes = "\n".join(E.observations(pack, proc))
    for needle in ("TextBox1", "never passed to any step",              # a start-form field nothing uses
                   "sSpare", "never read inside",                       # a bot input its steps never read
                   "sUnread", "never used by the process",              # a bot output no later step reads
                   "bSuccess", "No step reads",                         # failures are not handled
                   "CREATOR", "Review",                                 # a form that goes to the person who started the request
                   "human in the loop", "Agent"):                       # an agent that has a human tool
        assert needle in notes, (needle, notes)
    assert "sResult" not in notes.replace("sResult)", "")            # sResult is read, so it is not reported


def test_the_rendered_pack_ends_with_the_observations_block_and_nothing_is_invented_for_a_clean_process():
    pack, proc = _pack_for_observations()
    pack["observations"] = E.observations(pack, proc)
    assert "## Possible observations" in E.render(pack)
    assert E.observations({"process": {"name": "S"}, "flow": [], "assets": {}}, {"nodes": []}) == []


def test_observations_put_the_serious_ones_first_and_group_the_repetitive_ones():
    pack, proc = _pack_for_observations()
    notes = E.observations(pack, proc)
    serious = [i for i, n in enumerate(notes) if n.startswith(("No step reads bSuccess", "No End has the status FAIL", "Form step"))]
    minor = [i for i, n in enumerate(notes) if "is never" in n and not n.startswith("Form step")]
    assert serious and minor and max(serious) < min(minor), notes


def test_one_output_unused_by_several_steps_is_one_line_and_inputs_are_one_line_per_asset():
    start = F.new_form("S", [F.textbox("TextBox0", "Name")])
    iface = [{"name": "sName", "type": "STRING", "input": True, "description": "n"}, {"name": "sA", "type": "STRING", "input": True, "description": "a"},
             {"name": "sB", "type": "STRING", "input": True, "description": "b"}, {"name": "sMessage", "type": "STRING", "output": True, "description": "m"}]
    steps = [P.api("One", f"{BASE}/Bot", iface, {"sName": P.ref("ProcessRequest", "TextBox0", "input")}), P.api("Two", f"{BASE}/Bot", iface, {"sName": "x"}), P.end()]
    proc = P.build(P.root("S", f"{BASE}/Start", start), steps)
    bot = {"nodes": [{"commandName": "assign", "packageName": "String", "attributes": [{"name": "source", "value": {"type": "STRING", "expression": "$sName$"}}]}], "variables": iface}
    pack = {"process": {"name": "S", "id": 0, "path": "x"}, "flow": [], "assets": {"Bot": {"id": 1, "name": "Bot", "kind": "bot", "label": "API Task", "description": "", "content": bot}}}
    notes = E.observations(pack, proc)
    assert sum("sMessage" in n for n in notes) == 1 and "One, Two" in [n for n in notes if "sMessage" in n][0]
    assert sum("sA" in n for n in notes) == 1 and "sA, sB" in [n for n in notes if "sA" in n][0]


def test_observations_flag_mock_assets_other_folders_and_operating_system_specific_assets():
    pack, proc = _pack_for_observations()
    pack["process"] = {"name": "S", "id": 0, "path": "Automation Anywhere\\Bots\\Claude\\Refunds\\S"}
    check = pack["assets"]["Automation Anywhere\\Bots\\Claude\\Invoices\\Check".replace("Invoices", "Invoices")] if False else None
    pack["assets"] = {"Automation Anywhere\\Bots\\Claude\\Other\\Dependencies\\Archive": {
        "id": 3, "name": "Archive", "kind": "bot", "label": "TaskBot", "description": "macOS: appends a line to a log",
        "content": {"nodes": [{"commandName": "Comment", "packageName": "Comment", "attributes": [{"name": "comment", "value": {"type": "STRING", "string": "Mock data: stands in"}}]}], "variables": []}}}
    text = "\n".join(E.observations(pack, proc))
    assert "Archive" in text and "another folder" in text and "macOS" in text and "mock data" in text.lower()


def test_the_pack_header_shows_version_status_and_last_modified_when_known():
    pack, proc = _pack_for_observations()
    pack["process"].update({"version": "2", "botStatus": "NEW", "lastModified": "2026-11-01T23:18:29Z"})
    head = E.render(pack).split("## Process flow")[0]
    assert "Version 2" in head and "NEW" in head and "2026-11-01" in head


def test_a_go_to_says_where_its_target_sits():
    proc, start = _agent_process()
    line = next(x for x in E.process_outline(proc, {f"{BASE}/Start": start}) if "Go to Commit" in x)
    assert "Else branch" in line and "Assess's output sAssessment equals 'OK'" in line, line


def test_a_go_to_into_a_step_on_the_main_path_says_so():
    steps = [P.if_(P.ref("ProcessRequest", "TextBox0", "input"), "EQ", "x", [P.goto("Commit")], [P.end("FAIL")]), P.api("Commit", f"{BASE}/Commit", IFACE, {}), P.end()]
    start = F.new_form("S", [F.textbox("TextBox0", "T")])
    proc = P.build(P.root("S", f"{BASE}/Start", start), steps)
    assert "main path" in next(x for x in E.process_outline(proc, {f"{BASE}/Start": start}) if "Go to Commit" in x)


def test_an_agent_tool_lists_the_inputs_the_agent_must_supply_and_the_outputs_it_gets_back():
    content = _agent_content()
    auto = content["tools"][0]["node"]["attributes"][0]["value"]["automation"]
    auto["variables"] = [{"name": "sSupplier", "type": "STRING", "input": True, "description": "x"}, {"name": "sMatch", "type": "STRING", "output": True, "description": "y"}]
    auto["inputVariables"] = [{"key": "sSupplier", "value": {"type": "STRING", "string": "Supplier name to screen."}}]
    auto["outputAnnotations"] = [{"key": "sMatch", "value": {"type": "STRING", "string": "NONE or POSSIBLE."}}]
    text = "\n".join(E.agent_outline(content))
    assert "inputs it supplies: sSupplier (Supplier name to screen.)" in text and "returns: sMatch (NONE or POSSIBLE.)" in text, text


def test_the_model_connection_is_given_by_its_exact_name_apart_from_vendor_and_model():
    text = "\n".join(E.agent_outline(_agent_content()))
    assert "Model connection name: AIAE - Agents" in text and "vendor OpenAI" in text and "model gpt-4.1" in text


def test_a_human_in_the_loop_tool_against_a_prompt_that_says_never_to_ask_a_person_is_a_serious_observation():
    pack, proc = _pack_for_observations()
    agent = next(a for a in pack["assets"].values() if a["kind"] == "agent")
    agent["content"]["prompts"][2]["attributes"][0]["value"]["string"] = "# Guidelines\n- Do not ask a human for help."
    notes = E.observations(pack, proc)
    contradiction = [i for i, n in enumerate(notes) if "contradict" in n and "Agent" in n]
    assert contradiction and contradiction[0] < len(notes) - 2
