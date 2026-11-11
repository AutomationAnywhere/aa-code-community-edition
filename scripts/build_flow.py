"""
build_flow.py -- the one path every build takes: check, save, run, report.

A build used to be a script written from scratch each time: imports, nine checks to remember, create, save, run, read.
This module is that script, once, so no step can be skipped and every build reports the same way.

    result = build_solution(client, project="Supplier Rating", worker_name="RateSupplier", description="...",
                            content=content, target="api_task",
                            cases=[{"name": "high risk", "inputs": {"sCountry": "Freedonia"}, "check": lambda o: ...}],
                            process_test={"inputs": {"sCountry": "Freedonia"}, "expect": "SUCCESS"})
    print(result["summary"])

  build_solution    the default: a project folder, the worker (API Task or TaskBot) in Dependencies, and a PROCESS that
                    calls it, started from a form with one box per input. Everything is built inside a Process, even one
                    worker, because a Process is what grows: a form, an approval, a second worker, a decision or an AI
                    agent step is added to it later without rebuilding the worker.
  build_automation  one worker: strict preflight, create or update, save, run the cases, report. Used by build_solution;
                    call it directly for a further worker of an existing Process, when Processes are not available, or when
                    the user prefers a master TaskBot that calls the other bots.
  wrap_in_process   put an existing worker inside a new Process (form, step, end) and run it.

Nothing is pushed when the preflight blocks: the result says what to fix (`result["preflight"]`) and the Control Room is
not touched. Every function returns a dict with a `status` and a `summary` to show the user as it is.
"""

from __future__ import annotations
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts import forms, process_builder as pb  # noqa: E402
from scripts.aa_client import PathNotFoundError  # noqa: E402
from scripts.preflight import preflight  # noqa: E402
from scripts.project_layout import ProjectLayout  # noqa: E402

BOT_TARGETS = ("api_task", "taskbot_windows", "taskbot_macos")
_RUNNING = (None, "OPENED", "RUNNING", "PENDING", "NEW", "QUEUED", "CREATED", "PROCESSING", "IN_PROGRESS")


def _load_catalog():
    from scripts.build_catalog import load_catalog
    try:
        return load_catalog() or None
    except OSError:
        return None


def _find(client, path: str):
    try:
        return client.find_file_by_path(path, workspace="private")
    except PathNotFoundError:
        return None


def _create_or_update(client, name: str, description: str, folder: str, target: str) -> tuple:
    """(file id, created?) for `folder\\name` in the private workspace: the existing file when there is one, else a new one."""
    existing = _find(client, f"{folder}\\{name}")
    if existing:
        return str(existing["id"]), False
    folder_id = client.ensure_folder(folder, workspace="private")
    return str(client.create_bot(name, description, folder_id, target)), True


# ------------------------------------------------------------------ one worker

def build_automation(client, name: str, description: str, content: dict, target: str, folder: str, cases: list | None = None,
                     run_as_user_id=None, waive: dict | None = None, catalog: dict | None = None) -> dict:
    """Check, save and run ONE API Task or TaskBot in the private workspace.

    cases: [{"name", "inputs": {plain values}, "check": callable(outputs) -> None | "what is wrong"}], the same shape as
    AAClient.run_cases. An API Task runs them itself. A TaskBot runs them on the device of `run_as_user_id` (the user's own);
    without one it is saved and reported as not run. waive: {preflight check: reason} for a practice finding that does not
    apply (see scripts/preflight.py); errors cannot be waived.

    Returns {status, name, target, file_id, path, created, preflight, cases, summary}. status is one of:
      blocked        the preflight found something; nothing was created or saved
      passed         saved and every case passed
      failed         saved, and at least one case failed (see cases[].problem)
      saved_not_run  saved; there were no cases, or a TaskBot had no device to run on"""
    if target not in BOT_TARGETS:
        raise ValueError(f"target must be one of {BOT_TARGETS}")
    catalog = catalog if catalog is not None else _load_catalog()
    report = preflight(content, catalog, target=target, description=description, strict=True, waive=waive)
    result = {"status": "blocked", "name": name, "target": target, "file_id": None, "path": f"{folder}\\{name}", "created": False,
              "preflight": report.as_dict(), "cases": []}
    if not report.ok:
        result["summary"] = f"{name}: NOT built.\n{report.text()}"
        return result

    file_id, created = _create_or_update(client, name, description, folder, target)
    result.update(file_id=file_id, created=created)
    client.save_bot_content(file_id, content, target, preflight="off")      # checked above, with the stricter rules
    if not created and description:
        try:
            client.update_file_info(file_id, description=description)
        except Exception as e:                                               # a description that cannot be updated must not undo a good save
            result["description_note"] = f"description not updated: {str(e)[:120]}"

    if not cases:
        result["status"] = "saved_not_run"
        result["summary"] = _summary(result, report, "saved, NOT run: no test cases were given")
        return result
    if target == "api_task":
        result["cases"] = client.run_cases(file_id, cases)
    elif run_as_user_id:
        result["cases"] = _run_on_device(client, file_id, run_as_user_id, cases)
    else:
        result["status"] = "saved_not_run"
        result["summary"] = _summary(result, report, "saved, NOT run: a TaskBot needs the run-as user id of the user's own device")
        return result
    passed = all(c["passed"] for c in result["cases"])
    result["status"] = "passed" if passed else "failed"
    result["summary"] = _summary(result, report, f"{sum(c['passed'] for c in result['cases'])} of {len(result['cases'])} cases passed")
    return result


