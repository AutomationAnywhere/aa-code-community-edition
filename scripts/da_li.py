#!/usr/bin/env python3
"""Build and edit Document Automation learning instances. Pure data work, no network.

A learning instance (LI) is a plain dict (the `learningInstance.json` shape). Almost everything works on that dict
directly: `build_li` / `li_from_spec` make one, `to_create_body` turns it into the Control Room's create call,
`li_to_update_body` turns one read back from the Control Room into its edit call, and `apply_changes` edits it.
A `.dw` file (a ZIP of learningInstance.json, optional clusterFiles/<uuid>.json, and metadata.json; see
`capabilities/document-automation/references/li-reference.md`) is only needed for export/import, where trained
fingerprints and corrections travel with the instance.

Library:
    li = build_li("my_invoices", domain="invoice", genai="Open_AI", ocr="abbyy", cloud=True)
    li = build_li(..., custom_fields=[{"name": "Is Credit", "displayName": "Is Credit", "dataType": "TEXT",
                                       "prompt": "Is this document a credit? Answer Yes or No.[@GenAIVision]"}])
    write_dw("out.dw", li)
    li, meta, clusters = read_dw("export.dw")        # clusters = {uuid: dict}
    problems = check_li(li, clusters)                # [] when it is safe to import

CLI (also reachable through scripts/doc_automation.py):
    python3 scripts/da_li.py build --name NAME --domain invoice --out NAME.dw [--fields invoice_number,total_amount]
    python3 scripts/da_li.py check FILE.dw
    python3 scripts/da_li.py show FILE.dw
"""
from __future__ import annotations

import argparse
import copy
import datetime
import json
import sys
import uuid
import zipfile
from pathlib import Path

REFERENCES = Path(__file__).resolve().parent.parent / "capabilities" / "document-automation" / "references"
CATALOG_PATH = REFERENCES / "domain-catalog.json"

PROMPT_LIMIT = 1000  # characters, applies to EVERY prompt (field, column, table, ASQ)
OCR_ENGINES = {
    "abbyy": "5a43bd9c-62ee-4726-b343-1c85c20cb9fd",
    "google": "230e83f9-ecbb-4cc0-9470-1e7ed5154204",
}
GENAI_PROVIDERS = ("Open_AI", "Gemini", "Anthropic", "NA")
DOMAIN_ALIASES = {"invoice": "invoice", "invoices": "invoice", "waybill": "waybill", "bol": "bol",
                  "bill of lading": "bol", "bills of lading": "bol", "unstructured": "unstructured",
                  "unstructured document": "unstructured", "contract": "unstructured", "contracts": "unstructured"}


class LIError(Exception):
    pass


def _uuid() -> str:
    return str(uuid.uuid4())


def load_catalog() -> dict:
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- building

def _domain_key(domain: str) -> str:
    key = DOMAIN_ALIASES.get(domain.strip().lower())
    if not key:
        raise LIError(f"unknown domain {domain!r}; built-in catalogs: invoice, waybill, bol. For anything else use "
                      "a user-defined LI (custom_fields only, domain='user_defined', see li-reference.md).")
    return key


def _from_catalog(entry: dict, feature_type: str) -> dict:
    return {
        "id": _uuid(), "domainObjectId": entry["domainObjectId"], "name": entry["name"],
        "displayName": entry["displayName"], "dataType": entry["dataType"], "featureType": feature_type,
        "confidenceThreshold": 0.0, "isCustom": False, "isRequired": False, "isEnabled": True,
        "defaultAliases": list(entry.get("defaultAliases", [])), "customAliases": [], "fieldRules": [],
        "providerFieldName": entry["providerFieldName"], "isNormalizationEnabled": False,
        "normalizationFormat": "", "useForExtraction": False, "regexForExtraction": "", "rules": [],
        "searchQuery": {"useSearchQuery": True, "searchQueryValue": entry["searchQueryValue"]},
        "isFieldHeuristicFeedbackEnabled": True,
    }


