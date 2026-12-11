#!/usr/bin/env python3
"""connector_builder.py -- turn an OpenAPI 3 file into a Control Room custom connector document, ready for reuse.

A custom connector is a package-like wrapper around a REST API: each action is one HTTP call. The Control Room editor can
import an OpenAPI file itself, but its import (found by running it, see tests/fixtures/connectors/) leaves jobs undone
that matter once many people use the connector:

  * the base URL keeps a trailing slash, so every call goes to  https://host//path
  * Accept / Content-Type become inputs every bot author must fill in -- they are fixed values, so they are hard coded here
  * every body field is optional even when the spec requires it -- required fields are mandatory here
  * body fields get no description
  * nothing is mapped from the response, so later steps cannot pick out a field -- fields (and lists) are mapped here

The result is the JSON the editor saves (PUT /acf/v1/connector/update/{id}); AAClient.save_connector() sends it.

  python3 scripts/connector_builder.py build  spec.yaml > connector.json    # YAML needs PyYAML; JSON always works
  python3 scripts/connector_builder.py review connector.json                # check any connector document
"""
from __future__ import annotations
import base64
import html
import json
import os
import re
import sys
from xml.etree import ElementTree

NAME_LIMIT = 50           # editor: "Maximum = 50 characters"
DESCRIPTION_LIMIT = 255   # editor: "Maximum = 255 characters"
LABEL_LIMIT = 40          # editor: "Maximum = 40 characters"
ICON_LIMIT = 100_000      # editor: "Image must be less than 100KB. Supported file type: .svg"
_METHODS = ("get", "post", "put", "patch", "delete")
_SKIPPED_METHODS = ("head", "options", "trace")
_JSON_TYPE = re.compile(r"^application/(.+\+)?json", re.I)
_SCALAR_KIND = {"integer": "NUMBER", "number": "NUMBER", "boolean": "BOOLEAN", "string": "STRING"}
_PLACEHOLDER = {"NUMBER": 0, "BOOLEAN": False, "STRING": ""}


class ConnectorError(ValueError):
    """The spec cannot be turned into a connector; the message says what to change."""


# ------------------------------------------------------------------ reading the spec

def _yaml():
    """PyYAML if it can be imported, also from the plugin's private environment (where install-deps puts packages on
    Homebrew/Debian Pythons); None when it is not installed."""
    try:
        import yaml
        return yaml
    except ImportError:
        pass
    try:
        from scripts._deps import use_private_site_packages
        if use_private_site_packages():
            import importlib
            importlib.invalidate_caches()
            import yaml
            return yaml
    except Exception:
        pass
    return None


def load_spec(source: str) -> dict:
    """An OpenAPI document from a file path or from its text (JSON, or YAML when PyYAML is installed)."""
    text = open(source, encoding="utf-8").read() if os.path.isfile(source) else source
    text = text.lstrip("﻿")
    try:
        if text.lstrip().startswith("{"):
            return json.loads(text)
        yaml = _yaml()
        if yaml is None:
            raise ConnectorError("This spec is YAML and PyYAML is not installed. Install it (python3 -m pip install pyyaml; on a "
                                 "Homebrew/Debian Python use ~/.aa-code-ce/venv/bin/pip install pyyaml), "
                                 "or convert the spec to JSON.")
        return yaml.safe_load(text)
    except ConnectorError:
        raise
    except Exception as e:  # json / yaml syntax errors
        raise ConnectorError(f"Could not read the spec: {e}") from e


def _deref(spec: dict, node, seen: tuple = ()):
    """Follow local $refs. A reference already being followed returns None (a schema that contains itself)."""
    while isinstance(node, dict) and "$ref" in node:
        ref = node["$ref"]
        if not ref.startswith("#/"):
            raise ConnectorError(f"Only references inside the file are supported, not {ref!r}.")
        if ref in seen:
            return None
        seen += (ref,)
        target = spec
        for part in ref[2:].split("/"):
            part = part.replace("~1", "/").replace("~0", "~")
            if not isinstance(target, dict) or part not in target:
                raise ConnectorError(f"The reference {ref!r} points at something that is not in the file ({part!r}).")
            target = target[part]
        node = target
    return node


