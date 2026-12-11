"""Live smoke test for the claims in PR #6 (hybrid learnings), against the saved Control Room. NOT part of the pytest run.

    python3 tests/smoke/hybrid_smoke.py              # build, run and check; leaves the scratch folder in place
    python3 tests/smoke/hybrid_smoke.py --cleanup    # then delete the scratch folder this run made

Everything is built in a new private folder `Bots\\Claude\\zz_hybrid_smoke_<date>_<time>`; it never touches anything else.
Each claim is tested with the fix (should work) and, where the claim is "this used to fail", without it (should fail),
so a pass shows the fix matters and was not passing by accident. API Tasks run headless; the Process uses the default
device; the TaskBot case runs on this user's default device and is skipped if no device is connected.
"""
import argparse
import datetime
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts import aa_node_helpers as H          # noqa: E402
from scripts import bot_builder as B               # noqa: E402
from scripts import forms as F                     # noqa: E402
from scripts import process_builder as P           # noqa: E402
from scripts.aa_client import AAClient, SelfTestExecutionError   # noqa: E402
from scripts.build_catalog import load_catalog     # noqa: E402

STAMP = datetime.datetime.now().strftime("%y%m%d_%H%M")
FOLDER = f"zz_hybrid_smoke_{STAMP}"
BASE = f"Automation Anywhere/Bots/Claude/{FOLDER}"


