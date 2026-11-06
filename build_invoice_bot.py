import sys, os, json
sys.path.insert(0, ".")
from scripts.aa_client import AAClient
from scripts.build_catalog import load_catalog
from scripts.bot_builder import (
    compile_bot, compile_steps, session_ref, collect_packages_used,
    make_node, make_attribute,
    find_type_mismatches, find_naming_issues, find_missing_step_titles,
    find_unsubtyped_collections, find_unclosed_sessions,
)

client = AAClient.from_config()
catalog = load_catalog()
TARGET = "taskbot_windows"

script_text = open("invoice_pipeline.py", encoding="utf-8").read()

# Full working pipeline, confirmed live end to end on aa-training-sbx:
#   1. for every file in sInputFolder (native Loop, loop.iterators.files -- no Python folder listing needed),
#      fire one real AARI request against the generated InvoiceProcessing Document Workspace Process via
#      Process.CreateRequestV2. This is "process calls process" done the way the user asked for: the actual
#      per-file extraction/validation/download runs inside that generated process, which Control Room created
#      automatically when the InvoiceProcessing learning instance was built.
#      Getting here needed two tenant-side fixes that are NOT part of this script (see the control_room_api
#      learnings): the target process's own "Request creation: by bot" setting, which Control Room refuses to
#      save until the process also has a default user group configured; and the bare repository:// filePath
#      (no query string needed) plus just two inputVariables (LearningInstanceName, InputFile).
#   2. Because those CreateRequestV2 calls are async sub-requests, this bot ALSO runs (and can be re-run on its
#      own any time) a Python consolidation pass that merges whatever per-file result CSVs have shown up so far
#      under sInputFolder\results\_extraction\{Success,Failed} into one sInputFolder\results\invoice_results.csv.
#   Known open gap (see learnings, not fixable from this script): the per-file requests currently reach
#   DOCUMENT_EXTRACTION_SUCCESS but fail at the download step with DW_DOWNLOAD_FAILED, because the role used to
#   create them has no device pool / default device wired up in Control Room.
TARGET_PROCESS_PATH = "Bots/Document Workspace Processes/InvoiceProcessing/InvoiceProcessing"
target_proc_info = client.find_file_by_path(TARGET_PROCESS_PATH, workspace="public")
target_proc_content = client.get_bot_content(target_proc_info["id"])

steps = [
    {"package": "Comment", "command_key": "comment#comment",
     "fields": {"comment": "InvoiceProcessing: for every file in sInputFolder, fires one CreateRequestV2 request "
                           "against the generated InvoiceProcessing Document Workspace Process (extraction + "
                           "validation + download happen inside that process), then consolidates whatever "
                           "per-file CSVs have landed in sInputFolder\\results\\_extraction\\{Success,Failed} "
                           "into one sInputFolder\\results\\invoice_results.csv. Safe to re-run on its own to "
                           "pick up results that arrive after this run finishes."}},
    {"package": "String", "command_key": "string#assign",
     "fields": {"sourceString": "$sInputFolder$\\"},
     "return_to": "sRootFolder"},
]
nodes = compile_steps(TARGET, catalog, steps)

# Loop body: build the FILE variable for this iteration, then fire the request.
build_file_node = make_node("assign", "File", [
    make_attribute("sourceFile", "FILE", "file://$sRootFolder$$dCurrentFile{name}$.$dCurrentFile{extension}$"),
], return_to="fCurrentFile")

automation_value = {
    "type": "AUTOMATION",
    "automation": {
        "variables": target_proc_content["variables"],
        "inputVariables": [
            {"key": "LearningInstanceName", "value": {"type": "STRING", "string": "InvoiceProcessing"}},
            {"key": "InputFile", "value": {"type": "FILE", "expression": "$fCurrentFile$"}},
        ],
        "outputAnnotations": [], "inputOptions": [], "inputData": [], "metaData": [], "previewData": [],
        "filePath": {"type": "STRING",
                     "string": "repository:///Automation%20Anywhere/Bots/Document%20Workspace%20Processes/"
                               "InvoiceProcessing/InvoiceProcessing"},
    },
}
create_request_node = make_node("CreateRequestV2", "Process", [
    make_attribute("groupType", "TEXT", "DEFAULT_GROUP"),
    {"name": "procDict", "value": automation_value},
], return_to="sRequest")