def _schema(spec: dict, node, seen: tuple = ()):
    """A schema with $refs followed and allOf merged; anyOf/oneOf use their first option. None for a cycle."""
    if isinstance(node, dict) and "$ref" in node:
        ref = node["$ref"]
        if ref in seen:
            return None
        seen += (ref,)
    node = _deref(spec, node)
    if not isinstance(node, dict):
        return None
    if "allOf" in node:
        merged = {k: v for k, v in node.items() if k != "allOf"}
        props, req = dict(merged.get("properties") or {}), list(merged.get("required") or [])
        for part in node["allOf"]:
            part = _schema(spec, part, seen) or {}
            props.update(part.get("properties") or {})
            req += part.get("required") or []
            for k, v in part.items():
                merged.setdefault(k, v)
        merged["properties"], merged["required"], merged["type"] = props, req, merged.get("type") or "object"
        return merged
    for key in ("oneOf", "anyOf"):
        if node.get(key):
            return _schema(spec, node[key][0], seen)
    return node


# ------------------------------------------------------------------ text that fits the editor

def tidy(text, limit: int = DESCRIPTION_LIMIT) -> str:
    """Plain text from a spec description (many are HTML), cut to `limit` at the end of a sentence, else at a word."""
    t = re.sub(r"<[^>]+>", " ", html.unescape(str(text or "")))
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) <= limit:
        return t
    cut = t[:limit]
    end = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
    if end >= limit * 0.4:
        return cut[:end + 1]
    if cut.endswith("."):
        return cut
    return cut[:limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:") + "\u2026"


# ------------------------------------------------------------------ attributes (the shapes the editor saves)

def _kind(schema: dict) -> str:
    t = schema.get("type")
    if t == "array":
        return "LIST"
    return _SCALAR_KIND.get(t, "STRING")


def _value(kind: str, default=None) -> dict:
    if kind == "STRING":
        return {"type": "STRING", "string": default if default is not None else ""}
    if kind == "NUMBER":
        return {"type": "NUMBER", "number": default if default is not None else 0}
    if kind == "BOOLEAN":
        return {"type": "BOOLEAN", "boolean": default if default is not None else False}
    return {"type": "LIST"}


def _input(name: str, kind: str, description: str, mandatory: bool, label: str = None, default=None) -> dict:
    """A value the bot author supplies. `optional: False` is what the editor's "mandatory: Yes" saves."""
    return {"name": name, "label": (label or name)[:LABEL_LIMIT], "description": tidy(description) or f"Value for '{name}'.",
            "requiredInput": True, "optional": not mandatory, "value": _value(kind, default), "secure": False}


def _fixed(name: str, value: str) -> dict:
    """A header with a fixed value. Exactly what the editor saves for "Value will be: Hard coded"."""
    return {"name": name, "requiredInput": False, "label": None, "description": None, "optional": False,
            "value": {"type": "STRING", "string": value}, "secure": False, "disabled": False}


def _output(name: str, kind: str, description: str = "") -> dict:
    return {"name": name, "label": name[:LABEL_LIMIT], "description": tidy(description), "requiredInput": True, "optional": True,
            "value": {"type": kind}}


# ------------------------------------------------------------------ walking a schema

def _sample(spec: dict, schema, seen: tuple = (), depth: int = 0):
    """A sample value: the spec's example/default/first enum value, else a typed placeholder."""
    s = _schema(spec, schema)
    if s is None or depth > 8:
        return None
    for key in ("example", "default"):
        if key in s:
            return s[key]
    if s.get("enum"):
        return s["enum"][0]
    t = s.get("type") or ("object" if s.get("properties") else "string")
    if t == "object":
        ref = schema.get("$ref") if isinstance(schema, dict) else None
        if ref and ref in seen:
            return None
        return {k: _sample(spec, v, seen + ((ref,) if ref else ()), depth + 1) for k, v in (s.get("properties") or {}).items()}
    if t == "array":
        item = _sample(spec, s.get("items") or {}, seen, depth + 1)
        return [] if item is None else [item]
    return _PLACEHOLDER[_SCALAR_KIND.get(t, "STRING")]


def _leaves(spec: dict, schema, trail: tuple = (), mandatory: bool = True, seen: tuple = ()):
    """(path keys, leaf schema, mandatory) for every mappable leaf: scalars, and arrays as one LIST leaf.
    An object with no declared fields is not mappable (its content stays in the raw body)."""
    s = _schema(spec, schema)
    if s is None:
        return
    if len(trail) > 8:
        return
    t = s.get("type") or ("object" if s.get("properties") else "string")
    if t == "object":
        ref = schema.get("$ref") if isinstance(schema, dict) else None
        if ref and ref in seen:
            return
        required = set(s.get("required") or [])
        for key, sub in (s.get("properties") or {}).items():
            yield from _leaves(spec, sub, trail + (key,), mandatory and key in required, seen + ((ref,) if ref else ()))
    elif trail:
        yield trail, s, mandatory


def _jsonpath(trail: tuple) -> str:
    return "$" + "".join('["%s"]' % k.replace('"', '\\"') for k in trail)


def _names(leaves: list) -> list:
    """The editor names a nested field by its last key; where two fields would share a name, join the whole path instead."""
    last = [t[-1] for t, _, _ in leaves]
    return [t[-1] if last.count(t[-1]) == 1 else "_".join(t) for t, _, _ in leaves]


def _json_media(content: dict):
    for media, body in (content or {}).items():
        if _JSON_TYPE.match(media):
            return media, body
    return None, None


# ------------------------------------------------------------------ one operation -> one action

def _humanize(text: str) -> str:
    words = re.sub(r"[_\-\s]+", " ", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text)).strip().lower()
    return words[:1].upper() + words[1:]


