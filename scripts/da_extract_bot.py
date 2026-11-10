#!/usr/bin/env python3
"""A TaskBot that gets a document's extracted data straight from a Document Automation learning instance.

It calls the Document-Extraction package directly, so there is no generated Process, no request, no device pool, no
output folder and no CSV to wait for or read. Inputs: a local FILE and the learning instance NAME. Output: the full
extracted result as JSON (`{"fields": {name: {"value": ..., "bounds": ...}}, "tables": {"table": [{col: {"value": ...}}]}}`).

Confirmed live on a Windows Bot Agent (Document-Extraction runs on Windows only), on an Invoice and a custom lease
instance:
- `ExtractionCommand` returns a record: [0] the document id, [1] 'DW_EXTRACT_SUCCESS', [2] '200', [3] 'SUCCESS'.
- `GetDocumentData` returns a record whose [3] is the whole extracted payload as one JSON STRING. The other slots are
  nested maps and cannot be turned into text.
- `SelectLearningInstance` is a two-option radio. `FROM_API` ("Server instance") is for one instance picked from the
  dropdown. `FROM_TEXT` ("Variable") is the mode for an instance chosen at run time, and it takes the instance NAME, not
  its id. Built with `FROM_API` and an expression the bot RAN through the API but the editor flagged it, and the error
  pointed at a neighbouring field (`inputFilePath`). A run that succeeds does not prove the editor accepts the content.

Library:
    bot = build_extractor_bot()
    path = create_extractor_bot(client, "DA_Extractor", "Bots\\\\Claude")
"""
from __future__ import annotations

import copy
import uuid

#: Package versions the confirmed bot was saved with.
PACKAGES = (("Document-Extraction", "42.2.6"), ("Step", "2.7.0"), ("String", "5.13.0"))
TARGET = "taskbot_windows"


def _uid() -> str:
    return str(uuid.uuid4())


def _attr(name: str, value_type: str, **value) -> dict:
    return {"name": name, "value": {"type": value_type, **value}}


def _text(name: str, text: str) -> dict:
    return _attr(name, "STRING", string=text)


def _expr(name: str, expression: str) -> dict:
    return _attr(name, "STRING", expression=expression)


def _step(title: str, children: list) -> dict:
    return {"uid": _uid(), "commandName": "step", "packageName": "Step", "children": children, "disabled": False,
            "attributes": [_text("title", title)]}


def _assign(source_expression: str, variable: str) -> dict:
    return {"uid": _uid(), "commandName": "assign", "packageName": "String", "disabled": False,
            "attributes": [_expr("sourceString", source_expression)],
            "returnTo": {"type": "VARIABLE", "variableName": variable}}


def _variable(name: str, vtype: str, description: str, input_: bool = False, output: bool = False) -> dict:
    v = {"name": name, "description": description, "type": vtype, "readOnly": False, "input": input_, "output": output}
    if vtype == "STRING":
        v["defaultValue"] = {"type": "STRING", "string": ""}
    return v