loop_node = make_node("loop.commands.start", "Loop", [
    make_attribute("loopType", "TEXT", "ITERATOR"),
    {
        "name": "iterator",
        "returnTo": {"type": "VARIABLE", "variableName": "dCurrentFile"},
        "attributes": [make_attribute("folderPath", "TEXT", "$sInputFolder$")],
        "value": {"type": "ITERATOR", "iteratorName": "loop.iterators.files", "packageName": "File"},
    },
], children=[build_file_node, create_request_node])
nodes.append(loop_node)

consolidation_steps = [
    {"package": "Python", "command_key": "python#python.commands.openscript",
     "fields": {"scriptOption": "SCRIPT", "script": script_text, "version": "3"},
     "return_to": session_ref("pySession")},
    {"package": "Python", "command_key": "python#python.commands.executefunction",
     "fields": {"session": "pySession", "functionName": "list_invoice_files", "argument": "sInputFolder"},
     "return_to": "sFilesJson"},
    {"package": "Python", "command_key": "python#python.commands.executefunction",
     "fields": {"session": "pySession", "functionName": "merge_results", "argument": "sInputFolder"},
     "return_to": "sMergeSummaryJson"},
    {"package": "Python", "command_key": "python#python.commands.executefunction",
     "fields": {"session": "pySession", "functionName": "get_results_csv_path", "argument": "sInputFolder"},
     "return_to": "sResultsCsv"},
    {"package": "Python", "command_key": "python#python.commands.closescript",
     "fields": {"session": "pySession"}},
]
nodes.extend(compile_steps(TARGET, catalog, consolidation_steps))

variables = [
    {"type": "STRING", "name": "sInputFolder", "input": True, "output": False,
     "description": "Folder to read invoices from. Default: C:\\airgap\\Invoices.",
     "defaultValue": {"type": "STRING", "string": r"C:\airgap\Invoices"}},
    {"type": "STRING", "name": "sRootFolder", "input": False, "output": False,
     "description": "sInputFolder with a guaranteed trailing backslash, for building per-file paths.",
     "defaultValue": {"type": "STRING", "string": ""}},
    {"type": "DICTIONARY", "name": "dCurrentFile", "input": False, "output": False, "subtype": "STRING",
     "description": "Current loop iteration's file: keys 'name' (no extension) and 'extension' (no dot).",
     "defaultValue": {"type": "DICTIONARY", "dictionary": []}},
    {"type": "FILE", "name": "fCurrentFile", "input": False, "output": False,
     "description": "Current loop iteration's file, as a FILE value, for CreateRequestV2's InputFile."},
    {"type": "STRING", "name": "sRequest", "input": False, "output": False,
     "description": "CreateRequestV2's return value for the current iteration (diagnostics only).",
     "defaultValue": {"type": "STRING", "string": ""}},
    {"type": "SESSION", "name": "pySession", "input": False, "output": False, "description": "Python session for the consolidation helper script."},
    {"type": "STRING", "name": "sFilesJson", "input": False, "output": True, "description": "Newline-separated list of invoice file names found in sInputFolder."},
    {"type": "STRING", "name": "sMergeSummaryJson", "input": False, "output": True, "description": "JSON summary from the consolidation step: rows written, the consolidated CSV path, and any files flagged for manual DA Validator review."},
    {"type": "STRING", "name": "sResultsCsv", "input": False, "output": True, "description": "Path to the consolidated CSV of all processed invoices."},
]

bot_json = compile_bot(TARGET, catalog, steps, variables=variables)
bot_json["nodes"] = nodes
bot_json["packages"] = collect_packages_used(bot_json["nodes"], catalog)
print("compiled ok, nodes:", len(bot_json["nodes"]), "packages:", [p["name"] for p in bot_json["packages"]])

print("type_mismatches:", find_type_mismatches(bot_json["nodes"], bot_json["variables"]))
print("naming_issues:", find_naming_issues(bot_json["variables"]))
print("missing_titles:", find_missing_step_titles(bot_json["nodes"]))
print("unsubtyped_collections:", find_unsubtyped_collections(bot_json["nodes"], bot_json["variables"]))
print("unclosed_sessions:", find_unclosed_sessions(bot_json["nodes"]))

file_id = "101643121"  # Bots\Claude\InvoiceProcessing\Dependencies\InvoiceProcessing
client.save_bot_content(file_id, bot_json, target=TARGET)
print("saved TaskBot", file_id)