def custom_item(spec: dict, feature_type: str = "KEY_VALUE", feedback: bool = True) -> dict:
    """spec keys: name, displayName (default name), dataType (TEXT/NUMBER/DATE/ADDRESS), prompt, aliases,
    required (default False), normalize (True for NUMBER/DATE), dateFormat."""
    data_type = spec.get("dataType", "TEXT")
    normalize = bool(spec.get("normalize", False))
    return {
        "id": _uuid(), "domainObjectId": "", "name": spec["name"], "displayName": spec.get("displayName", spec["name"]),
        "dataType": data_type, "featureType": feature_type, "confidenceThreshold": 0.0, "isCustom": True,
        "isRequired": bool(spec.get("required", False)), "isEnabled": True, "defaultAliases": [],
        "customAliases": list(spec.get("aliases", [])), "fieldRules": [], "providerFieldName": "",
        "isNormalizationEnabled": normalize, "normalizationFormat": spec.get("dateFormat", "") if normalize else "",
        "useForExtraction": False, "regexForExtraction": "", "rules": [],
        "searchQuery": {"useSearchQuery": True,
                        "searchQueryValue": spec.get("prompt") or f"What is the {spec.get('displayName', spec['name'])}?"},
        "isFieldHeuristicFeedbackEnabled": feedback,
    }


CONSTANT_KEYS = ("domainId", "domainLanguageId", "domainLanguageProviderId", "providerId")


def _constants(dom: dict, lang_id: str, base: dict | None) -> dict:
    c = {"domainId": dom.get("domainId", ""), "domainLanguageId": lang_id,
         "domainLanguageProviderId": dom.get("domainLanguageProviderId", ""), "providerId": dom.get("providerId", "")}
    if base:
        for k in CONSTANT_KEYS:
            if base.get(k):
                c[k] = base[k]
    missing = [k for k in CONSTANT_KEYS if not c[k]]
    if missing:
        raise LIError(f"missing domain constants {missing}. The bundled catalog only has the Invoice constants; for "
                      "another domain pass base=<learningInstance.json dict from any export of that domain> "
                      "(--base FILE.dw on the CLI).")
    return c


def build_li(name: str, domain: str = "invoice", description: str = "", genai: str = "Open_AI", ocr: str = "abbyy",
             cloud: bool = True, fields: list | None = None, columns: list | None = None,
             custom_fields: list | None = None, custom_columns: list | None = None, table_prompt: str = "",
             locale: str = "en-US", base: dict | None = None) -> dict:
    """Return a learningInstance.json dict for a new, untrained LI. Every field is optional (isRequired false) because
    required fields flood the Validator while tuning. `fields`/`columns` select built-ins by name (default: the
    domain's default-enabled ones)."""
    if genai not in GENAI_PROVIDERS:
        raise LIError(f"genai must be one of {GENAI_PROVIDERS}")
    ocr_id = OCR_ENGINES.get(ocr.lower(), ocr)
    cat = load_catalog()
    if domain.strip().lower().replace("-", "_") in ("user_defined", "custom"):
        dom, want_fields, want_cols, by_name, by_col = {}, fields or [], columns or [], {}, {}
        if not base:
            raise LIError("a user-defined LI needs base=<learningInstance dict from any user-defined export>")
    else:
        dom = cat["domains"][_domain_key(domain)]
        want_fields = fields or dom["defaultEnabledFields"]
        want_cols = columns or dom["defaultEnabledColumns"]
        by_name = {f["name"]: f for f in dom["fields"]}
        by_col = {c["name"]: c for c in dom["tableColumns"]}
    const = _constants(dom, cat["_meta"]["domainLanguageId"], base)
    missing = [n for n in want_fields if n not in by_name] + [n for n in want_cols if n not in by_col]
    if missing:
        raise LIError(f"not in the {domain} catalog: {missing}")
    li_fields = [_from_catalog(by_name[n], "KEY_VALUE") for n in want_fields]
    feedback = dom.get("heuristicFeedback", True)
    if dom.get("domainType") == "Unstructured document" and not custom_fields:
        raise LIError("an Unstructured document type has no built-in fields: give custom_fields, each with the question "
                      "that should find its value (`prompt`)")
    li_fields += [custom_item(s, "KEY_VALUE", feedback) for s in (custom_fields or [])]
    headers = [_from_catalog(by_col[n], "TABLE_HEADER") for n in want_cols]
    headers += [custom_item(s, "TABLE_HEADER", feedback) for s in (custom_columns or [])]
    li = {
        "id": _uuid(), "name": name, "description": description, "domainId": const["domainId"],
        "domainLanguageId": const["domainLanguageId"], "fields": li_fields,
        "tables": [{"id": _uuid(), "name": "table", "description": "", "tableHeaders": headers,
                    "tablePrompt": table_prompt}],
        "domainLanguageProviderId": const["domainLanguageProviderId"], "classicLearningInstanceId": "",
        "isHeuristicFeedbackEnabled": feedback, "ocrEngineId": ocr_id, "modelId": "", "modelApiVersion": "",
        "locale": locale, "rules": [], "domainLanguageProviderParserId": "", "useGenai": True,
        "providerId": const["providerId"], "isHeuristicFeedbackLockEnabled": False, "genaiProvider": genai,
        "learningInstanceVersion": 1, "isDefault": True, "isTestModeEnabled": False, "isImportRequest": False,
        "isCloudExtraction": bool(cloud), "modelConnectionId": "", "modelConnectionName": "",
        "modelConnectionVendorName": "", "modelConnectionModelName": "",
    }
    problems = check_li(li)
    if problems:
        raise LIError("; ".join(problems))
    return li


