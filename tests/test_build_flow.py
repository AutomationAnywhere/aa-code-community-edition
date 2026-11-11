"""scripts/build_flow.py and the single-worker Process (process_builder.worker_process): the one path every build takes.

A fake Control Room records every call, so the tests can say exactly what a build did and, as importantly, did not do.
The same flow was run against a real Control Room on 2026-11-10 (an API Task and its Process, success and failure path)."""

from __future__ import annotations
import copy

import pytest

from scripts import build_flow as F, process_builder as pb
from scripts.aa_client import AAClient, PathNotFoundError
from tests.test_preflight import CAT, GOOD_DESCRIPTION, bot, good_nodes, rest_get
from scripts.aa_node_helpers import step

FOLDER = "Bots\\Claude\\Demo\\Dependencies"


class FakeControlRoom:
    """Just enough of AAClient for the build flow. `outputs` is what a run of the worker returns."""

    def __init__(self, outputs=None, request_status="SUCCESS", refuse_process=False):
        self.calls, self.files, self.contents, self.folders = [], {}, {}, {}
        self.outputs = outputs if outputs is not None else {"bSuccess": True, "sErrorMessage": "", "sTier": "HIGH"}
        self.request_status, self.refuse_process, self._next = request_status, refuse_process, 100
        self.tag_inputs = AAClient.tag_inputs

    def _id(self):
        self._next += 1
        return str(self._next)

    def find_file_by_path(self, path, workspace=None):
        self.calls.append(("find", path, workspace))
        if path not in self.files:
            raise PathNotFoundError(path)
        return self.files[path]

    def ensure_folder(self, path, workspace="private"):
        self.calls.append(("ensure_folder", path, workspace))
        return self.folders.setdefault(path, self._id())

    def create_bot(self, name, description, parent_folder_id, target):
        if target == "process" and self.refuse_process:
            error = RuntimeError("403 Forbidden: you do not have permission to create a process")
            error.response = type("R", (), {"status_code": 403})()
            raise error
        folder = next(p for p, i in self.folders.items() if i == parent_folder_id)
        file_id = self._id()
        self.files[f"{folder}\\{name}"] = {"id": file_id, "name": name, "path": f"Automation Anywhere\\{folder}\\{name}", "description": description, "target": target}
        self.calls.append(("create", name, target, description))
        return file_id

    def save_bot_content(self, file_id, content, target="api_task", has_errors=False, preflight="errors"):
        self.calls.append(("save", str(file_id), target, has_errors, preflight))
        self.contents[str(file_id)] = copy.deepcopy(content)
        return {"hasErrors": has_errors}

    def update_file_info(self, file_id, name=None, description=None, parent_folder_id=None):
        self.calls.append(("update_info", str(file_id), description))

    def get_file_info(self, file_id):
        return next(f for f in self.files.values() if f["id"] == str(file_id))

    def get_bot_content(self, file_id):
        return self.contents[str(file_id)]

    def run_cases(self, file_id, cases, timeout=180):
        self.calls.append(("run_cases", str(file_id), [c["name"] for c in cases]))
        out = []
        for c in cases:
            problem = c["check"](self.outputs) if c.get("check") else None
            out.append({"name": c["name"], "passed": not problem, "outputs": self.outputs, "problem": str(problem) if problem else ""})
        return out

    def run_on_device_and_capture_output(self, file_id, run_as_user_id, bot_input=None):
        self.calls.append(("run_on_device", str(file_id), str(run_as_user_id), bot_input))
        return self.outputs

    def publish_private_process(self, file_id):
        self.calls.append(("publish", str(file_id)))
        return 555

    def start_request(self, process_id, inputs=None, team_id=None):
        self.calls.append(("start_request", process_id, inputs))
        return "77-1"

    def get_request(self, ref):
        return {"ref": ref, "status": self.request_status, "steps": [{"name": "Run", "type": "API_TASK", "stepSubState": "BOT_SUCCESS"}]}

    def step_outputs(self, ref, file_id):
        return [{"id": "9", "status": "COMPLETED", "outputs": {k: str(v).lower() if isinstance(v, bool) else v for k, v in self.outputs.items()}}]

    def did(self, kind):
        return [c for c in self.calls if c[0] == kind]