class Smoke:
    def __init__(self):
        self.c = AAClient.from_config()
        self.catalog = load_catalog()
        self.folder_id = self.c.ensure_folder(f"Bots\\Claude\\{FOLDER}")
        self.rows = []

    def step(self, label, ok, detail=""):
        self.rows.append((label, ok))
        print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  -- {str(detail)[:300]}" if (not ok and detail) else ""))
        return ok

    # -- building blocks ----------------------------------------------------------------------------------------------
    def api_task(self, name, nodes, variables, drop_packages=(), control=False):
        """control=True saves a deliberately broken bot (the "without the fix" half of a check), so it skips the pre-save
        check that would otherwise refuse it."""
        fid = self.c.create_bot(name, "Smoke test for PR 6 claims; safe to delete.", self.folder_id, "api_task")
        bot = B.compile_bot("api_task", self.catalog, [], variables=variables)
        bot["nodes"] = nodes
        bot["packages"] = [p for p in B.collect_packages_used(nodes, self.catalog) if p["name"] not in drop_packages]
        self.c.save_bot_content(fid, bot, "api_task", preflight="off" if control else "errors")
        return fid

    def run_api(self, fid, inputs=None):
        try:
            return True, self.c.run_and_capture_output(fid, bot_input=inputs, timeout=180)
        except SelfTestExecutionError as e:
            return False, str(e)

    # -- 1. a package variable ($System:Date$) needs its package in the manifest -----------------------------------------
    def package_variable(self):
        """Two documented shapes: a NUMBER part converted inline in text, and the DATETIME $System:Date$ handed to Datetime: To string."""
        variables = [H.new_variable("STRING", "sYear", "The year", output=True), H.new_variable("STRING", "sStamp", "Date text", output=True)]
        inline = [H.str_assign("sYear", "$System:Year.Number:toString$")]
        ok, out = self.run_api(self.api_task("PkgVar_year", inline, variables))
        year = str(out.get("sYear", "")) if ok else ""
        self.step("$System:Year$ in text: deploys and returns the year", ok and year.isdigit() and len(year) == 4, out)
        ok2, out2 = self.run_api(self.api_task("PkgVar_year_without", inline, variables, drop_packages=("System",), control=True))
        self.step("$System:Year$: control without the System package fails (so the fix matters)", not ok2 and "System" in str(out2), out2)
        try:
            node = B.make_node("tostring", "Datetime", [
                B.make_attribute("source", "DATETIME", "$System:Date$"),
                B.make_attribute("selectPattern", "TEXT", "PREBUILT"),
                B.make_attribute("preBuiltPattern", "TEXT", "ISO_LOCAL_DATE")])
            node["returnTo"] = {"type": "VARIABLE", "variableName": "sStamp"}
        except Exception as e:                                       # noqa: BLE001
            self.step("$System:Date$ to text: node could not be built", False, e)
            return
        ok3, out3 = self.run_api(self.api_task("PkgVar_date", [node], variables))
        self.step("$System:Date$ to text: deploys and returns text (System in the packages)", ok3 and bool(out3.get("sStamp")), out3)

    # -- 2. text with literal $ signs: the builder writes each one as $$ ---------------------------------------------------
    def literal(self):
        text = "Pay $500 and $1,200.50"
        variables = [H.new_variable("STRING", "sText", "Text", output=True)]
        ok, out = self.run_api(self.api_task("Dollar_plain", [H.str_assign("sText", text)], variables))
        self.step("Dollars: plain text with two $ signs deploys and comes back exactly (escaped by the builder)", ok and out.get("sText") == text, out)
        ok1, out1 = self.run_api(self.api_task("Dollar_literal", [H.str_assign("sText", B.Literal("=SUM($C$2:$C$4)"))], variables))
        self.step("Dollars: Literal text whose $..$ pair looks like a variable comes back exactly", ok1 and out1.get("sText") == "=SUM($C$2:$C$4)", out1)
        raw = H.str_assign("sText", "x")
        raw["attributes"] = [{"name": "sourceString", "value": {"type": "STRING", "expression": text}}]      # unescaped, as the builder used to save it
        ok2, out2 = self.run_api(self.api_task("Dollar_unescaped", [raw], variables, control=True))
        self.step("Dollars: control saved as an unescaped expression fails to deploy (so the escape matters)", not ok2, out2 if ok2 else "")

    # -- 3. a Process whose If ends a Split branch ----------------------------------------------------------------------------
    def split_gate(self):
        iface = [{"name": "sVendor", "type": "STRING", "defaultValue": {"type": "STRING", "string": ""}, "input": True},
                 {"name": "sResult", "type": "STRING", "defaultValue": {"type": "STRING", "string": ""}, "output": True},
                 {"name": "bSuccess", "type": "BOOLEAN", "defaultValue": {"type": "BOOLEAN", "boolean": "true"}, "output": True}]
        variables = [H.new_variable("STRING", "sVendor", "In", input_=True), H.new_variable("STRING", "sResult", "Out", output=True),
                     H.new_variable("BOOLEAN", "bSuccess", "Ok", output=True)]
        variables[2]["defaultValue"] = {"type": "BOOLEAN", "boolean": "true"}
        route = self.api_task("Route", [H.str_assign("sResult", "$sVendor$")], variables)
        notify = self.api_task("Notify", [H.str_assign("sResult", "notified")], variables)
        start = F.new_form("Start", [F.textbox("TextBox0", "Vendor")])
        F.create_form(self.c, "StartForm", self.folder_id, start)
        review = F.new_form("Review", [F.textbox("TextBox0", "Comment")])
        F.create_form(self.c, "Review", self.folder_id, review)
        root = P.root("Split gate smoke", f"{BASE}/StartForm", start)
        gate = [P.api("Route", f"{BASE}/Route", iface, {"sVendor": P.ref("ProcessRequest", "TextBox0", "input")}),
                P.if_(P.ref("Route", "sResult"), "EQ", "REVIEW",
                      [P.form_step("Review", f"{BASE}/Review", review, ["Done"])], [], label="Needs review?")]
        steps = [P.split({"RouteBranch": gate, "NotifyBranch": [P.api("Notify", f"{BASE}/Notify", iface)]}), P.end()]
        proc = P.build(root, steps)
        self.step("If ending a Split branch: offline check finds no problems", P.check(proc) == [], P.check(proc))
        pid = self.c.create_bot("SplitGate", "Smoke test for PR 6; safe to delete.", self.folder_id, "process")
        problems = P.save_process(self.c, pid, proc)
        self.step("If ending a Split branch: saved with no editor-rule problems", problems == [], problems)
        pi = self.c.publish_private_process(pid)
        for label, vendor, answers in (("path without the review form", "OK", None),
                                       ("path through the review form", "REVIEW", {"Review": {"button": "Done", "inputs": {"TextBox0": "ok"}}})):
            try:
                req = self.c.run_process_answering_forms(pi, {"TextBox0": {"type": "STRING", "string": vendor}}, answers=answers)
                steps_ = self.c.request_steps(req["ref"] if isinstance(req, dict) and "ref" in req else req)
                states = {s.get("stepName") or s.get("name"): s.get("stepSubState") or s.get("state") for s in steps_}
                status = req.get("status") if isinstance(req, dict) else str(req)
                bad = [k for k, v in states.items() if v and ("FAIL" in str(v) or "ERROR" in str(v))]
                self.step(f"If ending a Split branch: runs to SUCCESS, {label}", "SUCCESS" in str(status).upper() and not bad, f"{status} {states}")
            except Exception as e:                                   # noqa: BLE001 - report whatever the platform said
                self.step(f"If ending a Split branch: runs to SUCCESS, {label}", False, e)

    # -- 4. a form text field mapped into an API Task FILE input -----------------------------------------------------------------
    def file_input(self):
        iface = [{"name": "fIn", "type": "FILE", "input": True},
                 {"name": "sResult", "type": "STRING", "defaultValue": {"type": "STRING", "string": ""}, "output": True}]
        variables = [H.new_variable("STRING", "sResult", "Out", output=True)]
        variables.insert(0, {"name": "fIn", "description": "File in", "type": "FILE", "readOnly": False, "input": True, "output": False})
        task = self.api_task("TakesFile", [H.str_assign("sResult", "ran")], variables)
        start = F.new_form("Start", [F.textbox("TextBox0", "Path")])
        root = P.root("File input smoke", f"{BASE}/StartForm", start)
        proc = P.build(root, [P.api("TakesFile", f"{BASE}/TakesFile", iface, {"fIn": P.ref("ProcessRequest", "TextBox0", "input")}), P.end()])
        flagged = [p for p in P.check(proc) if "FILE" in p]
        self.step("FILE input: check flags a form field mapped into an API Task FILE input", bool(flagged), P.check(proc))
        F.create_form(self.c, "StartFormFile", self.folder_id, start)
        pid = self.c.create_bot("FileInput", "Smoke test for PR 6; safe to delete.", self.folder_id, "process")
        proc = P.build(P.root("File input smoke", f"{BASE}/StartFormFile", start),
                       [P.api("TakesFile", f"{BASE}/TakesFile", iface, {"fIn": P.ref("ProcessRequest", "TextBox0", "input")}), P.end()])
        P.save_process(self.c, pid, proc)
        pi = self.c.publish_private_process(pid)
        try:
            req = self.c.run_process_answering_forms(pi, {"TextBox0": {"type": "STRING", "string": "C:/Temp/a.txt"}})
            ref = req.get("ref") if isinstance(req, dict) else req
            status = str(req.get("status") if isinstance(req, dict) else req).upper()
            states = [str(x.get("stepSubState") or x.get("state")) for x in self.c.request_steps(ref)]
            failed = any("FAIL" in x or "ERROR" in x for x in states)
            self.step("FILE input: live, the request reads SUCCESS while the step failed (why check flags it)", "SUCCESS" in status and failed, f"{status} {states}")
        except Exception as e:                                       # noqa: BLE001
            self.step("FILE input: live run", False, e)
        del task

    # -- 5. TextFile: Read file needs trimLeadingSpace / trimTrailingSpace, on this user's default device ---------------------
    def read_file_on_device(self):
        import socket
        devices = [d for d in self.c.my_devices(connected_only=True)]
        if not devices:
            print("SKIP  TextFile Read file: no connected device")
            return
        # The network can rename this machine (DHCP gives "Mac"), so also try the macOS local host name the agent registers.
        names = {socket.gethostname().split(".")[0].lower()}
        try:
            names.add(subprocess.run(["scutil", "--get", "LocalHostName"], capture_output=True, text=True).stdout.strip().lower())
        except OSError:
            pass
        names.discard("")
        if not any(str(d.get("hostName", "")).lower().split(".")[0] in names for d in devices):
            print(f"SKIP  TextFile Read file: the connected device is not this machine ({', '.join(sorted(names))}), so the test file cannot be placed")
            return
        path = Path(tempfile.gettempdir()) / "zz_hybrid_smoke.txt"
        path.write_text("hello hybrid")
        variables = [H.new_variable("STRING", "sText", "File text", output=True)]
        step_ = {"package": "TextFile", "command_key": "textfile#readfile", "fields": {"filePath": str(path), "encoding": "UTF-8"},
                 "return_to": {"type": "VARIABLE", "variableName": "sText"}}
        nodes = B.compile_steps("taskbot_macos", self.catalog, [step_])

        def deploy(name, nodes_):
            fid = self.c.create_bot(name, "Smoke test for PR 6; safe to delete.", self.folder_id, "taskbot_macos")
            bot = B.compile_bot("taskbot_macos", self.catalog, [], variables=variables)
            bot["nodes"], bot["packages"] = nodes_, B.collect_packages_used(nodes_, self.catalog)
            self.c.save_bot_content(fid, bot, "taskbot_macos")
            try:
                return True, self.c.run_on_device_and_capture_output(fid, self.c.current_user_id(), timeout=240)
            except Exception as e:                                   # noqa: BLE001
                return False, str(e)
        ok, out = deploy("ReadFile_with_fix", nodes)
        self.step("TextFile Read file: runs on the device and returns the text (trim options filled as false)", ok and "hello hybrid" in str(out.get("sText", "")), out)
        stripped = B.compile_steps("taskbot_macos", self.catalog, [step_])
        stripped[0]["attributes"] = [a for a in stripped[0]["attributes"] if a["name"] not in ("trimLeadingSpace", "trimTrailingSpace")]
        ok2, out2 = deploy("ReadFile_without", stripped)
        self.step("TextFile Read file: control without the trim options fails (so the fix matters)", not ok2, out2 if ok2 else "")
        path.unlink(missing_ok=True)


def delete_tree(c, folder_id):
    """Delete the files in one scratch folder (it has no sub-folders), then the folder itself."""
    r = c.request("post", f"{c.base_url}/v2/repository/folders/{folder_id}/list", json={"page": {"offset": 0, "length": 200}})
    r.raise_for_status()
    for item in r.json().get("list", []):
        c.delete_folder(item["id"]) if item.get("type") == "application/vnd.aa.directory" else c.delete_file(item["id"])
    c.delete_folder(folder_id)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cleanup", action="store_true", help="delete the scratch folder this run made")
    a = ap.parse_args()
    s = Smoke()
    print(f"scratch folder: Bots\\Claude\\{FOLDER}\n")
    for fn in (s.package_variable, s.literal, s.split_gate, s.file_input, s.read_file_on_device):
        try:
            fn()
        except Exception as e:                                       # noqa: BLE001
            s.step(f"{fn.__name__}: crashed", False, f"{type(e).__name__}: {e}")
    if a.cleanup:
        delete_tree(s.c, s.folder_id)
        print(f"deleted Bots\\Claude\\{FOLDER}")
    failed = [r for r in s.rows if not r[1]]
    print(f"\n{len(s.rows) - len(failed)} passed, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