# ---------------------------------------------------------------- reading and writing

def new_metadata(cluster_ids: list | None = None) -> dict:
    return {"id": _uuid(), "version": {"major": 5, "minor": 1},
            "createdOn": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "learningInstanceFile": "learningInstance.json", "clusterFiles": list(cluster_ids or [])}


def write_dw(path, li: dict, clusters: dict | None = None, meta: dict | None = None) -> Path:
    """Write the archive in the order and format AA expects: learningInstance.json, clusterFiles, metadata.json
    last; DEFLATE, UTF-8, no BOM, no trailing newline, no directory entries."""
    clusters = clusters or {}
    meta = dict(meta) if meta else new_metadata()
    meta["clusterFiles"] = list(clusters.keys())
    meta["id"] = _uuid()  # fresh export id every build
    path = Path(path)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("learningInstance.json", json.dumps(li, indent=2, ensure_ascii=False).encode("utf-8"))
        for cid, body in clusters.items():
            z.writestr(f"clusterFiles/{cid}.json", json.dumps(body, indent=2, ensure_ascii=False).encode("utf-8"))
        z.writestr("metadata.json", json.dumps(meta, indent=2, ensure_ascii=False).encode("utf-8"))
    return path


def read_dw(path) -> tuple:
    """Return (learningInstance dict, metadata dict, {cluster_uuid: cluster dict})."""
    with zipfile.ZipFile(path) as z:
        li = json.loads(z.read("learningInstance.json"))
        meta = json.loads(z.read("metadata.json"))
        clusters = {}
        for n in z.namelist():
            if n.startswith("clusterFiles/") and n.endswith(".json"):
                clusters[n[len("clusterFiles/"):-5]] = json.loads(z.read(n))
    return li, meta, clusters


# ---------------------------------------------------------------- creating directly

#: Settings the Control Room wizard sends along with the fields (the rest of an instance's file is not part of a create).
_CREATE_SETTINGS = ("domainLanguageId", "domainLanguageProviderId", "providerId", "ocrEngineId", "locale", "useGenai",
                    "genaiProvider", "learningInstanceVersion", "isCloudExtraction", "isHeuristicFeedbackEnabled",
                    "isTestModeEnabled", "isDefault", "rules", "modelId", "modelApiVersion",
                    "domainLanguageProviderParserId", "classicLearningInstanceId", "modelConnectionId",
                    "modelConnectionName", "modelConnectionVendorName", "modelConnectionModelName")


def to_create_body(li: dict) -> dict:
    """The body of `POST /cognitive/v3/learninginstances`, which is what the Control Room's own wizard sends (confirmed by
    capturing it), built from a learningInstance dict. The wizard sends EVERY built-in field and column of the domain,
    the ones not in use switched off, so a later "Show unused fields" works; so does this. Only domains in the bundled
    catalog can be created this way; anything else goes through a `.dw` import."""
    dom = next((d for d in load_catalog()["domains"].values() if d.get("domainId") == li.get("domainId")), None)
    if dom is None:
        raise LIError("this domain is not in the bundled catalog, so it cannot be created directly; "
                      "use `doc_automation.py import FILE.dw` instead")
    body = {"id": li.get("id") or _uuid(), "domainVersion": 1, "name": li["name"], "description": li.get("description", ""),
            "domain": {"id": li["domainId"], "version": 1, "name": dom["domainType"],
                       "description": dom.get("domainDescription") or f"{dom['domainType']} domain", "systemDomain": True},
            "domainId": li["domainId"], "status": "PRIVATE"}
    for key in _CREATE_SETTINGS:
        if key in li:
            body[key] = copy.deepcopy(li[key])

    def with_unused(items: list, catalog_items: list, feature_type: str) -> list:
        have = {i["name"] for i in items}
        out = copy.deepcopy(items)
        for entry in catalog_items:
            if entry["name"] not in have:
                off = _from_catalog(entry, feature_type)
                off["isEnabled"], off["isRequired"] = False, True
                out.append(off)
        return out

    body["fields"] = with_unused(li.get("fields", []), dom["fields"], "KEY_VALUE")
    body["tables"] = []
    for t in li.get("tables", []):
        t = copy.deepcopy(t)
        t["tableHeaders"] = with_unused(t.get("tableHeaders", []), dom["tableColumns"], "TABLE")
        body["tables"].append(t)
    return body