def _action_name(op: dict, method: str, path: str) -> str:
    if op.get("summary"):
        name = op["summary"].strip()
    elif op.get("operationId"):
        name = _humanize(op["operationId"])
    else:
        name = _humanize(f"{method} " + " ".join(re.findall(r"[A-Za-z0-9]+", path)))
    return name[:NAME_LIMIT]


def _parameters(spec: dict, path_item: dict, op: dict) -> list:
    merged = {}
    for raw in (path_item.get("parameters") or []) + (op.get("parameters") or []):
        p = _deref(spec, raw)
        if isinstance(p, dict) and p.get("name"):
            merged[(p["name"], p.get("in"))] = p
    return list(merged.values())


def _build_action(spec: dict, path: str, path_item: dict, method: str, op: dict, name: str) -> dict:
    groups = {"PATH_PARAM": [], "QUERY_PARAM": [], "HEADERS": []}
    for p in _parameters(spec, path_item, op):
        kind_of = {"path": "PATH_PARAM", "query": "QUERY_PARAM", "header": "HEADERS"}.get(p.get("in"))
        if kind_of is None:
            continue
        mandatory = bool(p.get("required")) or p.get("in") == "path"
        default = (_schema(spec, p.get("schema")) or {}).get("default")
        groups[kind_of].append(_input(p["name"], "STRING", p.get("description"), mandatory,
                                      default=None if default is None else str(default)))

    action = {"name": name, "description": tidy(op.get("description") or op.get("summary")),
              "method": method.upper(), "uri": path, "params": []}

    body_media, body = _json_media((_deref(spec, op.get("requestBody")) or {}).get("content"))
    if body_media:
        schema = (body or {}).get("schema") or {}
        leaves = list(_leaves(spec, schema))
        variables = []
        for (trail, leaf, mandatory), nm in zip(leaves, _names(leaves)):
            attr = _input(nm, _kind(leaf), leaf.get("description"), mandatory)
            variables.append({"path": _jsonpath(trail), "attribute": attr})
        sample = _sample(spec, schema)
        action["request"] = {"type": "RAW", "raw": {"body": json.dumps(sample, separators=(",", ":")), "variables": variables}}
        groups["HEADERS"].insert(0, _fixed("Content-Type", body_media))

    ok = next((c for c in sorted((op.get("responses") or {}), key=str) if str(c).startswith("2")), None)
    media, resp = _json_media((_deref(spec, (op.get("responses") or {}).get(ok)) or {}).get("content")) if ok else (None, None)
    if media:
        groups["HEADERS"].append(_fixed("Accept", media))
        schema = (resp or {}).get("schema") or {}
        s = _schema(spec, schema) or {}
        sample = _sample(spec, schema)
        if s.get("type") == "array":
            variables = [{"path": "", "attribute": _output("list", "LIST", s.get("description") or "")}]
        else:
            leaves = list(_leaves(spec, schema))
            variables = [{"path": _jsonpath(t), "attribute": _output(nm, _kind(leaf), leaf.get("description"))}
                         for (t, leaf, _), nm in zip(leaves, _names(leaves))]
        if variables:
            action["response"] = {"body": json.dumps(sample, separators=(",", ":")), "variables": variables}

    action["params"] = [{"type": k, "attribute": v} for k, v in groups.items() if v]
    action["error"] = {"hasError": False}
    return action


