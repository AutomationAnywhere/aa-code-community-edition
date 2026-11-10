#!/usr/bin/env python3
"""Document Automation command line: build, import, run and compare learning instances (LIs).

Uses the Control Room credentials saved by onboarding (`~/.aa-code-ce/config.json`), so no secret is ever
passed on the command line. Commands that create, replace, delete or start something print the target Control Room and
need `--yes` (or an interactive y); the build skill gets the user's go-ahead in chat first, then passes `--yes`.

  python3 scripts/doc_automation.py domains                    # domains this tenant offers
  python3 scripts/doc_automation.py list-li
  # No file needed for these three: a name, a vendor and (optionally) a spec JSON are enough.
  python3 scripts/doc_automation.py check --name NAME --genai Open_AI|Gemini|Anthropic [--domain invoice --fields a,b --spec spec.json]
  python3 scripts/doc_automation.py create --name NAME --genai Open_AI|Gemini|Anthropic [same options] --yes   # NEW LI via the wizard's own API call (also makes Test Mode)
  python3 scripts/doc_automation.py update NAME [--spec changes.json] [--genai V] [--enable a,b] [--disable c] --yes  # edit an existing LI in place
  # A .dw file is only for import/export (trained fingerprints, backups, another tenant):
  python3 scripts/doc_automation.py build-li --name NAME [--out NAME.dw] --genai Open_AI|Gemini|Anthropic [--domain invoice --ocr abbyy]
  python3 scripts/doc_automation.py model-connection FILE.dw [--name NAME [--task-bot] | --clear --genai VENDOR]  # optional
  python3 scripts/doc_automation.py check FILE.dw              # lint a .dw before import (no network)
  python3 scripts/doc_automation.py validate FILE.dw           # upload for validation, creates nothing
  python3 scripts/doc_automation.py create FILE.dw --yes       # same as above, from a built .dw
  python3 scripts/doc_automation.py import FILE.dw --yes       # create or update the LI from a file; also creates its process
  python3 scripts/doc_automation.py extractor-bot --folder "Bots\\Claude" --yes   # Windows TaskBot: file + LI name in, extracted JSON out
  python3 scripts/doc_automation.py status NAME                # LI exists? process exists? ids and paths
  python3 scripts/doc_automation.py check-docs FOLDER          # find MRC / JBIG2 scans that break batch extraction
  python3 scripts/doc_automation.py flatten FILE.pdf OUT.pdf   # re-render pages as plain images (pdftoppm + img2pdf)
  python3 scripts/doc_automation.py process --li NAME --documents FOLDER --output-folder PATH --yes
  python3 scripts/doc_automation.py compare --results "extracted results" --truth truth.xlsx
  python3 scripts/doc_automation.py request-export NAME        # queue an export; the user downloads the link
  python3 scripts/doc_automation.py delete-li NAME --yes       # irreversible
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import tempfile

import requests
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts import da_api, da_compare, da_extract_bot, da_li  # noqa: E402
from scripts.aa_client import AAClient  # noqa: E402


def client() -> AAClient:
    c = AAClient.from_config()
    c.authenticate()
    return c


def confirm(c, what: str, yes: bool) -> None:
    print(f"Control Room: {c.base_url}  (user: {c.username})")
    print(f"Action: {what}")
    if yes:
        return
    if not sys.stdin.isatty():
        sys.exit("Not confirmed. Re-run with --yes once the user has approved this.")
    try:
        answer = input("Proceed? [y/N] ").strip().lower()
    except EOFError:
        answer = ""
    if answer not in ("y", "yes"):
        sys.exit("Aborted; nothing changed.")


# ------------------------------------------------------------------ document checks

def _pdfimages(path: Path):
    exe = shutil.which("pdfimages")
    if not exe:
        return None
    r = subprocess.run([exe, "-list", str(path)], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def classify_pdf(path: Path) -> dict:
    """{'mrc': bool, 'jbig2': bool, 'method': str}. Uses pdfimages when installed, else scans the raw bytes."""
    out = _pdfimages(path)
    if out is not None:
        rows = [l.split() for l in out.splitlines()[2:] if l.strip()]
        return {"mrc": any(len(r) > 2 and r[2] == "mask" for r in rows),
                "jbig2": any(len(r) > 4 and r[4] == "jbig2" for r in rows), "method": "pdfimages"}
    data = path.read_bytes()
    return {"mrc": False, "jbig2": b"/JBIG2Decode" in data,
            "method": "byte scan (JBIG2 only; install poppler for the MRC check)"}


def cmd_check_docs(a):
    folder = Path(a.folder)
    bad = 0
    for p in sorted(folder.iterdir()):
        if p.suffix.lower() != ".pdf":
            continue
        r = classify_pdf(p)
        flag = [n for n in ("mrc", "jbig2") if r[n]]
        if flag:
            bad += 1
        print(f"{'FLATTEN ' if flag else 'ok      '}{p.name}  {', '.join(f.upper() for f in flag)}")
    print(f"\n{bad} document(s) need flattening (batch extraction returns mostly-empty fields on these)."
          if bad else "\nNo MRC or JBIG2 documents found.")
    return 0


def cmd_flatten(a):
    pdftoppm = shutil.which("pdftoppm")
    try:
        import img2pdf
    except ImportError:
        img2pdf = None
    if not pdftoppm or img2pdf is None:
        sys.exit("flatten needs poppler (pdftoppm) and `pip install img2pdf`.")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([pdftoppm, "-r", str(a.dpi), "-png", a.src, os.path.join(tmp, "p")], check=True)
        pages = sorted(Path(tmp).glob("p*.png"))
        Path(a.dst).write_bytes(img2pdf.convert([str(p) for p in pages]))
    print(f"flattened {len(pages)} page(s) at {a.dpi} dpi -> {a.dst}")
    return 0


# ------------------------------------------------------------------ Control Room commands

def cmd_domains(a):
    for d in da_api.list_domains(client()):
        print(f"{d['id']}  {d['name']}{'' if d['system'] else '  (custom)'}")
    return 0


def cmd_list_li(a):
    for o in da_api.list_learning_instances(client()):
        print(f"{o['value']}  {o['label']}")
    return 0


def cmd_validate(a):
    c = client()
    v = da_api.validate_dw(c, a.file)
    print(f"name={v.get('learningInstanceName')}  isNew={v.get('isNew')} ({'would CREATE' if v.get('isNew') else 'would UPDATE'})"
          f"  cloud={v.get('isCloudExtraction')}  domainId={v.get('domainId')}")
    conns = v.get("daModelConnections", [])
    if conns:
        print("model connections:", ", ".join(f"{m['name']} ({m['model']['displayName']})" for m in conns))
    return 0


def cmd_model_connection(a):
    """Switch a .dw between the AAI-hosted model (default) and one of the tenant's model connections. The list comes
    from GET /cognitive/v3/modelconnection/da/list (what the import dialog shows)."""
    li, meta, clusters = da_li.read_dw(a.file)
    if a.clear:
        da_li.set_model_connection(li, None, a.genai)
    else:
        conns = da_api.list_da_model_connections(client())
        if not a.name:
            for m in conns:
                c = da_li.connection_from_validate(m)
                print(f"{c['name']}  ({c['vendor']} {c['model']})")
            if not conns:
                print("(this Control Room offers no model connections for Document Automation)")
            return 0
        match = [m for m in conns if (m.get("name") or m.get("modelConnectionName")) == a.name]
        if not match:
            raise da_li.LIError(f"no model connection named {a.name!r}; run without --name to list them")
        was_cloud = bool(li.get("isCloudExtraction"))
        da_li.set_model_connection(li, da_li.connection_from_validate(match[0]), task_bot=a.task_bot)
        if was_cloud:
            print("extraction mode switched from cloud to task bot (model connections cannot use cloud extraction)")
    da_li.write_dw(a.file, li, clusters, meta)
    print(da_li.summarize(li, clusters))
    return 0


def cmd_import(a):
    li_doc, _meta, li_clusters = da_li.read_dw(a.file)
    problems = da_li.check_li(li_doc, li_clusters)
    if problems:
        print("Fix before importing:\n  " + "\n  ".join(problems))
        return 1
    c = client()
    v = da_api.validate_dw(c, a.file)
    name = v.get("learningInstanceName")
    mode = "CREATE a new learning instance (and its Document Workspace Process, bots and form)" if v.get("isNew") \
        else "UPDATE the existing learning instance (feedback MERGE)"
    confirm(c, f"{mode}: {name}", a.yes)
    da_api.import_dw(c, v, genai_provider=li_doc.get("genaiProvider"))
    # The import answers 204 even when the Control Room later rejects the file (seen with a model-connection
    # instance), so only report success once the instance is actually listed.
    li = None
    for _ in range(int(a.wait / 5) + 1):
        li = da_api.find_li(c, name)
        if li or not v.get("isNew"):
            break
        time.sleep(5)
    if v.get("isNew") and not li:
        print(f"Import of {name} was ACCEPTED (HTTP 204) but the learning instance has not appeared after {a.wait}s. "
              "It most likely failed after the upload: check the Control Room notifications for the reason, then "
              "run: status " + name, file=sys.stderr)
        return 3
    print(f"imported {name}" + (f" (id {li['value']})" if li else ""))
    p = da_api.find_process(c, name)
    print(f"process: {p['path'] if p else 'not found yet (give it a few seconds, then run: status ' + name + ')'}")
    return 0


def _spec_from_args(a) -> dict:
    """The build spec from --spec (a JSON file) with any of --name/--domain/--genai/--ocr/--on-prem/--fields/--columns on top."""
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8")) if getattr(a, "spec", None) else {}
    for key in ("name", "domain", "genai", "ocr", "fields", "columns"):
        if getattr(a, key, None):
            spec[key] = getattr(a, key)
    if getattr(a, "on_prem", False):
        spec["on_prem"] = True
    return spec


def _li_for_create(a):
    """(li dict, clusters, label): from a .dw when a file is given, otherwise built in memory from the spec options."""
    if a.file:
        li_doc, _meta, clusters = da_li.read_dw(a.file)
        return li_doc, clusters, a.file
    base = da_li.read_dw(a.base)[0] if getattr(a, "base", None) else None
    return da_li.li_from_spec(_spec_from_args(a), base), {}, "(built in memory)"


def cmd_check(a):
    if a.file and a.file.lower().endswith(".dw"):
        return da_li._cli(["check", a.file])
    li_doc, clusters, _ = _li_for_create(a)
    problems = da_li.check_li(li_doc, clusters)
    print("OK" if not problems else "\n".join(problems))
    return 1 if problems else 0


def cmd_create(a):
    """Create a NEW learning instance by calling the same API the Control Room wizard calls. The instance comes from a
    built file or, with no file, from --name/--genai (and optionally --spec) built in memory. Nothing is uploaded and
    nothing is polled; it also makes the Test Mode process set, which an import does not."""
    li_doc, li_clusters, source = _li_for_create(a)
    problems = da_li.check_li(li_doc, li_clusters)
    if problems:
        print("Fix before creating:\n  " + "\n  ".join(problems))
        return 1
    body = da_li.to_create_body(li_doc)
    c = client()
    if not da_api.name_available(c, body["name"]):
        print(f"A learning instance named {body['name']!r} already exists. Pick another name, or edit it with: update {body['name']}",
              file=sys.stderr)
        return 2
    confirm(c, f"CREATE a new learning instance (and its Document Workspace Process, bots, form and Test Mode copy): {body['name']}", a.yes)
    made = da_api.create_li(c, body)
    print(f"created {made.get('name', body['name'])} (id {made.get('id', '?')})")
    p = None
    for _ in range(int(a.wait / 5) + 1):
        p = da_api.find_process(c, body["name"])
        if p:
            break
        time.sleep(5)
    print(f"process: {p['path'] if p else 'not found yet (give it a few seconds, then run: status ' + body['name'] + ')'}")
    return 0


def cmd_update(a):
    """Edit an existing learning instance in place: read it, change the dict, check it, send it back. No file, no export."""
    changes = json.loads(Path(a.spec).read_text(encoding="utf-8")) if a.spec else {}
    if a.genai:
        changes["genai"] = a.genai
    if a.enable:
        changes["enable"] = list(changes.get("enable", [])) + [x.strip() for x in a.enable.split(",") if x.strip()]
    if a.disable:
        changes["disable"] = list(changes.get("disable", [])) + [x.strip() for x in a.disable.split(",") if x.strip()]
    if not changes:
        sys.exit("nothing to change: give --spec, --genai, --enable or --disable")
    c = client()
    found = da_api.find_li(c, a.name)
    if not found:
        sys.exit(f"no learning instance named {a.name!r}")
    li = da_api.get_li(c, found["value"])
    done = da_li.apply_changes(li, changes)
    problems = da_li.check_li(da_li.li_to_update_body(li))      # the lint reads the flat ids, which a read-back lacks
    if problems:
        print("Fix before updating:\n  " + "\n  ".join(problems))
        return 1
    confirm(c, f"UPDATE learning instance {a.name!r} in place: " + "; ".join(done) +
            ". Trained fingerprints and corrections are only confirmed safe for an untrained instance: export first if it has validations.",
            a.yes)
    da_api.update_li(c, found["value"], li)
    after = da_api.get_li(c, found["value"])
    print(f"updated {a.name} (version {after.get('learningInstanceVersion')}, vendor {after.get('genaiProvider')})")
    p = da_api.find_process(c, a.name)
    print(f"process: {p['path'] if p else 'NOT FOUND'}")
    return 0


def cmd_extractor_bot(a):
    """Create the Windows TaskBot that takes a document and a learning instance NAME and returns the extracted JSON."""
    c = client()
    confirm(c, f"CREATE a Windows TaskBot {a.name!r} in {a.folder!r} that extracts a document through a learning instance "
               "(Document-Extraction runs on Windows Bot Agents only)", a.yes)
    path = da_extract_bot.create_extractor_bot(c, a.name, a.folder)
    print(f"created {path}")
    return 0


def cmd_status(a):
    c = client()
    li = da_api.find_li(c, a.name)
    print(f"learning instance: {li['value'] if li else 'NOT FOUND'}")
    p = da_api.find_process(c, a.name)
    if p:
        print(f"process: id={p.get('id')} path={p.get('path')}")
        print(f"uri: {da_api.process_uri(a.name)}")
    else:
        print("process: NOT FOUND")
    return 0


def cmd_process(a):
    c = client()
    docs = da_api.discover_documents(a.documents, a.files)
    if not da_api.find_process(c, a.li):
        sys.exit(f"no generated process for {a.li!r}; import the learning instance first")
    out = a.output_folder if a.output_folder.endswith(("\\", "/")) else a.output_folder + "\\"
    confirm(c, f"start {len(docs)} live run(s) of process {a.li!r}; output on the device that runs it: {out}", a.yes)
    if a.no_publish:
        print("publish: skipped (--no-publish)")
    else:
        print(f"publish: {da_api.ensure_published(c, a.li, force=a.publish)}")
    for d in docs:
        r = da_api.start_run(c, a.li, d, out)
        print(f"{d.name}: started id={r.get('id')} activityUuid={r.get('activityUuid')}")
    print(f"\nResults land in {out}Success\\ and {out}Invalid\\ on the run device. There is no completion API; "
          "check the folder, then run compare.")
    return 0


def cmd_request_export(a):
    c = client()
    li = da_api.find_li(c, a.name)
    if not li:
        sys.exit(f"no learning instance named {a.name!r}")
    print(da_api.request_export(c, li["value"]))
    return 0


def cmd_delete_li(a):
    c = client()
    li = da_api.find_li(c, a.name)
    if not li:
        sys.exit(f"no learning instance named {a.name!r}")
    confirm(c, f"DELETE learning instance {a.name!r} and its generated process folder (irreversible)", a.yes)
    da_api.delete_li(c, li["value"])
    print("deleted")
    return 0


def _add_spec_options(p) -> None:
    p.add_argument("--name")
    p.add_argument("--genai", choices=("Open_AI", "Gemini", "Anthropic"),
                   help="vendor of the AAI-hosted model (ask the user; no safe default)")
    p.add_argument("--domain")
    p.add_argument("--ocr", help="abbyy, google, or an engine UUID")
    p.add_argument("--on-prem", action="store_true", help="task bot / on-prem extraction (default: cloud)")
    p.add_argument("--fields", help="comma-separated built-in field names")
    p.add_argument("--columns", help="comma-separated built-in column names")
    p.add_argument("--spec", help="JSON file: any of name, domain, genai, ocr, fields, columns, custom_fields, "
                                  "custom_columns, table_prompt, description")
    p.add_argument("--base", help="an existing .dw whose domain constants to reuse (needed outside the Invoice domain)")


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["build-li"]:       # pass-through commands keep their own option parsers
        try:
            return da_li._cli(["build"] + argv[1:])
        except da_li.LIError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
    if argv[:1] == ["compare"]:
        return da_compare.main(argv[1:])
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("domains").set_defaults(fn=cmd_domains)
    sub.add_parser("list-li").set_defaults(fn=cmd_list_li)
    sub.add_parser("build-li", help="same options as scripts/da_li.py build")
    k = sub.add_parser("check", help="lint a .dw, or (no file) the instance --name/--genai/--spec would build")
    k.add_argument("file", nargs="?")
    _add_spec_options(k)
    k.set_defaults(fn=cmd_check)
    v = sub.add_parser("validate")
    v.add_argument("file")
    v.set_defaults(fn=cmd_validate)
    mc = sub.add_parser("model-connection", help="list model connections, use one (--name), or go back to the "
                                                 "AAI-hosted model (--clear --genai VENDOR)")
    mc.add_argument("file")
    mc.add_argument("--name")
    mc.add_argument("--clear", action="store_true")
    mc.add_argument("--genai", choices=("Open_AI", "Gemini", "Anthropic"))
    mc.add_argument("--task-bot", action="store_true", help="switch a cloud-extraction instance to task bot extraction "
                    "(required for a model connection; cloud extraction only works with the AAI-hosted models)")
    mc.set_defaults(fn=cmd_model_connection)
    i = sub.add_parser("import")
    i.add_argument("file")
    i.add_argument("--yes", action="store_true")
    i.add_argument("--wait", type=int, default=90, help="seconds to wait for a new instance to appear (default 90; working imports appear within seconds)")
    i.set_defaults(fn=cmd_import)
    cr = sub.add_parser("create", help="create a NEW learning instance (the wizard's own API call, no upload); from a built .dw, "
                                       "or with no file from --name/--genai (+ --spec) built in memory")
    cr.add_argument("file", nargs="?")
    _add_spec_options(cr)
    cr.add_argument("--yes", action="store_true", help="the user has approved creating it in this Control Room")
    cr.add_argument("--wait", type=int, default=30, help="seconds to wait for the generated process to appear")
    cr.set_defaults(fn=cmd_create)
    u = sub.add_parser("update", help="edit an existing learning instance in place (vendor, enable/disable fields, custom fields, prompts)")
    u.add_argument("name")
    u.add_argument("--spec", help="JSON file: genai, enable, disable, custom_fields, custom_columns, prompts, table_prompt")
    u.add_argument("--genai", choices=("Open_AI", "Gemini", "Anthropic"))
    u.add_argument("--enable", help="comma-separated field/column names to switch on (e.g. vendor_name)")
    u.add_argument("--disable", help="comma-separated field/column names to switch off")
    u.add_argument("--yes", action="store_true")
    u.set_defaults(fn=cmd_update)
    eb = sub.add_parser("extractor-bot", help="create the Windows TaskBot that returns a document's extracted fields as JSON")
    eb.add_argument("--name", default="DA_Extractor")
    eb.add_argument("--folder", required=True, help="repository folder, e.g. Bots\\Claude")
    eb.add_argument("--yes", action="store_true")
    eb.set_defaults(fn=cmd_extractor_bot)
    s = sub.add_parser("status")
    s.add_argument("name")
    s.set_defaults(fn=cmd_status)
    cd = sub.add_parser("check-docs")
    cd.add_argument("folder")
    cd.set_defaults(fn=cmd_check_docs)
    f = sub.add_parser("flatten")
    f.add_argument("src")
    f.add_argument("dst")
    f.add_argument("--dpi", type=int, default=300)
    f.set_defaults(fn=cmd_flatten)
    p = sub.add_parser("process")
    p.add_argument("--li", required=True)
    p.add_argument("--documents", default="documents")
    p.add_argument("--files", nargs="+")
    p.add_argument("--output-folder", required=True, help="path on the device that runs the process")
    p.add_argument("--publish", action="store_true",
                   help="republish the generated process even if it is already published (after editing it)")
    p.add_argument("--no-publish", action="store_true", help="never publish; a never-published process then fails with 404")
    p.add_argument("--yes", action="store_true")
    p.set_defaults(fn=cmd_process)
    sub.add_parser("compare", help="same options as scripts/da_compare.py")
    e = sub.add_parser("request-export")
    e.add_argument("name")
    e.set_defaults(fn=cmd_request_export)
    d = sub.add_parser("delete-li")
    d.add_argument("name")
    d.add_argument("--yes", action="store_true")
    d.set_defaults(fn=cmd_delete_li)
    a = ap.parse_args(argv)
    try:
        return a.fn(a) or 0
    except (da_api.DAError, da_li.LIError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except requests.RequestException as exc:       # a timeout or dropped connection is not a bug to show a traceback for
        print(f"ERROR: the Control Room did not answer ({type(exc).__name__}). Nothing was lost; run the command again. "
              "If it was `update`, run `status NAME` first to see whether the change landed.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