def good():
    return bot(good_nodes())


def bad():
    return bot([good_nodes()[0], step("Look the supplier up", rest_get())])          # a call outside any Try: a practice finding


CASES = [{"name": "high risk", "inputs": {"sCountry": "Freedonia"}, "check": lambda o: None if o["sTier"] == "HIGH" else o}]


@pytest.fixture(autouse=True)
def no_real_entitlements(monkeypatch, tmp_path):
    """build_solution records what it learned about Process access; keep that away from the real ~/.aa-code-ce."""
    recorded = []
    from scripts import entitlements
    monkeypatch.setattr(entitlements, "record_smoke", lambda cap, ok, detail="", path=None: recorded.append((cap, ok, detail)))
    return recorded


# ---------------------------------------------------------------- build_automation

def test_a_good_worker_is_created_saved_run_and_reported():
    cr = FakeControlRoom()
    r = F.build_automation(cr, "RateSupplier", GOOD_DESCRIPTION, good(), "api_task", FOLDER, cases=CASES, catalog=CAT)
    assert r["status"] == "passed" and r["created"] is True and r["file_id"] and r["path"] == FOLDER + "\\RateSupplier"
    assert [c[0] for c in cr.calls] == ["find", "ensure_folder", "create", "save", "run_cases"]
    assert cr.did("create")[0][1:] == ("RateSupplier", "api_task", GOOD_DESCRIPTION)
    assert cr.did("save")[0][4] == "off"                                   # already checked, with the stricter rules
    assert "1 of 1 cases passed" in r["summary"] and "PASS high risk" in r["summary"] and "'sTier': 'HIGH'" in r["summary"]


def test_a_blocked_build_touches_nothing():
    cr = FakeControlRoom()
    r = F.build_automation(cr, "RateSupplier", GOOD_DESCRIPTION, bad(), "api_task", FOLDER, cases=CASES, catalog=CAT)
    assert r["status"] == "blocked" and r["file_id"] is None and cr.calls == []
    assert "NOT built" in r["summary"] and "error_handling" in r["summary"] and r["preflight"]["ok"] is False


def test_a_waiver_lets_the_build_through_and_is_reported():
    cr = FakeControlRoom()
    reason = "A read-only lookup; the calling Process decides what a failure means."
    r = F.build_automation(cr, "RateSupplier", GOOD_DESCRIPTION, bad(), "api_task", FOLDER, cases=CASES, catalog=CAT,
                           waive={"error_handling": reason, "failure_path": reason})
    assert r["status"] == "passed" and f"waived error_handling: {reason}" in r["summary"]
    assert r["preflight"]["waived"] == {"error_handling": reason, "failure_path": reason}


def test_an_existing_worker_is_updated_not_created_twice():
    cr = FakeControlRoom()
    first = F.build_automation(cr, "RateSupplier", GOOD_DESCRIPTION, good(), "api_task", FOLDER, cases=CASES, catalog=CAT)
    second = F.build_automation(cr, "RateSupplier", GOOD_DESCRIPTION + " v2", good(), "api_task", FOLDER, cases=CASES, catalog=CAT)
    assert second["file_id"] == first["file_id"] and second["created"] is False and len(cr.did("create")) == 1 and len(cr.did("save")) == 2
    assert cr.did("update_info")[0][2] == GOOD_DESCRIPTION + " v2" and "updated" in second["summary"]


def test_a_failing_case_is_reported_as_failed_with_what_came_back():
    cr = FakeControlRoom(outputs={"bSuccess": True, "sErrorMessage": "", "sTier": "LOW"})
    r = F.build_automation(cr, "RateSupplier", GOOD_DESCRIPTION, good(), "api_task", FOLDER, cases=CASES, catalog=CAT)
    assert r["status"] == "failed" and r["cases"][0]["passed"] is False and "FAIL high risk" in r["summary"] and "0 of 1 cases passed" in r["summary"]