# ------------------------------------------------------------------ authentication (the documents the editor saves)

_NO_ERROR = {"hasError": False, "errors": []}


def _security_schemes(spec: dict) -> list:
    """(key, scheme, scopes) for every scheme the spec says is used, in the order the spec lists them."""
    schemes = (spec.get("components") or {}).get("securitySchemes") or {}
    requirements = list(spec.get("security") or [])
    for item in (spec.get("paths") or {}).values():
        for op in (item or {}).values():
            if isinstance(op, dict):
                requirements += op.get("security") or []
    found = {}
    for req in requirements:
        for key, scopes in req.items():
            if key in schemes:
                found.setdefault(key, [])
                found[key] += [x for x in (scopes or []) if x not in found[key]]
    return [(k, _deref(spec, schemes[k]), v) for k, v in found.items()]


def _bearer_auth() -> dict:
    # The prefix has no trailing space: the Control Room puts one between the prefix and the value itself.
    return {"authType": "API_KEY", "apiAuth": {"location": "HEADER", "header": [{"keyName": "Authorization", "prefix": "Bearer"}]},
            "error": dict(_NO_ERROR)}


def _client_credentials_auth(flow: dict, scopes: list, base: str):
    """OAuth 2 client credentials as a Custom authentication step: the token request, then the token sent as a Bearer header.
    The token endpoint wants Authorization: Basic base64(id:secret); no bot command computes base64, so that header is a
    secured input (a vault credential that already holds the whole header value)."""
    token_url = flow.get("tokenUrl") or ""
    if not token_url.startswith(base + "/"):
        return None, f"The token URL {token_url} is not on the connector's own host ({base}), and a connector's authentication can only call its own host."
    scope = " ".join(scopes or list((flow.get("scopes") or {}))[:1])
    header = {"name": "Authorization", "label": "Basic authorization", "requiredInput": True, "optional": False,
              "description": "The whole header value, 'Basic ' plus base64 of 'client id:client secret'. Keep it in the Credential Vault.",
              "value": {"type": "STRING", "string": ""}, "location": "UNKNOWN_LOCATION", "prefix": "", "secure": True, "disabled": False}
    form = [{**_fixed(k, v), "label": "", "description": ""} for k, v in [("grant_type", "client_credentials")] + ([("scope", scope)] if scope else [])]
    token = {"name": "Authorization", "label": "access_token", "description": "", "requiredInput": True, "optional": True,
             "value": {"type": "STRING", "string": ""}, "location": "HEADER", "prefix": "Bearer", "secure": False, "disabled": False}
    return {"authType": "CUSTOM", "error": dict(_NO_ERROR), "customAuth": {
        "method": "POST", "uri": token_url[len(base):], "params": [{"type": "HEADERS", "attribute": [header]}],
        "request": {"type": "FORM_URLENCODED", "formUrlEncoded": {"attributes": form}},
        "response": {"body": '{"access_token":"","expires_in":0,"token_type":""}', "variables": [{"path": '$["access_token"]', "attribute": token}]}}}, None


def _authentication(spec: dict, base: str, auth: str = None):
    """(authAction or None, note or None) for the spec's first usable security scheme. auth="bearer" sends an OAuth 2 spec's
    token as a Bearer header the bot provides, instead of fetching it; auth="none" leaves authentication off."""
    if auth == "none":
        return None, None
    for key, s, scopes in _security_schemes(spec):
        kind, scheme = s.get("type"), str(s.get("scheme", "")).lower()
        if kind == "apiKey" and s.get("in") == "header":
            return {"authType": "API_KEY", "apiAuth": {"location": "HEADER", "header": [{"keyName": s["name"], "prefix": ""}]},
                    "error": dict(_NO_ERROR)}, None
        if kind == "http" and scheme == "bearer" or kind == "oauth2" and auth == "bearer":
            return _bearer_auth(), None
        flow = (s.get("flows") or {}).get("clientCredentials")
        if kind == "oauth2" and flow:
            doc, note = _client_credentials_auth(flow, scopes, base)
            if doc:
                return doc, None
            return None, f"The spec requires OAuth 2.0 ({key}). Authentication is not generated: {note} Turn on Authentication in the connector editor and choose the matching type."
        what = {"apiKey": f"an API key in the {s.get('in')} named {s.get('name')}", "http": f"HTTP {scheme} authentication",
                "oauth2": "OAuth 2.0 (no client credentials flow)", "openIdConnect": "OpenID Connect"}.get(kind, kind)
        return None, f"The spec requires {what} ({key}). Authentication is not generated: turn on Authentication in the connector editor and choose the matching type."
    return None, None


