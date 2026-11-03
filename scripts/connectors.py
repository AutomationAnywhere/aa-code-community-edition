#!/usr/bin/env python3
"""connectors.py -- from an OpenAPI file to a published Control Room custom connector, and back again for changes.

  python3 scripts/connectors.py create  spec.yaml [--name N] [--description D] [--base-url U] [--icon logo.svg] [--auth bearer|none]
  python3 scripts/connectors.py test    ID "Get a post" id=3                                    # the editor's Test tab
  python3 scripts/connectors.py publish ID [--force]                                           # draft -> package, next version
  python3 scripts/connectors.py update  "Package name" spec.yaml                                # new draft of a published one
  python3 scripts/connectors.py list
  python3 scripts/connectors.py delete  ID [ID ...]                                             # drafts only

`publish` is visible to everyone who can see packages in the Control Room: run it only when the user has said to.
Uses the connection saved by onboarding; no secret is handled here. How it works and what was verified:
skills/build/references/custom-connectors.md.
"""
from __future__ import annotations
import argparse
import base64
import json
import os
import re
import sys
from urllib.parse import quote, urlencode

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts import connector_builder as cb  # noqa: E402


class ConnectorFlowError(Exception):
    """A step of the connector flow cannot go ahead; the message says what to change."""


def _version_key(v: str):
    parts = str(v).split(".")
    return tuple(int(p) for p in parts) if len(parts) == 3 and all(p.isdigit() for p in parts) else (-1,)


def _newest(rows: list) -> dict:
    return max(rows, key=lambda r: _version_key(r.get("packageVersion", "")))


def _svg_text(icon: dict) -> str:
    return base64.b64decode(icon["data"]).decode("utf-8")


def create_from_spec(client, spec_path: str, name: str = None, description: str = None, base_url: str = None,
                     icon: str = None, auth: str = None) -> dict:
    """Spec file -> a new DRAFT connector in the Control Room, then review what the Control Room actually stored."""
    spec = cb.load_spec(spec_path)
    doc = cb.connector_from_openapi(spec, name=name, description=description, base_url=base_url, icon=icon, auth=auth)
    logo = doc.pop("icon", None)
    row = client.create_connector(doc["name"], doc["description"], doc["baseUrl"]["raw"])
    try:
        client.save_connector(row["id"], doc)
        if logo:
            client.set_connector_icon(row["id"], logo["name"], _svg_text(logo))
    except Exception:
        client.delete_connectors([row["id"]])      # never leave an empty draft behind
        raise
    stored = client.get_connector_definition(row["id"])
    return {"id": row["id"], "name": doc["name"], "actions": len(doc["actions"]),
            "problems": cb.review_connector(stored), "notes": cb.spec_notes(spec, base_url, auth)}


def publish(client, connector_id, force: bool = False) -> dict:
    """Draft -> published package. The version is the newest existing one with its patch number raised (1.0.0 the first time)."""
    stored = client.get_connector_definition(connector_id)
    problems = cb.review_connector(stored)
    if problems and not force:
        raise ConnectorFlowError("Not publishing -- fix these first (or pass --force): " + " | ".join(problems))
    name = stored["name"]
    version = client.next_connector_version([p["packageVersion"] for p in client.list_package_versions(name)])
    client.publish_connector(connector_id, version)
    client.wait_for_connector_package(name, version)
    return {"name": name, "version": version}


def update_from_spec(client, package_name: str, spec_path: str, description: str = None, base_url: str = None,
                     icon: str = None, auth: str = None) -> dict:
    """Published connector + a new spec -> a draft (a copy of the newest published version) holding the new content.
    Publish it afterwards for the next version; the package keeps its name."""
    rows = client.list_package_versions(package_name)
    if not rows:
        raise ConnectorFlowError(f"{package_name!r} is not a published package.")
    spec = cb.load_spec(spec_path)
    draft = client.edit_published_connector(_newest(rows))
    doc = cb.connector_from_openapi(spec, name=package_name, description=description, base_url=base_url, icon=icon, auth=auth)
    logo = doc.pop("icon", None)
    if not logo:                                   # keep the published logo
        doc["icon"] = client.get_connector_definition(draft["id"]).get("icon")
    client.save_connector(draft["id"], doc)
    if logo:
        client.set_connector_icon(draft["id"], logo["name"], _svg_text(logo))
    stored = client.get_connector_definition(draft["id"])
    return {"id": draft["id"], "name": package_name, "problems": cb.review_connector(stored), "notes": cb.spec_notes(spec, base_url, auth),
            "next_version": client.next_connector_version([r["packageVersion"] for r in rows])}


# ------------------------------------------------------------------ testing an action before publishing

def _attributes(action: dict) -> dict:
    return {p["type"]: p["attribute"] for p in action.get("params", [])}


def _find(items: list, key: str):
    want = re.sub(r"[^a-z0-9]", "", key.lower())
    return next((i for i in items if re.sub(r"[^a-z0-9]", "", i["name"].lower()) == want), None)


def _number(attr: dict, value):
    if (attr.get("value") or {}).get("type") == "NUMBER" and isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            try:
                return float(value)
            except ValueError:
                return value
    return value


def _set_at(body, trail: list, value) -> None:
    for key in trail[:-1]:
        body = body.setdefault(key, {})
    body[trail[-1]] = value