def test_no_cases_means_saved_and_said_to_be_not_run():
    r = F.build_automation(FakeControlRoom(), "RateSupplier", GOOD_DESCRIPTION, good(), "api_task", FOLDER, catalog=CAT)
    assert r["status"] == "saved_not_run" and "NOT run: no test cases" in r["summary"]


def test_a_taskbot_runs_only_on_a_device_the_caller_names():
    content = bot(good_nodes())
    cr = FakeControlRoom()
    r = F.build_automation(cr, "RateSupplier", GOOD_DESCRIPTION, content, "taskbot_windows", FOLDER, cases=CASES, catalog=CAT)
    assert r["status"] == "saved_not_run" and "run-as user id" in r["summary"] and cr.did("run_on_device") == []
    r = F.build_automation(cr, "RateSupplier", GOOD_DESCRIPTION, content, "taskbot_windows", FOLDER, cases=CASES, catalog=CAT, run_as_user_id=42)
    assert r["status"] == "passed" and cr.did("run_on_device")[0][2:] == ("42", {"sCountry": {"type": "STRING", "string": "Freedonia"}})


def test_a_device_run_that_raises_is_a_failed_case_not_a_crash():
    cr = FakeControlRoom()
    cr.run_on_device_and_capture_output = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("device offline"))
    r = F.build_automation(cr, "RateSupplier", GOOD_DESCRIPTION, good(), "taskbot_macos", FOLDER, cases=CASES, catalog=CAT, run_as_user_id=42)
    assert r["status"] == "failed" and "device offline" in r["cases"][0]["problem"]


def test_only_bot_targets_are_accepted():
    with pytest.raises(ValueError):
        F.build_automation(FakeControlRoom(), "X", GOOD_DESCRIPTION, good(), "process", FOLDER, catalog=CAT)


# ---------------------------------------------------------------- the single-worker Process

INTERFACE = good()["variables"]
WORKER_PATH = "Automation Anywhere\\Bots\\Claude\\Demo\\Dependencies\\RateSupplier"


def test_start_form_has_one_box_per_input_named_as_the_editor_names_them():
    form, field_of = pb.start_form_for(INTERFACE, "Rate a supplier")
    assert field_of == {"sCountry": "TextBox0"}
    box = form["form"]["rows"][0]["columns"][0]
    assert box["id"] == "TextBox0" and box["label"] == "sCountry" and box["hintText"].startswith("Country the supplier")
    assert form["form"]["properties"]["title"] == "Rate a supplier"


def test_start_form_for_a_worker_with_no_inputs_still_has_something_to_show():
    form, field_of = pb.start_form_for([v for v in INTERFACE if not v.get("input")], "Nightly sync")
    assert field_of == {} and form["form"]["rows"][0]["columns"][0]["type"] == "Label"


def _process(kind="api_task", interface=INTERFACE):
    form, field_of = pb.start_form_for(interface, "Rate a supplier")
    return pb.worker_process("Rate a supplier", "Bots\\Claude\\Demo\\Demo_Start", form, field_of, WORKER_PATH, interface, kind=kind)


def test_worker_process_is_a_form_one_step_and_a_decision_on_bsuccess():
    proc = _process()
    assert pb.check(proc) == []                                            # the editor's rules, offline
    names = [n["commandName"] for n in pb.walk(proc["nodes"])]
    assert names[:3] == ["Root", "Api", "If"] and names.count("End") == 2
    worker = pb.find_step(proc, "Run")
    automation = next(a["value"]["automation"] for a in worker["attributes"] if a["name"] == "automation")
    assert automation["inputVariables"] == [{"key": "sCountry", "value": {"type": "STRING", "expression": "$&ProcessRequest{input}{TextBox0}$"}}]
    assert automation["file"]["string"] == "repository:///Automation%20Anywhere/Bots/Claude/Demo/Dependencies/RateSupplier"
    ends = sorted(next(a["value"]["string"] for a in n["attributes"] if a["name"] == "status") for n in pb.walk(proc["nodes"]) if n["commandName"] == "End")
    assert ends == ["FAIL", "SUCCESS"]                                     # a worker that reports failure does not look like a finished request