# ---------------------------------------------------------------- building from a spec, and editing in place

#: Keys a spec may carry (a JSON file for the CLI, or a dict in code). All but name/genai are optional.
SPEC_KEYS = ("name", "domain", "genai", "ocr", "on_prem", "fields", "columns", "custom_fields", "custom_columns",
             "table_prompt", "description", "locale")


def li_from_spec(spec: dict, base: dict | None = None) -> dict:
    """Build a new untrained LI from a plain spec dict. Nothing is written to disk. `genai` is required (the vendor of the
    AAI-hosted model; ask the user)."""
    unknown = sorted(set(spec) - set(SPEC_KEYS))
    if unknown:
        raise LIError(f"unknown spec keys {unknown}; allowed: {list(SPEC_KEYS)}")
    for key in ("name", "genai"):
        if not spec.get(key):
            raise LIError(f"the spec needs {key!r}")
    split = lambda v: v if isinstance(v, list) or v is None else [x.strip() for x in str(v).split(",") if x.strip()]  # noqa: E731
    return build_li(spec["name"], spec.get("domain", "invoice"), spec.get("description", ""), spec["genai"],
                    spec.get("ocr", "abbyy"), not spec.get("on_prem", False), split(spec.get("fields")),
                    split(spec.get("columns")), spec.get("custom_fields"), spec.get("custom_columns"),
                    spec.get("table_prompt", ""), spec.get("locale", "en-US"), base)


def _catalog_domain_by_id(domain_id: str) -> dict | None:
    return next((d for d in load_catalog()["domains"].values() if d.get("domainId") == domain_id), None)


def li_to_update_body(li: dict) -> dict:
    """The body of `PUT /cognitive/v3/learninginstances/{id}`, from an LI dict read with `GET` on the same URL.

    The two shapes differ (confirmed live): the GET answer nests `domain`, `provider`, `ocrEngine` and `languages` and has no
    flat ids, while the PUT wants the flat `domainId`, `providerId`, `ocrEngineId`, `domainLanguageId` and
    `domainLanguageProviderId`. The last one is not in the GET answer at all; it is a fixed per-domain value from the bundled
    catalog (for a domain outside the catalog, put it on the dict yourself first). Sending the GET answer as it is fails with
    400 IQLI200, and with only `domainId` added it fails with 400 IQLI703. An LI already in the flat shape passes through."""
    body = copy.deepcopy(li)
    flat = {"domainId": (li.get("domain") or {}).get("id"), "providerId": (li.get("provider") or {}).get("id"),
            "ocrEngineId": (li.get("ocrEngine") or {}).get("id"),
            "domainLanguageId": ((li.get("languages") or [{}])[0]).get("languageId")}
    for key, value in flat.items():
        if value and not body.get(key):
            body[key] = value
    if not body.get("domainLanguageProviderId"):
        dom = _catalog_domain_by_id(body.get("domainId", ""))
        if dom and dom.get("domainLanguageProviderId"):
            body["domainLanguageProviderId"] = dom["domainLanguageProviderId"]
    missing = [k for k in ("domainId", "providerId", "ocrEngineId", "domainLanguageId", "domainLanguageProviderId")
               if not body.get(k)]
    if missing:
        raise LIError(f"cannot build the update: missing {missing}. A domain outside the bundled catalog needs "
                      "domainLanguageProviderId set on the dict first (read it from an export of that domain).")
    for key in ("domain", "provider", "ocrEngine", "languages"):
        body.pop(key, None)
    return body