# ------------------------------------------------------------------ the logo

# Checked first, on the text as given (only the leading <?xml ...?> declaration has been removed).
_UNSAFE_XML = [(r"<!\s*DOCTYPE", "a DOCTYPE declaration"), (r"<!\s*ENTITY", "an ENTITY declaration"),
               (r"<\?", "an XML processing instruction")]
_UNSAFE_SVG = [(r"<\s*script", "script"), (r"<\s*foreignObject", "foreignObject"), (r"\son\w+\s*=", "onload"),
               (r"""(?:xlink:)?href\s*=\s*["'](?!#)""", "external reference")]


def _svg_box(svg: str):
    head = re.search(r"<svg\b[^>]*>", svg, re.S).group(0)
    box = re.search(r'viewBox\s*=\s*"\s*([-\d.eE]+)[ ,]+([-\d.eE]+)[ ,]+([-\d.eE]+)[ ,]+([-\d.eE]+)', head)
    if box:
        x, y, w, h = (float(v) for v in box.groups())
        return x, y, w, h
    w, h = (re.search(rf'\b{k}\s*=\s*"([\d.]+)', head) for k in ("width", "height"))
    if not (w and h):
        raise ConnectorError("The SVG has no viewBox and no width/height, so it cannot be fitted to a square.")
    return 0.0, 0.0, float(w.group(1)), float(h.group(1))


def icon_from_svg(source: str, name: str = None) -> dict:
    """The `icon` the editor saves, from an SVG file (path) or its text. The editor takes only SVG under 100 KB and wants a
    square: a wide or tall logo is centred in one. Scripts, event handlers and external references are refused."""
    if "<" not in source and os.path.exists(source):
        name = name or os.path.basename(source)
        with open(source, encoding="utf-8") as f:
            source = f.read()
    svg = re.sub(r"^\s*<\?xml[^>]*\?>", "", source).strip()
    # Refuse BEFORE anything parses the text: with no DTD there are no custom entities to expand (no XXE, no billion laughs).
    for pattern, what in _UNSAFE_XML:
        if re.search(pattern, svg, re.I):
            raise ConnectorError(f"The icon contains {what}, which is not allowed in a connector icon.")
    if not re.match(r"<svg\b", svg):
        raise ConnectorError("The icon is not an SVG file (it must start with <svg>).")
    for pattern, what in _UNSAFE_SVG:
        if re.search(pattern, svg, re.I):
            raise ConnectorError(f"The icon contains {what}, which is not allowed in a connector icon.")
    svg = re.sub(r"<(sodipodi|inkscape):[^>]*?/>|<(sodipodi|inkscape):\w+[^>]*>.*?</\2:\w+>", "", svg, flags=re.S)
    svg = re.sub(r"\s(?:sodipodi|inkscape):[\w-]+\s*=\s*\"[^\"]*\"|\sxmlns:(?:sodipodi|inkscape)\s*=\s*\"[^\"]*\"|\sxml:space\s*=\s*\"[^\"]*\"", "", svg)
    x, y, w, h = _svg_box(svg)
    if w <= 0 or h <= 0:
        raise ConnectorError("The SVG's size is zero.")
    if abs(w - h) > 0.01 * max(w, h):
        side = max(w, h)
        inner = re.search(r"<svg\b[^>]*>(.*)</svg>", svg, re.S).group(1)
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {side:g} {side:g}">'
               f'<svg x="{(side - w) / 2:g}" y="{(side - h) / 2:g}" width="{w:g}" height="{h:g}" viewBox="{x:g} {y:g} {w:g} {h:g}">{inner}</svg></svg>')
    try:
        # Safe: DOCTYPE, ENTITY and processing instructions are rejected above, so nothing is expanded or fetched.
        ElementTree.fromstring(svg)  # nosec B314  # nosemgrep
    except ElementTree.ParseError as e:
        raise ConnectorError(f"The icon is not well-formed SVG/XML ({e}).")
    data = svg.encode("utf-8")
    if len(data) >= ICON_LIMIT:
        raise ConnectorError(f"The icon is {len(data) // 1000} KB; the editor takes SVG files under 100 KB.")
    return {"name": name or "icon.svg", "format": "svg", "data": base64.b64encode(data).decode("ascii"), "isSystemDefault": False}