def test_worker_process_decides_on_bsuccess_as_a_boolean():
    decision = next(n for n in pb.walk(_process()["nodes"]) if n["commandName"] == "If")
    condition = next(a for a in decision["attributes"] if a.get("value", {}).get("type") == "CONDITIONAL")
    assert condition["value"]["conditionalName"] == "Boolean" and "$&Run{output}{bSuccess}$" in str(condition)


def test_worker_process_for_a_taskbot_and_for_a_worker_without_bsuccess():
    proc = _process(kind="taskbot")
    assert pb.find_step(proc, "Run")["commandName"] == "Bot" and pb.check(proc) == []
    plain = [v for v in INTERFACE if v["name"] != "bSuccess"]
    names = [n["commandName"] for n in pb.walk(_process(interface=plain)["nodes"])]
    assert names == ["Root", "Api", "End"]


def test_worker_process_refuses_a_wrong_kind_or_an_input_the_worker_does_not_have():
    form, field_of = pb.start_form_for(INTERFACE, "t")
    with pytest.raises(ValueError):
        pb.worker_process("t", "p", form, field_of, WORKER_PATH, INTERFACE, kind="agent")
    with pytest.raises(ValueError, match="not an input"):
        pb.worker_process("t", "p", form, {"sNope": "TextBox0"}, WORKER_PATH, INTERFACE)


def test_non_text_inputs_are_named_so_the_build_can_warn():
    interface = INTERFACE + [{"name": "nAmount", "type": "NUMBER", "input": True, "description": "x"}]
    form, field_of = pb.start_form_for(interface, "t")
    assert pb.non_text_inputs(interface, field_of) == ["nAmount (NUMBER)"]
    assert pb.non_text_inputs(INTERFACE, {"sCountry": "TextBox0"}) == []


# ---------------------------------------------------------------- wrap_in_process and build_solution

def _built_worker(cr):
    return F.build_automation(cr, "RateSupplier", GOOD_DESCRIPTION, good(), "api_task", FOLDER, cases=CASES, catalog=CAT)


def test_wrap_in_process_builds_the_form_and_the_process_and_runs_it():
    cr = FakeControlRoom()
    worker = _built_worker(cr)
    r = F.wrap_in_process(cr, worker["file_id"], "api_task", "Bots\\Claude\\Demo", "Demo", title="Rate a supplier",
                          test={"inputs": {"sCountry": "Freedonia"}, "expect": "SUCCESS"})
    assert r["status"] == "passed" and r["problems"] == [] and r["fields"] == {"sCountry": "TextBox0"}
    assert [c[1:3] for c in cr.did("create")] == [("RateSupplier", "api_task"), ("Demo_Start", "form"), ("Demo", "process")]
    assert cr.did("start_request")[0][2] == {"TextBox0": {"type": "STRING", "string": "Freedonia"}}       # keyed by the form field
    assert cr.did("publish") == [("publish", r["process_id"])]
    assert "request 77-1 ended SUCCESS (expected SUCCESS): PASS" in r["summary"] and "worker returned" in r["summary"]
    saved = cr.contents[r["process_id"]]
    assert pb.check(saved) == [] and cr.did("save")[-1][2:4] == ("process", False)


def test_wrap_in_process_without_a_test_is_saved_and_said_to_be_not_run():
    cr = FakeControlRoom()
    r = F.wrap_in_process(cr, _built_worker(cr)["file_id"], "api_task", "Bots\\Claude\\Demo", "Demo")
    assert r["status"] == "saved_not_run" and cr.did("publish") == [] and "NOT run" in r["summary"]


def test_a_request_that_ends_otherwise_than_expected_fails_the_test():
    cr = FakeControlRoom(request_status="ERROR")
    worker = _built_worker(cr)
    r = F.wrap_in_process(cr, worker["file_id"], "api_task", "Bots\\Claude\\Demo", "Demo", test={"inputs": {"sCountry": "X"}, "expect": "SUCCESS"})
    assert r["status"] == "failed" and "ended ERROR (expected SUCCESS): FAIL" in r["summary"]
    r = F.wrap_in_process(cr, worker["file_id"], "api_task", "Bots\\Claude\\Demo", "Demo", test={"inputs": {"sCountry": "X"}, "expect": "ERROR"})
    assert r["status"] == "passed"                                          # the failure path, when that is what the test is for