def set_enabled(li: dict, name: str, enabled: bool = True) -> dict:
    """Switch a built-in (or any) field or column on or off. The Invoice domain's `vendor_name` and `payment_terms` are
    built-ins that start switched off: enable them instead of adding a custom field with the same label (the server rejects
    that with IQLI114)."""
    item = find_field(li, name)
    item["isEnabled"] = bool(enabled)
    return item


def set_genai(li: dict, vendor: str) -> None:
    """Change the vendor of the AAI-hosted model. The Control Room answers 400 to a vendor it does not know."""
    if vendor not in GENAI_PROVIDERS:
        raise LIError(f"genai must be one of {GENAI_PROVIDERS}")
    li["genaiProvider"] = vendor


def apply_changes(li: dict, changes: dict) -> list:
    """Apply an edit spec to an LI dict in place and return what was done, one line each. Keys (all optional):
    `genai`, `enable` (names), `disable` (names), `custom_fields`, `custom_columns` (specs, as in `build_li`),
    `prompts` ({name: prompt}), `table_prompt`. Run `check_li` afterwards."""
    unknown = sorted(set(changes) - {"genai", "enable", "disable", "custom_fields", "custom_columns", "prompts",
                                     "table_prompt"})
    if unknown:
        raise LIError(f"unknown change keys {unknown}")
    done = []
    if changes.get("genai"):
        set_genai(li, changes["genai"])
        done.append(f"vendor -> {changes['genai']}")
    for name in changes.get("enable", []):
        set_enabled(li, name, True)
        done.append(f"enabled {name}")
    for name in changes.get("disable", []):
        set_enabled(li, name, False)
        done.append(f"disabled {name}")
    for spec in changes.get("custom_fields", []):
        add_custom_field(li, spec)
        done.append(f"added custom field {spec['name']}")
    for spec in changes.get("custom_columns", []):
        add_custom_column(li, spec)
        done.append(f"added custom column {spec['name']}")
    for name, prompt in (changes.get("prompts") or {}).items():
        set_prompt(li, name, prompt)
        done.append(f"new prompt for {name}")
    if "table_prompt" in changes:
        set_table_prompt(li, changes["table_prompt"])
        done.append("new table prompt")
    return done


# ---------------------------------------------------------------- checks

def _prompts(li: dict, clusters: dict | None):
    for f in li.get("fields", []):
        yield f"field {f['name']}", (f.get("searchQuery") or {}).get("searchQueryValue", "")
    for t in li.get("tables", []):
        yield f"table {t['name']} prompt", t.get("tablePrompt", "")
        for c in t.get("tableHeaders", []):
            yield f"column {c['name']}", (c.get("searchQuery") or {}).get("searchQueryValue", "")
    for cid, cl in (clusters or {}).items():
        fb = cl.get("feedback") or {}
        for a in fb.get("adaptiveKeyValues", []):
            yield f"ASQ {a.get('domainFieldKey')} on {cid[:8]}", a.get("adaptiveSearchQuery", "")
        for t in fb.get("adaptiveTables", []):
            yield f"table ASQ on {cid[:8]}", t.get("adaptiveTablePrompt", "")
            for c in t.get("adaptiveColumns", []):
                yield f"column ASQ {c.get('headerFieldName')} on {cid[:8]}", c.get("adaptiveSearchQuery", "")