# ------------------------------------------------------------------ the whole connector

def _base_url(spec: dict, given: str = None) -> str:
    url = given
    if not url:
        servers = spec.get("servers") or []
        if servers:
            s = servers[0]
            url = re.sub(r"\{(\w+)\}", lambda m: str((s.get("variables", {}).get(m.group(1)) or {}).get("default", m.group(0))), s.get("url", ""))
    if not url or not re.match(r"^https?://", url):
        raise ConnectorError("The spec has no absolute server URL; pass the base URL (e.g. https://api.example.com/v1).")
    return url.rstrip("/")


def connector_from_openapi(spec: dict, name: str = None, description: str = None, base_url: str = None,
                           icon: str = None, auth: str = None) -> dict:
    if not isinstance(spec, dict) or not str(spec.get("openapi", "")).startswith("3."):
        raise ConnectorError("Only OpenAPI 3 files are supported (this one has no `openapi: 3.x`); convert a Swagger 2.0 file first.")
    info = spec.get("info") or {}
    actions, used = [], set()
    for path, item in (spec.get("paths") or {}).items():
        item = _deref(spec, item) or {}
        for method, op in item.items():
            if method.lower() not in _METHODS or not isinstance(op, dict):
                continue
            nm = _action_name(op, method, path)
            base, n = nm, 2
            while nm.lower() in used:
                nm, n = f"{base[:NAME_LIMIT - 3]} {n}", n + 1
            used.add(nm.lower())
            actions.append(_build_action(spec, path, item, method.lower(), op, nm))
    if not actions:
        raise ConnectorError("The spec has no operations the connector can use (GET, POST, PUT, PATCH, DELETE).")
    base = _base_url(spec, base_url)
    doc = {"name": (name or info.get("title") or "Connector")[:NAME_LIMIT],
           "description": tidy(description if description is not None else info.get("description")),
           "version": "", "baseUrl": {"raw": base}, "apiType": "REST", "actions": actions, "connectorVersion": 1}
    authentication, _ = _authentication(spec, base, auth)
    if authentication:
        doc["authAction"] = authentication
    if icon:
        doc["icon"] = icon_from_svg(icon)
    return doc


def spec_notes(spec: dict, base_url: str = None, auth: str = None) -> list:
    """Things in the spec the generated connector does not cover, to be handled by hand in the editor."""
    notes = []
    ops = [(p, m, o) for p, item in (spec.get("paths") or {}).items() for m, o in (item or {}).items() if isinstance(o, dict)]
    try:
        _, note = _authentication(spec, _base_url(spec, base_url), auth)
    except ConnectorError:
        note = None
    if note:
        notes.append(note)
    if any(m.lower() == "patch" for _, m, _ in ops):
        notes.append("PATCH actions are built but not verified against a Control Room: run the action's Test tab before publishing.")
    for p, m, o in ops:
        if m.lower() in _SKIPPED_METHODS:
            notes.append(f"Skipped {m.upper()} {p}: connectors have no {m.upper()} action.")
        body = (_deref(spec, o.get("requestBody")) or {}).get("content") or {}
        if body and not _json_media(body)[0]:
            notes.append(f"{m.upper()} {p}: the request body is {', '.join(body)}, not JSON, so no body was generated; add it in the editor.")
        for raw in o.get("parameters") or []:
            if (_deref(spec, raw) or {}).get("in") == "cookie":
                notes.append(f"{m.upper()} {p}: cookie parameters are not supported and were left out.")
    return notes


# ------------------------------------------------------------------ review any connector document