def _run_on_device(client, file_id, run_as_user_id, cases: list) -> list:
    out = []
    for case in cases:
        outputs, problem = None, None
        try:
            outputs = client.run_on_device_and_capture_output(file_id, run_as_user_id, client.tag_inputs(case.get("inputs", {})) or None)
            check = case.get("check")
            problem = check(outputs) if check else None
        except Exception as e:                                               # a failed run is a test result, not a crash
            problem = f"{type(e).__name__}: {str(e)[:300]}"
        out.append({"name": case["name"], "passed": not problem, "outputs": outputs, "problem": problem or ""})
        print(("PASS " if not problem else "FAIL ") + case["name"] + (f" -- {problem}" if problem else ""))
    return out


def _summary(result: dict, report, outcome: str) -> str:
    lines = [f"{result['name']} ({result['target']}, {'created' if result['created'] else 'updated'}, id {result['file_id']}, {result['path']}): {outcome}"]
    for c in result["cases"]:
        lines.append(f"  {'PASS' if c['passed'] else 'FAIL'} {c['name']}" + (f" -- {c['problem']}" if c["problem"] else f" -> {c['outputs']}"))
    for name, reason in report.waived.items():
        lines.append(f"  waived {name}: {reason}")
    for f in report.advice:
        lines.append(f"  note {f.message}")
    return "\n".join(lines)


# ------------------------------------------------------------------ the Process around it

def wrap_in_process(client, worker_id, kind: str, folder: str, process_name: str, title: str | None = None, description: str = "",
                    step_name: str = "Run", test: dict | None = None, timeout: int = 600) -> dict:
    """Build a Process that calls one existing worker: a start form with a box per input, the worker step, and an end
    (FAIL when the worker returns bSuccess false). `kind` is "api_task" or "taskbot"; the form and the Process go in `folder`.

    test: {"inputs": {worker input name: text}, "expect": "SUCCESS"} publishes the private Process, starts a request with those
    inputs, waits, and reads what the worker returned inside that request. Without it the Process is saved and not run.
    `expect` is the request's final status: "SUCCESS", or "ERROR" for a run that must take the failure path (a Process that
    reaches an End with status FAIL finishes as ERROR; run live 2026-11-10 with a worker that returned bSuccess false).

    Returns {status, process_id, form_id, path, problems, warnings, request, worker_runs, summary}. status:
      problems       the Process breaks the editor's rules (see problems); it was saved flagged as having errors and not run
      passed/failed  it ran; the request ended (or did not end) with the expected status and the worker step succeeded
      saved_not_run  saved; no test was given"""
    worker = client.get_file_info(worker_id)
    interface = client.get_bot_content(worker_id).get("variables", [])
    worker_path = worker.get("path") or ""
    title = title or process_name
    form, field_of = pb.start_form_for(interface, title)

    form_name = f"{process_name}_Start"
    existing_form = _find(client, f"{folder}\\{form_name}")
    folder_id = client.ensure_folder(folder, workspace="private")
    if existing_form:
        form_id = str(existing_form["id"])
        client.save_bot_content(form_id, form, "form")
    else:
        form_id = str(forms.create_form(client, form_name, folder_id, form, description=f"Start form of {process_name}."))
    form_path = f"{folder}\\{form_name}"

    proc = pb.worker_process(title, form_path, form, field_of, worker_path, interface, kind=kind, step_name=step_name)
    process_id, created = _create_or_update(client, process_name, description or f"Runs {worker.get('name', 'the worker')} from a start form.", folder, "process")
    problems = pb.save_process(client, process_id, proc)
    warnings = pb.warnings(proc) + [f"start-form text goes into a non-text input: {x}; convert it inside the worker if the run fails"
                                    for x in pb.non_text_inputs(interface, field_of)]
    result = {"status": "saved_not_run", "process_id": process_id, "form_id": form_id, "path": f"{folder}\\{process_name}", "created": created,
              "problems": problems, "warnings": warnings, "request": None, "worker_runs": [], "fields": field_of}
    if problems:
        result["status"] = "problems"
        result["summary"] = f"Process {process_name}: saved with errors, NOT run:\n  " + "\n  ".join(problems)
        return result
    if not test:
        result["summary"] = f"Process {process_name} (id {process_id}, {result['path']}): saved, NOT run: no test was given"
        return result

    info_id = client.publish_private_process(process_id)
    inputs = {field_of[name]: {"type": "STRING", "string": str(value)} for name, value in (test.get("inputs") or {}).items()}
    ref = client.start_request(info_id, inputs)
    data = _wait_for_request(client, ref, timeout)
    runs = client.step_outputs(ref, worker_id)
    expect = test.get("expect", "SUCCESS")
    steps = [{"name": s.get("name"), "type": s.get("type"), "state": s.get("stepSubState") or s.get("status")} for s in data.get("steps", [])]
    ok = data.get("status") == expect and (expect != "SUCCESS" or not any(s["state"] == "BOT_FAILED" for s in steps))
    result.update(status="passed" if ok else "failed", request={"ref": ref, "status": data.get("status"), "steps": steps}, worker_runs=runs)
    lines = [f"Process {process_name} (id {process_id}, {result['path']}): request {ref} ended {data.get('status')} (expected {expect}): "
             f"{'PASS' if ok else 'FAIL'}"]
    lines += [f"  step {s['name']} [{s['type']}]: {s['state']}" for s in steps]
    lines += [f"  worker returned {r['outputs']}" for r in runs]
    lines += [f"  warning: {w}" for w in warnings]
    result["summary"] = "\n".join(lines)
    return result