def check_li(li: dict, clusters: dict | None = None) -> list:
    """Problems that make AA reject the import or silently misbehave. Empty list = OK."""
    out = []
    if not li.get("domainId"):
        out.append("domainId is empty")
    for label, text in _prompts(li, clusters):
        if len(text or "") > PROMPT_LIMIT:
            out.append(f"{label}: prompt is {len(text)} chars (limit {PROMPT_LIMIT})")
    names = [f["displayName"] for f in li.get("fields", [])]
    for n in {n for n in names if names.count(n) > 1}:
        out.append(f"duplicate field displayName {n!r}")
    # The server keeps every built-in field of the domain in the instance (unused ones with isEnabled false) and refuses
    # duplicate display names (IQLI114), so a custom field may not reuse the label of a built-in field that is not in
    # this file, in any letter case.
    try:
        domains = load_catalog().get("domains", {})
    except (OSError, ValueError):
        domains = {}
    built_in = next((d["fields"] for d in domains.values() if d.get("domainId") == li.get("domainId")), [])
    unused = {f["displayName"].lower(): f["displayName"] for f in built_in} if built_in else {}
    for f in li.get("fields", []):
        if f.get("isCustom") and f["displayName"].lower() in unused:
            out.append(f"custom field {f['name']!r}: its label {f['displayName']!r} is the label of the unused built-in field "
                       f"{unused[f['displayName'].lower()]!r}; the server refuses duplicate labels. Use another label "
                       "(for example 'Vendor Company') or enable the built-in field instead.")
    # alias uniqueness: AA's own defaultAliases lists contain duplicates and cross-field overlaps and import fine, so only
    # the aliases a user adds (customAliases) are checked: no repeats within a field (case-sensitive), and none that
    # match another field's alias (case-insensitive).
    items = list(li.get("fields", [])) + [c for t in li.get("tables", []) for c in t.get("tableHeaders", [])]
    for it in items:
        custom = it.get("customAliases", [])
        for a in {a for a in custom if custom.count(a) > 1}:
            out.append(f"{it['name']}: customAlias {a!r} appears twice")
        for a in custom:
            if a in it.get("defaultAliases", []):
                out.append(f"{it['name']}: customAlias {a!r} duplicates a defaultAlias on the same field")
            for other in items:
                if other is it:
                    continue
                if a.lower() in {x.lower() for x in other.get("defaultAliases", []) + other.get("customAliases", [])}:
                    out.append(f"alias {a!r} on {it['name']} collides with {other['name']} (cross-field, case-insensitive)")
    enabled = {it["name"] for it in items if it.get("isEnabled")}
    for r in li.get("rules", []):
        for ref in json.dumps(r).split('"domainFieldName": "')[1:]:
            fname = ref.split('"', 1)[0]
            if fname and fname not in enabled:
                out.append(f"rule {r.get('name')}: references field {fname!r} that is missing or disabled")
    if li.get("genaiProvider") not in GENAI_PROVIDERS:
        out.append(f"genaiProvider {li.get('genaiProvider')!r} not in {GENAI_PROVIDERS}")
    # No model connection is the normal case: the instance uses the AAI-hosted model for its genaiProvider. A model
    # connection is optional and means genaiProvider "NA" plus the connection's id and name.
    if li.get("genaiProvider") == "NA" and not (li.get("modelConnectionId") and li.get("modelConnectionName")):
        out.append("genaiProvider is NA (model connection) but modelConnectionId/modelConnectionName are empty: "
                   "pick one with doc_automation.py model-connection, or use an AAI-hosted vendor")
    if li.get("modelConnectionId") and li.get("isCloudExtraction"):
        out.append("a model connection cannot be used with cloud extraction (cloud extraction runs on AAI "
                   "infrastructure with the AAI-hosted models only): use task bot extraction or an AAI-hosted vendor")
    if li.get("genaiProvider") != "NA" and li.get("modelConnectionId"):
        out.append(f"modelConnectionId is set but genaiProvider is {li.get('genaiProvider')!r}; a model connection "
                   "needs genaiProvider NA (or clear the connection)")
    return out


def connection_from_validate(entry: dict) -> dict:
    """Normalize one entry of an import-validate response's daModelConnections into the four .dw fields."""
    model, vendor = entry.get("model") or {}, entry.get("vendor") or {}
    conn = {"id": entry.get("id") or entry.get("modelConnectionId") or "",
            "name": entry.get("name") or entry.get("modelConnectionName") or "",
            "vendor": (vendor.get("name") if isinstance(vendor, dict) else vendor) or entry.get("vendorName") or "",
            "model": (model.get("displayName") or model.get("name") if isinstance(model, dict) else model) or ""}
    if not (conn["id"] and conn["name"]):
        raise LIError(f"model connection entry has no id/name (keys: {sorted(entry)}); record the real shape "
                      "with scripts/learnings.py add --domain da")
    return conn