def test_a_failed_step_fails_a_request_that_still_ended_success():
    cr = FakeControlRoom()
    cr.get_request = lambda ref: {"ref": ref, "status": "SUCCESS", "steps": [{"name": "Run", "type": "API_TASK", "stepSubState": "BOT_FAILED"}]}
    r = F.wrap_in_process(cr, _built_worker(cr)["file_id"], "api_task", "Bots\\Claude\\Demo", "Demo", test={"inputs": {"sCountry": "X"}})
    assert r["status"] == "failed" and "BOT_FAILED" in r["summary"]


def test_build_solution_puts_the_worker_in_dependencies_and_the_process_at_the_project_root(no_real_entitlements):
    cr = FakeControlRoom()
    r = F.build_solution(cr, "Supplier Rating", "RateSupplier", GOOD_DESCRIPTION, good(), "api_task", parent="Bots\\Finance", cases=CASES,
                         process_test={"inputs": {"sCountry": "Freedonia"}}, catalog=CAT)
    assert r["status"] == "passed" and r["project"] == "Bots\\Finance\\Supplier Rating"
    assert r["worker"]["path"] == "Bots\\Finance\\Supplier Rating\\Dependencies\\RateSupplier"
    assert r["process"]["path"] == "Bots\\Finance\\Supplier Rating\\SupplierRating"
    assert "cases passed" in r["summary"] and "request 77-1 ended SUCCESS" in r["summary"]
    assert no_real_entitlements == [("process", True, "a Process was created by build_solution")]


def test_build_solution_builds_no_process_around_a_blocked_or_failing_worker():
    cr = FakeControlRoom()
    r = F.build_solution(cr, "Demo", "RateSupplier", GOOD_DESCRIPTION, bad(), "api_task", cases=CASES, catalog=CAT)
    assert r["status"] == "blocked" and r["process"] is None and cr.calls == []
    cr = FakeControlRoom(outputs={"bSuccess": True, "sErrorMessage": "", "sTier": "LOW"})
    r = F.build_solution(cr, "Demo", "RateSupplier", GOOD_DESCRIPTION, good(), "api_task", cases=CASES, catalog=CAT)
    assert r["status"] == "failed" and r["process"] is None and "fix the worker first" in r["summary"]
    assert not any(c[2] == "process" for c in cr.did("create"))


def test_build_solution_keeps_the_worker_when_the_control_room_refuses_the_process(no_real_entitlements):
    cr = FakeControlRoom(refuse_process=True)
    r = F.build_solution(cr, "Demo", "RateSupplier", GOOD_DESCRIPTION, good(), "api_task", cases=CASES, catalog=CAT)
    assert r["worker"]["status"] == "passed" and r["process"]["status"] == "refused" and r["status"] == "failed"
    assert "The worker is built and stands on its own" in r["summary"] and "refused by the Control Room" in r["summary"]
    assert no_real_entitlements[0][:2] == ("process", False)                 # the next build knows not to assume a Process


def test_build_solution_without_a_process_builds_the_worker_at_the_project_root():
    cr = FakeControlRoom()
    r = F.build_solution(cr, "Demo", "RateSupplier", GOOD_DESCRIPTION, good(), "api_task", cases=CASES, catalog=CAT, in_process=False)
    assert r["status"] == "passed" and r["process"] is None and r["worker"]["path"] == "Bots\\Claude\\Demo\\RateSupplier"


def test_the_overall_status_is_the_worse_of_the_two_parts():
    cr = FakeControlRoom()
    r = F.build_solution(cr, "Demo", "RateSupplier", GOOD_DESCRIPTION, good(), "api_task", cases=CASES, catalog=CAT)
    assert r["worker"]["status"] == "passed" and r["process"]["status"] == "saved_not_run" and r["status"] == "saved_not_run"