def _wait_for_request(client, ref: str, timeout: int, poll_interval: int = 5) -> dict:
    deadline = time.time() + timeout
    while True:
        data = client.get_request(ref)
        if data.get("status") not in _RUNNING:
            return data
        if time.time() >= deadline:
            raise TimeoutError(f"request {ref} was still {data.get('status')} after {timeout}s")
        time.sleep(poll_interval)


# ------------------------------------------------------------------ the default: a project with a Process and its worker

def build_solution(client, project: str, worker_name: str, description: str, content: dict, target: str, parent: str | None = None,
                   cases: list | None = None, process_test: dict | None = None, process_name: str | None = None,
                   run_as_user_id=None, waive: dict | None = None, catalog: dict | None = None, in_process: bool = True) -> dict:
    """Build a whole solution the default way: `<parent>\\<project>\\<Process>` calling `<parent>\\<project>\\Dependencies\\<worker>`.

    The worker is checked, saved and tested first (build_automation). Only when it passed (or was saved with nothing to run)
    is the Process built around it and, with `process_test`, run end to end. `in_process=False` builds the worker alone:
    use it when this user cannot build Processes (scripts/entitlements.py), or when the user prefers a master TaskBot
    that calls the other bots. Say once what a Process would add, then respect the choice.

    If the Control Room refuses the Process (no licence or permission), the worker is still there and working: the result
    says so, and the refusal is recorded so the next build knows (entitlements.record_smoke).

    Returns {status, project, worker, process, summary}; status is the worst of the two parts."""
    from scripts.project_layout import DEFAULT_PARENT
    layout = ProjectLayout("process" if in_process else "automation", project, parent or DEFAULT_PARENT)
    worker_folder = layout.folder("dependency") if in_process else layout.folder("main")
    worker = build_automation(client, worker_name, description, content, target, worker_folder, cases=cases,
                              run_as_user_id=run_as_user_id, waive=waive, catalog=catalog)
    result = {"status": worker["status"], "project": layout.folder("main"), "worker": worker, "process": None, "summary": worker["summary"]}
    if not in_process or worker["status"] in ("blocked", "failed"):
        if in_process and worker["status"] == "failed":
            result["summary"] += "\nThe Process was not built: fix the worker first."
        return result

    kind = "api_task" if target == "api_task" else "taskbot"
    try:
        process = wrap_in_process(client, worker["file_id"], kind, layout.folder("main"), process_name or project.replace(" ", ""),
                                  title=project, description=description, test=process_test)
    except Exception as e:
        refused = getattr(getattr(e, "response", None), "status_code", None) in (401, 403)
        if refused:
            try:
                from scripts import entitlements
                entitlements.record_smoke("process", False, str(e)[:200])
            except Exception:
                pass
        result["process"] = {"status": "refused" if refused else "error", "error": f"{type(e).__name__}: {str(e)[:300]}"}
        result["status"] = "failed"
        result["summary"] += (f"\nThe worker is built and stands on its own. The Process around it was "
                              f"{'refused by the Control Room' if refused else 'not built'}: {str(e)[:300]}")
        return result
    try:
        from scripts import entitlements
        entitlements.record_smoke("process", True, "a Process was created by build_solution")
    except Exception:
        pass
    result["process"] = process
    order = ["blocked", "problems", "failed", "saved_not_run", "passed"]
    result["status"] = min((worker["status"], process["status"]), key=order.index)
    result["summary"] = worker["summary"] + "\n" + process["summary"]
    return result