def set_model_connection(li: dict, conn: dict | None, genai: str | None = None, task_bot: bool = False) -> None:
    """Use a model connection ({id, name, vendor, model}) for GenAI, or with conn=None go back to the AAI-hosted model
    of `genai` (Open_AI, Gemini or Anthropic). Cloud extraction runs on AAI infrastructure and only works with the
    AAI-hosted models, so a model connection needs task bot extraction: pass task_bot=True (after the user agreed)
    to switch a cloud instance over."""
    if conn:
        if li.get("isCloudExtraction"):
            if not task_bot:
                raise LIError("this instance uses cloud extraction, which only works with the AAI-hosted models. A "
                              "model connection needs task bot extraction: confirm that with the user, then pass "
                              "--task-bot (or keep cloud extraction with an AAI-hosted vendor)")
            li["isCloudExtraction"] = False
        li.update({"genaiProvider": "NA", "modelConnectionId": conn["id"], "modelConnectionName": conn["name"],
                   "modelConnectionVendorName": conn.get("vendor", ""), "modelConnectionModelName": conn.get("model", "")})
        return
    if genai not in ("Open_AI", "Gemini", "Anthropic"):
        raise LIError("without a model connection, genai must be Open_AI, Gemini or Anthropic (the AAI-hosted model)")
    li.update({"genaiProvider": genai, "modelConnectionId": "", "modelConnectionName": "",
               "modelConnectionVendorName": "", "modelConnectionModelName": ""})


# ---------------------------------------------------------------- editing (tuning)

def bump_version(li: dict) -> int:
    """Always increment before re-importing a modified LI (update mode requires it to exceed the CR's)."""
    li["learningInstanceVersion"] = int(li.get("learningInstanceVersion", 0)) + 1
    return li["learningInstanceVersion"]


def find_field(li: dict, name: str) -> dict:
    for f in li["fields"]:
        if f["name"] == name or f["displayName"] == name:
            return f
    for t in li["tables"]:
        for c in t["tableHeaders"]:
            if c["name"] == name or c["displayName"] == name:
                return c
    raise LIError(f"no field or column named {name!r}")


def set_prompt(li: dict, name: str, prompt: str) -> None:
    find_field(li, name)["searchQuery"]["searchQueryValue"] = prompt


def set_table_prompt(li: dict, prompt: str, table: str = "table") -> None:
    for t in li["tables"]:
        if t["name"] == table:
            t["tablePrompt"] = prompt
            return
    raise LIError(f"no table {table!r}")


def add_custom_field(li: dict, spec: dict) -> dict:
    f = custom_item(spec, "KEY_VALUE")
    li["fields"].append(f)
    return f


def add_custom_column(li: dict, spec: dict, table: str = "table") -> dict:
    c = custom_item(spec, "TABLE_HEADER")
    for t in li["tables"]:
        if t["name"] == table:
            t["tableHeaders"].append(c)
            return c
    raise LIError(f"no table {table!r}")


def delete_builtin_field(li: dict, name: str) -> None:
    """Built-in defaultAliases cannot be edited, but the whole field entry can be deleted (then add a custom
    replacement with a different name and displayName)."""
    before = len(li["fields"])
    li["fields"] = [f for f in li["fields"] if f["name"] != name]
    if len(li["fields"]) == before:
        raise LIError(f"no field {name!r}")


def prune_custom_alias(li: dict, name: str, alias: str) -> bool:
    """Remove a customAlias (persists on import). defaultAliases cannot be pruned; see field-notes.md 1.2."""
    f = find_field(li, name)
    if alias in f["customAliases"]:
        f["customAliases"].remove(alias)
        return True
    return False


def _feedback(cluster: dict, li_id: str, cluster_id: str) -> dict:
    fb = cluster.get("feedback")
    if not fb:
        fb = {"version": "", "feedbackMetadata": {"feedbackId": _uuid(), "learningInstanceId": li_id,
                                                   "clusterId": cluster_id, "fileNames": [], "initialFileName": "",
                                                   "learningInstanceVersion": 1},
              "pageMetadata": [], "feedbackAnchors": [], "feedbackKeyValues": [], "feedbackTables": [],
              "adaptiveKeyValues": [], "adaptiveTables": []}
        cluster["feedback"] = fb
    return fb


def add_field_asq(cluster: dict, li_id: str, cluster_id: str, field_name: str, prompt: str) -> None:
    """Per-cluster prompt for one field. Replaces the global prompt for that field on that layout, so include every
    relevant instruction. Only fires if no alias matches on the document (field-notes.md 1.1)."""
    fb = _feedback(cluster, li_id, cluster_id)
    fb["adaptiveKeyValues"] = [a for a in fb["adaptiveKeyValues"] if a["domainFieldKey"] != field_name]
    fb["adaptiveKeyValues"].append({"id": _uuid(), "domainFieldKey": field_name, "adaptiveSearchQuery": prompt,
                                    "isDefaultQueryProvided": False})


