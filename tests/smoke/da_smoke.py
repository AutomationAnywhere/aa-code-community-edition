"""Live smoke test for Document Automation against the saved Control Room (NOT part of the pytest run).

    python3 tests/smoke/da_smoke.py            # build, check, validate, create/import learning instances (with and without a file), update one in place, verify
    python3 tests/smoke/da_smoke.py --cleanup  # then delete the instances this run made (irreversible)

It drives the real CLI (`scripts/doc_automation.py`) as a subprocess, so argument parsing, the confirm flag and exit codes
are exercised too. Everything it creates is named `zz_smoke_<date>_<time>_<kind>`; it never touches any other instance. It
needs onboarding done (`scripts/setup.py check`). Extraction is not run (that needs a Windows Bot Agent device).
"""
import argparse
import datetime
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLI = [sys.executable, str(ROOT / "scripts" / "doc_automation.py")]
GENAI = "Anthropic"
STAMP = datetime.datetime.now().strftime("%y%m%d_%H%M")   # per run, so a re-run never collides

INVOICE_SPEC = {
    "custom_fields": [{"name": "SmokeContractRef", "displayName": "Contract Ref", "dataType": "TEXT",
                       "prompt": "What is the contract reference number on this invoice, or blank if absent?"}],
    "custom_columns": [{"name": "SmokeCostCentre", "displayName": "Cost Centre", "dataType": "TEXT",
                        "prompt": "What is the cost centre for this line, or blank if absent?"}],
}
LEASE_SPEC = {
    "custom_fields": [
        {"name": "Renter", "displayName": "Renter Name", "dataType": "TEXT",
         "prompt": "What is the name of the renter in this lease document?"},
        {"name": "LeaseEnd", "displayName": "Lease End Date", "dataType": "TEXT"},   # no prompt: must default to the label
    ],
}
# A custom field that reuses a built-in label must be refused by `check` before anything reaches the server.
CLASH_SPEC = {"custom_fields": [{"name": "VendorClash", "displayName": "Vendor Name", "dataType": "TEXT", "prompt": "Who sold this?"}]}


def run(*args, expect_ok=True):
    p = subprocess.run([*CLI, *args], capture_output=True, text=True, cwd=ROOT)
    return p.returncode, (p.stdout + p.stderr).strip()