def review_connector(doc: dict) -> list:
    """Problems that make a connector awkward to reuse. Works on generated, imported and hand-edited documents."""
    problems = []
    base = (doc.get("baseUrl") or {}).get("raw", "")
    if base.endswith("/"):
        problems.append(f"The base URL {base!r} has a trailing slash, so calls go to {base}/path (double slash). Remove it.")
    if len(doc.get("name", "")) > NAME_LIMIT:
        problems.append(f"The name is longer than {NAME_LIMIT} characters.")
    if re.search(r"[^A-Za-z0-9 ]", doc.get("name", "")):
        problems.append(f"The name {doc['name']!r} has characters other than letters, digits and spaces. Control Room accepts "
                        "the publish (success: true) but never creates the package; a hyphen is confirmed to do this. "
                        "Use a name like 'Claude OpenMeteo'.")
    if len(doc.get("description", "")) > DESCRIPTION_LIMIT:
        problems.append(f"The description is longer than {DESCRIPTION_LIMIT} characters.")
    auth = doc.get("authAction") or {}
    prefixes = [h.get("prefix", "") for h in (auth.get("apiAuth") or {}).get("header", [])]
    prefixes += [v["attribute"].get("prefix", "") for v in ((auth.get("customAuth") or {}).get("response") or {}).get("variables", [])]
    if any(p != p.rstrip() for p in prefixes):
        problems.append("Authentication: a prefix ends with a space. Control Room adds one between the prefix and the value itself, "
                        "so 'Bearer ' is sent as 'Bearer  token' (two spaces) and servers reject it. Use 'Bearer'.")
    for a in doc.get("actions", []):
        who = f"Action {a['name']!r}"
        by_kind = {p["type"]: p["attribute"] for p in a.get("params", [])}
        in_path = set(re.findall(r"\{(\w+)\}", a.get("uri", "")))
        have = {x["name"] for x in by_kind.get("PATH_PARAM", [])}
        for missing in sorted(in_path - have):
            problems.append(f"{who}: the path has {{{missing}}} but there is no path parameter {missing!r}.")
        for extra in sorted(have - in_path):
            problems.append(f"{who}: path parameter {extra!r} is not in the path {a.get('uri')!r}.")
        for h in by_kind.get("HEADERS", []):
            if h["name"].lower() in ("accept", "content-type") and h.get("requiredInput"):
                problems.append(f"{who}: header {h['name']} is an input every bot author must fill in; make it hard coded.")
        inputs = [x for k in ("PATH_PARAM", "QUERY_PARAM") for x in by_kind.get(k, [])]
        inputs += [v["attribute"] for v in (a.get("request") or {}).get("raw", {}).get("variables", [])]
        for x in inputs:
            if not (x.get("description") or "").strip():
                problems.append(f"{who}: input {x['name']!r} has no description.")
        everything = inputs + [v["attribute"] for v in (a.get("response") or {}).get("variables", [])]
        for x in everything:
            if len(x.get("label") or "") > LABEL_LIMIT:
                problems.append(f"{who}: the label of {x['name']!r} is longer than {LABEL_LIMIT} characters.")
            if len(x.get("description") or "") > DESCRIPTION_LIMIT:
                problems.append(f"{who}: the description of {x['name']!r} is longer than {DESCRIPTION_LIMIT} characters.")
        if len(a.get("description") or "") > DESCRIPTION_LIMIT:
            problems.append(f"{who}: its description is longer than {DESCRIPTION_LIMIT} characters.")
        if a.get("method") == "GET" and not (a.get("response") or {}).get("variables"):
            problems.append(f"{who} has no response mapping, so later steps cannot pick fields out of the result (Response tab > Import sample).")
    return problems


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="OpenAPI file -> connector JSON on stdout (notes on stderr)")
    b.add_argument("spec"); b.add_argument("--name"); b.add_argument("--description"); b.add_argument("--base-url")
    b.add_argument("--icon", help="SVG logo file"); b.add_argument("--auth", choices=("bearer", "none"))
    r = sub.add_parser("review", help="check a connector JSON file"); r.add_argument("file")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "build":
            spec = load_spec(a.spec)
            doc = connector_from_openapi(spec, name=a.name, description=a.description, base_url=a.base_url, icon=a.icon, auth=a.auth)
            for n in spec_notes(spec, a.base_url, a.auth):
                print("note:", n, file=sys.stderr)
            print(json.dumps(doc, indent=1))
        else:
            problems = review_connector(json.load(open(a.file)))
            print("\n".join(problems) if problems else "no problems found")
            return 1 if problems else 0
    except ConnectorError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