def add_column_asq(cluster: dict, li_id: str, cluster_id: str, column_name: str, prompt: str,
                   table: str = "table") -> None:
    """Column-only table ASQ (the preferred table override): keeps the global table prompt."""
    fb = _feedback(cluster, li_id, cluster_id)
    entry = next((t for t in fb["adaptiveTables"] if t["name"] == table), None)
    if entry is None:
        entry = {"id": _uuid(), "name": table, "adaptiveTablePrompt": "", "isDefaultPromptProvided": True,
                 "adaptiveColumns": []}
        fb["adaptiveTables"].append(entry)
    entry["adaptiveColumns"] = [c for c in entry["adaptiveColumns"] if c["headerFieldName"] != column_name]
    entry["adaptiveColumns"].append({"headerDomainEntityId": _uuid(), "headerFieldName": column_name,
                                     "adaptiveSearchQuery": prompt, "isDefaultQueryProvided": False})


def add_table_asq(cluster: dict, li_id: str, cluster_id: str, prompt: str, table: str = "table") -> None:
    """Full table override for one cluster. Use only when the table structure itself is unusual."""
    fb = _feedback(cluster, li_id, cluster_id)
    fb["adaptiveTables"] = [t for t in fb["adaptiveTables"] if t["name"] != table]
    fb["adaptiveTables"].append({"id": _uuid(), "name": table, "adaptiveTablePrompt": prompt,
                                 "isDefaultPromptProvided": False, "adaptiveColumns": []})


def summarize(li: dict, clusters: dict | None = None) -> str:
    cols = sum(len(t["tableHeaders"]) for t in li["tables"])
    prompt_chars = sum(len(t) for _, t in _prompts(li, clusters))
    return (f"{li['name']} v{li['learningInstanceVersion']}  domainId={li['domainId'][:8]}  genai={li['genaiProvider']}  "
            f"ocr={li['ocrEngineId'][:8]}  cloud={li['isCloudExtraction']}  fields={len(li['fields'])}  "
            f"columns={cols}  clusters={len(clusters or {})}  prompt_chars={prompt_chars}")


def _cli(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="build a new untrained LI from the domain catalog")
    b.add_argument("--name", required=True)
    b.add_argument("--domain", default="invoice")
    b.add_argument("--genai", required=True, choices=("Open_AI", "Gemini", "Anthropic"),
                   help="vendor of the AAI-hosted model (ask the user; no safe default). To use a model connection "
                        "instead, build with any vendor, then run doc_automation.py model-connection FILE --name NAME")
    b.add_argument("--ocr", default="abbyy", help="abbyy, google, or an engine UUID")
    b.add_argument("--on-prem", action="store_true", help="task bot / on-prem extraction (default: cloud)")
    b.add_argument("--fields", help="comma-separated built-in field names (default: the domain's defaults)")
    b.add_argument("--columns", help="comma-separated built-in column names")
    b.add_argument("--spec", help="JSON file with custom_fields / custom_columns / table_prompt")
    b.add_argument("--base", help="an existing .dw whose domain constants to reuse (needed for non-Invoice domains)")
    b.add_argument("--out", help="write a .dw here (only needed to import it; `doc_automation.py create` needs no file)")
    c = sub.add_parser("check", help="lint a .dw before import")
    c.add_argument("file")
    s = sub.add_parser("show", help="one-line summary of a .dw")
    s.add_argument("file")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        spec = json.loads(Path(a.spec).read_text(encoding="utf-8")) if a.spec else {}
        li = build_li(a.name, a.domain, spec.get("description", ""), a.genai, a.ocr, not a.on_prem,
                      a.fields.split(",") if a.fields else None, a.columns.split(",") if a.columns else None,
                      spec.get("custom_fields"), spec.get("custom_columns"), spec.get("table_prompt", ""),
                      base=read_dw(a.base)[0] if a.base else None)
        print(summarize(li))
        if a.out:
            write_dw(a.out, li)
            print("wrote", a.out)
        return 0
    li, meta, clusters = read_dw(a.file)
    if a.cmd == "show":
        print(summarize(li, clusters))
        return 0
    problems = check_li(li, clusters)
    print("OK" if not problems else "\n".join(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(_cli())