class Smoke:
    def __init__(self, tmp: Path):
        self.tmp, self.rows, self.made = tmp, [], []

    def step(self, label: str, ok: bool, detail: str = ""):
        self.rows.append((label, ok, detail.splitlines()[-1][:110] if detail else ""))
        print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  -- {self.rows[-1][2]}" if not ok else ""))
        return ok

    def build(self, name, domain, spec, extra=()):
        spec_path = self.tmp / f"{name}.spec.json"
        spec_path.write_text(json.dumps(spec))
        out = self.tmp / f"{name}.dw"
        rc, text = run("build-li", "--name", name, "--domain", domain, "--genai", GENAI, "--spec", str(spec_path),
                       "--out", str(out), *extra)
        return rc, text, out

    def exists(self, name):
        rc, text = run("list-li")
        return any(line.split(maxsplit=1)[-1].strip() == name for line in text.splitlines())

    def status_ok(self, name):
        rc, text = run("status", name)
        return rc == 0 and "process: id=" in text and "learning instance:" in text, text

    def assets(self, name, how):
        """The generated set: process, extraction and download bots, init form; a Test Mode copy only after `create`."""
        sys.path.insert(0, str(ROOT))
        from scripts.aa_client import AAClient
        c, base = AAClient.from_config(), f"Bots\\Document Workspace Processes\\{name}"

        def has(path):
            try:
                c.find_file_by_path(path, workspace="private")
                return True
            except Exception:
                return False
        main = all(has(f"{base}\\{n}") for n in (name, f"{name}_extractionbot", f"{name}_downloadbot", f"{name}_initform"))
        test_mode = has(f"{base}\\Test Mode-{name}\\Test Mode-{name}")
        return main, test_mode == (how == "create")

    def instance(self, kind, domain, spec, how, extra=()):
        name = f"zz_smoke_{STAMP}_{kind}"
        rc, text, dw = self.build(name, domain, spec, extra)
        if not self.step(f"{kind}: build", rc == 0 and dw.exists(), text):
            return
        rc, text = run("check", str(dw))
        if not self.step(f"{kind}: check", rc == 0, text):
            return
        rc, text = run("validate", str(dw))
        if not self.step(f"{kind}: validate (creates nothing)", rc == 0, text):
            return
        if self.exists(name):
            self.step(f"{kind}: name already in use, skipped (re-run tomorrow or --cleanup first)", False, name)
            return
        rc, text = run(how, str(dw), "--yes")
        if not self.step(f"{kind}: {how}", rc == 0 and self.exists(name), text):
            return
        self.made.append(name)
        ok, text = self.status_ok(name)
        self.step(f"{kind}: status finds the instance and its process", ok, text)
        main, test_mode_ok = self.assets(name, how)
        self.step(f"{kind}: process, two bots and form exist", main)
        self.step(f"{kind}: Test Mode copy exists only after create", test_mode_ok)
        if how == "create":
            rc, text = run("create", str(dw), "--yes")
            self.step(f"{kind}: a second create is refused (name taken)", rc == 2, text)

    def no_file(self):
        """Create from a name and a spec (no .dw), then edit it in place: vendor and a switched-off built-in field."""
        name = f"zz_smoke_{STAMP}_nofile"
        spec_path = self.tmp / f"{name}.spec.json"
        spec_path.write_text(json.dumps(dict(INVOICE_SPEC, name=name, genai=GENAI)))
        rc, text = run("check", "--spec", str(spec_path))
        if not self.step("nofile: check from a spec, no file", rc == 0, text):
            return
        if self.exists(name):
            self.step("nofile: name already in use, skipped", False, name)
            return
        rc, text = run("create", "--spec", str(spec_path), "--yes")
        if not self.step("nofile: create from a spec, no file", rc == 0 and self.exists(name), text):
            return
        self.made.append(name)
        main, test_mode_ok = self.assets(name, "create")
        self.step("nofile: process, two bots, form and Test Mode copy exist", main and test_mode_ok)
        sys.path.insert(0, str(ROOT))
        from scripts import da_api
        from scripts.aa_client import AAClient
        c = AAClient.from_config()
        li_id = da_api.find_li(c, name)["value"]
        before = da_api.get_li(c, li_id)
        rc, text = run("update", name, "--genai", "Open_AI", "--enable", "vendor_name", "--yes")
        after = da_api.get_li(c, li_id) if rc == 0 else {}
        vendor_on = any(f["name"] == "vendor_name" and f["isEnabled"] for f in after.get("fields", []))
        self.step("nofile: update changes the vendor and enables a built-in", rc == 0 and after.get("genaiProvider") == "Open_AI" and vendor_on, text)
        self.step("nofile: the version number did not change", after.get("learningInstanceVersion") == before.get("learningInstanceVersion"))
        main, _ = self.assets(name, "create")
        self.step("nofile: the generated process set is still there after the update", main)
        rc, text = run("update", name, "--spec", str(self.tmp / "clash.json"), "--yes") if self._clash_spec() else (1, "")
        self.step("nofile: update refuses a custom field that reuses a built-in label", rc != 0, text)

    def _clash_spec(self):
        (self.tmp / "clash.json").write_text(json.dumps({"custom_fields": [{"name": "VendorLabel", "displayName": "Payment Terms"}]}))
        return True

    def run_all(self):
        self.no_file()
        self.instance("invoice_create", "invoice", INVOICE_SPEC, "create")
        self.instance("invoice_import", "invoice", INVOICE_SPEC, "import")
        self.instance("lease_create", "unstructured", LEASE_SPEC, "create")
        # negative: label clash is caught offline
        rc, text, dw = self.build(f"zz_smoke_{STAMP}_clash", "invoice", CLASH_SPEC)
        refused = rc != 0 or run("check", str(dw))[0] != 0
        self.step("clash: a custom label equal to a built-in one is refused before any upload", refused, text)

    def cleanup(self):
        for name in self.made:
            rc, text = run("delete-li", name, "--yes")
            self.step(f"cleanup: delete {name}", rc == 0 and not self.exists(name), text)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cleanup", action="store_true", help="delete the instances this run created (irreversible)")
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as t:
        s = Smoke(Path(t))
        s.run_all()
        if a.cleanup:
            s.cleanup()
    failed = [r for r in s.rows if not r[1]]
    print(f"\n{len(s.rows) - len(failed)} passed, {len(failed)} failed; created: {', '.join(s.made) or 'nothing'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