def build_test_call(definition: dict, action_name: str, inputs: dict) -> dict:
    """The HTTP call the editor's Test tab would make for `action_name`: {method, url, headers, body}. `inputs` use the
    API's field names, as the connector shows them (id, userId, title, ...)."""
    actions = definition.get("actions", [])
    action = next((a for a in actions if a["name"].lower() == action_name.lower()), None)
    if action is None:
        raise ConnectorFlowError(f"No action {action_name!r}; the connector has: " + ", ".join(a["name"] for a in actions))
    groups = _attributes(action)
    body_vars = [(v["path"], v["attribute"]) for v in (action.get("request") or {}).get("raw", {}).get("variables", [])]
    given = {re.sub(r"[^a-z0-9]", "", str(k).lower()): v for k, v in inputs.items()}
    used = set()

    def value_of(attr):
        key = re.sub(r"[^a-z0-9]", "", attr["name"].lower())
        if key in given:
            used.add(key)
            return True, _number(attr, given[key])
        return False, None

    for attr in list(groups.get("PATH_PARAM", [])) + list(groups.get("QUERY_PARAM", [])) + [a for _, a in body_vars]:
        if attr.get("optional") is False and not value_of(attr)[0]:
            raise ConnectorFlowError(f"{action['name']!r} needs a value for {attr['name']!r}.")

    uri = action["uri"]
    for attr in groups.get("PATH_PARAM", []):
        found, v = value_of(attr)
        uri = uri.replace("{" + attr["name"] + "}", quote(str(v), safe="")) if found else uri
    query = [(a["name"], v) for a in groups.get("QUERY_PARAM", []) for found, v in [value_of(a)] if found]
    url = definition["baseUrl"]["raw"].rstrip("/") + uri + (("?" + urlencode(query)) if query else "")

    headers = {}
    for h in groups.get("HEADERS", []):
        found, v = value_of(h)
        if found:
            headers[h["name"]] = str(v)
        elif not h.get("requiredInput") and (h.get("value") or {}).get("string"):
            headers[h["name"]] = h["value"]["string"]

    body = None
    if action.get("request"):
        body = json.loads(action["request"]["raw"]["body"] or "{}")
        for path, attr in body_vars:
            found, v = value_of(attr)
            if found:
                _set_at(body, re.findall(r'\["((?:[^"\\]|\\.)*)"\]', path), v)
        body = json.dumps(body, separators=(",", ":"))

    unknown = [k for k in inputs if re.sub(r"[^a-z0-9]", "", str(k).lower()) not in used]
    if unknown:
        known = [a["name"] for k in ("PATH_PARAM", "QUERY_PARAM") for a in groups.get(k, [])] + [a["name"] for _, a in body_vars]
        raise ConnectorFlowError(f"{action['name']!r} has no input {unknown[0]!r}; its inputs are: {', '.join(known) or 'none'}.")
    return {"method": action["method"], "url": url, "headers": headers, "body": body}


def run_test(client, connector_id, action_name: str, inputs: dict) -> dict:
    call = build_test_call(client.get_connector_definition(connector_id), action_name, inputs)
    return client.test_connector_action(connector_id, call["method"], call["url"], call["headers"], call["body"])


# ------------------------------------------------------------------ command line

def _report(out: dict) -> None:
    for n in out.get("notes", []):
        print("note:", n)
    for p in out.get("problems", []):
        print("problem:", p)


def main(argv=None, client=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("create"); s.add_argument("spec"); s.add_argument("--name"); s.add_argument("--description"); s.add_argument("--base-url")
    s.add_argument("--icon", help="SVG logo file"); s.add_argument("--auth", choices=("bearer", "none"), help="bearer: the bot supplies an OAuth token itself; none: no authentication")
    s = sub.add_parser("test"); s.add_argument("id"); s.add_argument("action"); s.add_argument("inputs", nargs="*", help="field=value")
    s = sub.add_parser("publish"); s.add_argument("id"); s.add_argument("--force", action="store_true")
    s = sub.add_parser("update"); s.add_argument("package"); s.add_argument("spec"); s.add_argument("--description"); s.add_argument("--base-url")
    s.add_argument("--icon"); s.add_argument("--auth", choices=("bearer", "none"))
    sub.add_parser("list")
    s = sub.add_parser("delete"); s.add_argument("ids", nargs="+")
    a = ap.parse_args(argv)
    try:
        if client is None:
            from scripts.aa_client import AAClient
            client = AAClient.from_config()
        if a.cmd == "create":
            out = create_from_spec(client, a.spec, a.name, a.description, a.base_url, a.icon, a.auth)
            print(f"draft created: id={out['id']} name={out['name']!r} actions={out['actions']}")
            _report(out)
            return 1 if out["problems"] else 0
        if a.cmd == "test":
            pairs = dict(i.split("=", 1) for i in a.inputs)
            r = run_test(client, a.id, a.action, pairs)
            print(f"status {r.get('apiResponseCode')}\n{r.get('apiResponse', '')}")
        elif a.cmd == "publish":
            out = publish(client, a.id, force=a.force)
            print(f"published {out['name']!r} version {out['version']}")
        elif a.cmd == "update":
            out = update_from_spec(client, a.package, a.spec, a.description, a.base_url, a.icon, a.auth)
            print(f"draft {out['id']} holds the new content; publish it as {out['next_version']}")
            _report(out)
            return 1 if out["problems"] else 0
        elif a.cmd == "list":
            for r in client.list_connectors():
                print(f"{r['id']}  {r['status']:<6} {r.get('actions', '?')} actions  {r['name']}")
        elif a.cmd == "delete":
            client.delete_connectors([int(i) for i in a.ids])
            print("deleted", ", ".join(a.ids))
    except (ConnectorFlowError, cb.ConnectorError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except Exception as e:
        from scripts.aa_client import ConnectorApiError
        if isinstance(e, ConnectorApiError):
            print(f"error: {e}", file=sys.stderr)
            return 2
        raise
    return 0


if __name__ == "__main__":
    sys.exit(main())