def build_extractor_bot(versions: dict | None = None) -> dict:
    """The bot content (nodes, variables, packages). `versions` overrides the package versions, by package name."""
    extract = {
        "uid": _uid(), "commandName": "ExtractionCommand", "packageName": "Document-Extraction", "disabled": False,
        "attributes": [
            _attr("inputFilePath", "FILE", expression="$fInputFile$"),
            _text("SelectLearningInstance", "FROM_TEXT"),                       # NOT FROM_API: see the module note
            _expr("learningInstanceFromText", "$sLearningInstanceName$"),       # the NAME, not the id
            _text("learningInstanceFromTextVersion", ""),
            _text("outputMode", "OUTPUT_MODE_SERVER"),
            _text("additionalSetting", "None"),
            _text("aariRefId", ""),
        ],
        "returnTo": {"type": "VARIABLE", "variableName": "rExtractResult"},
    }
    fetch = {
        "uid": _uid(), "commandName": "GetDocumentData", "packageName": "Document-Extraction", "disabled": False,
        "attributes": [_expr("documentID", "$sDocumentId$")],
        "returnTo": {"type": "VARIABLE", "variableName": "rGetResult"},
    }
    nodes = [
        _step("Extract the document through the learning instance",
              [extract, _assign("$rExtractResult[0]$", "sDocumentId"), _assign("$rExtractResult[3]$", "sExtractStatus")]),
        _step("Fetch the structured extraction result", [fetch, _assign("$rGetResult[3]$", "sExtractedDataJson")]),
    ]
    variables = [
        _variable("sLearningInstanceName", "STRING", "The Document Automation learning instance NAME to extract with "
                  "(from doc_automation.py list-li).", input_=True),
        _variable("fInputFile", "FILE", "The document to extract (a local file on this device).", input_=True),
        _variable("rExtractResult", "RECORD", "Raw record from Document-Extraction: Extract data. [0]=DocumentID, [3]=status."),
        _variable("sDocumentId", "STRING", "The DocumentID the extraction produced, used to fetch the structured result."),
        _variable("sExtractStatus", "STRING", "Extract data status string, e.g. SUCCESS.", output=True),
        _variable("rGetResult", "RECORD", "Raw record from Document-Extraction: Get document data. [3] is the structured JSON payload."),
        _variable("sExtractedDataJson", "STRING", "The full extracted result as JSON: a fields object plus tables.table rows, "
                  "each value keyed by name.", output=True),
    ]
    versions = versions or {}
    return {
        "triggers": [], "nodes": nodes, "variables": variables,
        "packages": [{"name": n, "version": versions.get(n, v), "settingsAttributes": []} for n, v in PACKAGES],
        "properties": {"botCodeVersion": "7", "improvedNumberSupport": True, "timeout": "0s",
                       "automationPriority": "PRIORITY_MEDIUM", "runInChildWindow": False,
                       "runInChildWindowMode": "DESKTOP"},
        "workItemTemplateName": None,
    }


def find_problems(bot: dict) -> list:
    """Offline checks of the shape the editor needs. Empty when fine."""
    problems = []

    def walk(nodes):
        for n in nodes:
            if n.get("packageName") == "Document-Extraction" and n.get("commandName") == "ExtractionCommand":
                attrs = {a["name"]: a["value"] for a in n.get("attributes", [])}
                mode = (attrs.get("SelectLearningInstance") or {}).get("string")
                if mode == "FROM_API":
                    problems.append("ExtractionCommand uses FROM_API with a variable: the editor flags it; use FROM_TEXT "
                                    "with the learning instance NAME")
                if mode == "FROM_TEXT" and "learningInstanceFromText" not in attrs:
                    problems.append("FROM_TEXT needs learningInstanceFromText (the instance name)")
            walk(n.get("children") or [])
            for b in n.get("branches") or []:
                walk([b])
    walk(bot.get("nodes", []))
    names = {v["name"] for v in bot.get("variables", [])}
    for needed in ("sLearningInstanceName", "fInputFile", "sExtractedDataJson"):
        if needed not in names:
            problems.append(f"missing variable {needed}")
    return problems


def create_extractor_bot(client, name: str, folder: str) -> str:
    """Create the TaskBot in `folder` (e.g. "Bots\\\\Claude"), a Windows TaskBot, and return its repository path. Confirm with
    the user first. The caller still needs a Windows Bot Agent device to run it."""
    bot = build_extractor_bot()
    problems = find_problems(bot)
    if problems:
        raise ValueError("; ".join(problems))
    folder_id = client.ensure_folder(folder)
    file_id = client.create_bot(name, "Extracts a document through a Document Automation learning instance and returns "
                                "the extracted JSON. Windows only.", folder_id, TARGET)
    client.save_bot_content(file_id, copy.deepcopy(bot), TARGET)
    return client.get_file_info(file_id).get("path", name)
