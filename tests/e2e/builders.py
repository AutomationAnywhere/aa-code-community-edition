"""
Builders for the end-to-end proof suite: one API Task, one macOS TaskBot and one Windows TaskBot, each built
through the skill's own pipeline (catalog-validated compile_steps + the confirmed hand-built nodes in
scripts/aa_node_helpers.py). Used by test_live_build.py, which pushes them into
Bots\\AAClaudeSkill and (for the API Task, and the macOS TaskBot when a device is configured) runs them.

  ApiRestRoundTrip     API Task   GET a post from a public REST API, parse it with the Json package, PUT an
                                  edited copy, parse the echoed response, output every parsed value.
  FileRoundTrip_macOS  TaskBot    Download a file, read it, parse it, write an updated copy, read that back
  FileRoundTrip_Windows TaskBot   and verify the update. Same logic, platform-specific paths.
"""

from __future__ import annotations
import copy
import json
import sys
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from scripts.aa_node_helpers import (  # noqa: E402
    bool_assign, comment, if_bool_eq, num_assign, step, str_assign, string_eq, try_catch,
)
from scripts.bot_builder import (  # noqa: E402
    collect_packages_used, compile_steps, find_credential_field_issues, find_missing_step_titles, find_naming_issues, find_oversized_log_text,
    find_type_mismatches, find_unclosed_sessions, find_unsubtyped_collections,
)

PROPERTIES = {
    "botCodeVersion": "7", "improvedNumberSupport": True, "timeout": "0s",
    "automationPriority": "PRIORITY_MEDIUM", "runInChildWindow": False, "runInChildWindowMode": "DESKTOP",
}
API_URL = "https://jsonplaceholder.typicode.com"
DOWNLOAD_URL = API_URL + "/todos/1"
SESSION = lambda name: {"type": "SESSION", "sessionName": {"type": "STRING", "string": name}, "sessionTarget": "LOCAL"}
VAR = lambda name: {"type": "VARIABLE", "variableName": name}


# ---------------------------------------------------------------- variables
def _var(vtype, name, description, *, default=None, input_=False, output=False, subtype=None):
    v = {"name": name, "description": description, "type": vtype, "readOnly": False, "input": input_, "output": output}
    if vtype == "STRING":
        v["defaultValue"] = {"type": "STRING", "string": default or ""}
    elif vtype == "NUMBER":
        v["defaultValue"] = {"type": "NUMBER", "number": str(default if default is not None else 0)}
    elif vtype == "BOOLEAN":
        v["defaultValue"] = {"type": "BOOLEAN", "boolean": "true" if default else "false"}
    if subtype:
        v["subtype"] = subtype
    return v


def _status_outputs():
    return [
        _var("BOOLEAN", "bSuccess", "True if every step completed. False means sErrorMessage says what failed and the other outputs may be empty.", default=True, output=True),
        _var("STRING", "sErrorMessage", "Human-readable failure reason when bSuccess is false; empty string when everything worked.", output=True),
    ]


def _finish(nodes, variables, catalog):
    content = {"triggers": [], "nodes": nodes, "variables": variables,
               "packages": collect_packages_used(nodes, catalog), "properties": copy.deepcopy(PROPERTIES),
               "workItemTemplateName": None}
    return content


def self_check(content):
    """The skill's three self-checks plus a description check on every input/output; returns issue strings."""
    from scripts.aa_assets import lint_interface
    return (find_type_mismatches(content["nodes"], content["variables"])
            + find_naming_issues(content["variables"])
            + find_missing_step_titles(content["nodes"])
            + find_unsubtyped_collections(content["nodes"], content["variables"])
            + find_oversized_log_text(content["nodes"])
            + find_credential_field_issues(content["nodes"], content["variables"])
            + find_unclosed_sessions(content["nodes"])
            + lint_interface(content["variables"]))


# ---------------------------------------------------------------- API Task
def build_api_task(catalog):
    C = lambda steps: compile_steps("api_task", catalog, steps)
    variables = [
        _var("NUMBER", "nPostId", "Id of the jsonplaceholder.typicode.com post to read and then update, 1-100 (e.g. 1).", default=1, input_=True),
        _var("STRING", "sTitleSuffix", "Text appended to the post's title in the PUT request (e.g. \" [edited by AAClaudeSkill]\").", default=" [edited by AAClaudeSkill]", input_=True),
        *_status_outputs(),
        _var("STRING", "sOriginalTitle", "The post's title exactly as returned by the GET (a short lorem-ipsum sentence).", output=True),
        _var("NUMBER", "nUserId", "The userId field parsed from the GET response (the post's author id, 1-10).", output=True),
        _var("STRING", "sGetStatus", "HTTP status text of the GET call (expected to start with 200).", output=True),
        _var("STRING", "sUpdatedTitle", "The title this task sent in the PUT: sOriginalTitle followed by sTitleSuffix.", output=True),
        _var("STRING", "sPutStatus", "HTTP status text of the PUT call (expected to start with 200).", output=True),
        _var("BOOLEAN", "bTitleRoundTripped", "True if the title echoed back in the PUT response equals sUpdatedTitle, proving the PUT body was sent and parsed correctly.", output=True),
        _var("DICTIONARY", "dGetResponse", "Internal: full REST response of the GET (Body/Response keys).", subtype="STRING"),
        _var("DICTIONARY", "dPutResponse", "Internal: full REST response of the PUT.", subtype="STRING"),
        _var("STRING", "sGetBody", "Internal: raw JSON body of the GET response."),
        _var("STRING", "sPutBody", "Internal: raw JSON body of the PUT response."),
        _var("STRING", "sUserIdText", "Internal: userId as text, before conversion to a number."),
        _var("STRING", "sPutJson", "Internal: JSON request body sent by the PUT."),
        _var("STRING", "sEchoedTitle", "Internal: title read back from the PUT response."),
    ]
    init = step("Initialize outputs", [
        comment("Outputs are set first so a failure anywhere below still returns well-defined values."),
        bool_assign("bSuccess", True), str_assign("sErrorMessage", ""),
        str_assign("sOriginalTitle", ""), num_assign("nUserId", 0), str_assign("sGetStatus", ""),
        str_assign("sUpdatedTitle", ""), str_assign("sPutStatus", ""), bool_assign("bTitleRoundTripped", False),
    ])
    get_step = step("GET the post", C([
        {"package": "Rest", "command_key": "rest#restget", "return_to": VAR("dGetResponse"), "fields": {
            "uriOption": "text", "uri": f"{API_URL}/posts/$nPostId.Number:toString$", "proxyType": "SYSTEM",
            "authenticationMode": "NoAuthentication", "captureFailureResponse": False,
            "allowInsecureConnection": False, "acceptCookies": False, "timeOut": 30000}},
    ]) + [
        str_assign("sGetStatus", '$dGetResponse{"Response"}$'),
        str_assign("sGetBody", '$dGetResponse{"Body"}$'),
    ])
    parse_get = step("Parse the GET response with the Json package", C([
        {"package": "Json", "command_key": "json#startsession", "return_to": SESSION("Post"),
         "fields": {"inputType": "text", "data": "$sGetBody$"}},
        {"package": "Json", "command_key": "json#getnodevalue", "return_to": VAR("sOriginalTitle"),
         "fields": {"session": "Post", "nodePath": "$.title"}},
        {"package": "Json", "command_key": "json#getnodevalue", "return_to": VAR("sUserIdText"),
         "fields": {"session": "Post", "nodePath": "$.userId"}},
        {"package": "Json", "command_key": "json#endsession", "fields": {"session": "Post"}},
    ]) + [
        {"uid": get_step["uid"][:0] or __import__("uuid").uuid4().hex, "commandName": "assignToNumber", "packageName": "Number",
         "disabled": False, "attributes": [{"name": "input", "value": {"type": "NUMBER", "expression": "$sUserIdText.String:toNumber$"}}],
         "returnTo": VAR("nUserId")},
    ])
    put_step = step("PUT an edited copy of the post", [
        comment("jsonplaceholder echoes a PUT back without persisting it, which makes it a safe public API to prove the request body round-trips."),
        str_assign("sUpdatedTitle", "$sOriginalTitle$$sTitleSuffix$"),
        str_assign("sPutJson", '{"id": $nPostId.Number:toString$, "userId": $nUserId.Number:toString$, "title": "$sUpdatedTitle$", "body": "updated by the AAClaudeSkill test suite"}'),
    ] + C([
        {"package": "Rest", "command_key": "rest#restput", "return_to": VAR("dPutResponse"), "fields": {
            "uriOption": "text", "uri": f"{API_URL}/posts/$nPostId.Number:toString$", "proxyType": "SYSTEM",
            "authenticationMode": "NoAuthentication", "headerContentType": "application/json",
            "parameterOption": "text", "jsonPostParameters": "$sPutJson$", "captureFailureResponse": False,
            "allowInsecureConnection": False, "acceptCookies": False, "timeOut": 30000}},
    ]) + [
        str_assign("sPutStatus", '$dPutResponse{"Response"}$'),
        str_assign("sPutBody", '$dPutResponse{"Body"}$'),
    ])
    parse_put = step("Parse the PUT response and verify the round trip", C([
        {"package": "Json", "command_key": "json#startsession", "return_to": SESSION("Echo"),
         "fields": {"inputType": "text", "data": "$sPutBody$"}},
        {"package": "Json", "command_key": "json#getnodevalue", "return_to": VAR("sEchoedTitle"),
         "fields": {"session": "Echo", "nodePath": "$.title"}},
        {"package": "Json", "command_key": "json#endsession", "fields": {"session": "Echo"}},
    ]) + [
        string_eq("sEchoedTitle", "__placeholder__", [], []),  # replaced below with a variable comparison
    ])
    # compare the echoed title with what we sent (variable-to-variable): String condition with an expression value
    cond = parse_put["children"][-1]
    for a in cond["attributes"][0]["attributes"]:
        if a["name"] == "value":
            a["value"] = {"type": "STRING", "expression": "$sUpdatedTitle$"}
    cond["children"] = [bool_assign("bTitleRoundTripped", True)]
    cond["branches"] = [{"uid": __import__("uuid").uuid4().hex, "commandName": "else", "packageName": "If", "disabled": False,
                         "children": [bool_assign("bSuccess", False), str_assign("sErrorMessage", "The PUT response did not echo back the title that was sent.")]}]
    body = try_catch(
        [get_step, parse_get, put_step, parse_put],
        [bool_assign("bSuccess", False),
         str_assign("sErrorMessage", "The REST round trip failed; see this run's activity log for the underlying error. GET status: $sGetStatus$"),
         try_catch(C([{"package": "Json", "command_key": "json#endsession", "fields": {"session": "Post"}}]), [comment("Session was not open.")]),
         try_catch(C([{"package": "Json", "command_key": "json#endsession", "fields": {"session": "Echo"}}]), [comment("Session was not open.")])])
    return _finish([init, body], variables, catalog)


# ---------------------------------------------------------------- TaskBots
PLATFORM = {"taskbot_macos": {"name": "macOS"}, "taskbot_windows": {"name": "Windows"}}


def _downloads_dir_steps(C, target):
    """Resolve the current user's Downloads folder into sDownloadsDir. SystemVariablesPackage is a CUSTOM package whose
    capabilities differ between Control Rooms (on some it has no agent targets and the compiler refuses it for Windows),
    so fall back to the standard System package's environment variable (USERPROFILE / HOME) plus "Downloads"."""
    from scripts.bot_builder import UnsupportedForTargetError
    try:
        return C([{"package": "SystemVariablesPackage", "command_key": "systemvariablespackage#getsystemvariables",
                   "fields": {"select": "GetDownloads"}, "return_to": VAR("sDownloadsDir")}])
    except UnsupportedForTargetError:
        env, sep = ("USERPROFILE", "\\") if target == "taskbot_windows" else ("HOME", "/")
        return C([{"package": "System", "command_key": "system#systeminformation",
                   "fields": {"variableOption": "BY_TEXT", "systemNameByText": env}, "return_to": VAR("sDownloadsDir")}]) + [
            str_assign("sDownloadsDir", "$sDownloadsDir$" + sep + "Downloads")]


def build_taskbot(catalog, target, debug=False):
    plat = PLATFORM[target]
    C = lambda steps: compile_steps(target, catalog, steps)
    variables = [
        _var("STRING", "sDownloadUrl", "URL of a small public JSON file to download (default: a jsonplaceholder todo item).", default=DOWNLOAD_URL, input_=True),
        _var("STRING", "sFileName", "Base name used for the downloaded file and its updated copy, inside the user's Downloads folder (e.g. \"aaclaudeskill_todo\").", default="aaclaudeskill_todo", input_=True),
        *_status_outputs(),
        _var("STRING", "sTitle", "The todo's title parsed out of the downloaded JSON file.", output=True),
        _var("BOOLEAN", "bUpdateVerified", "True if the updated file was read back and its text equals what was written, proving the write and the re-read both worked.", output=True),
        _var("STRING", "sDownloadsDir", "Internal: the current user's Downloads folder, from the System Variables package."),
        _var("STRING", "sDownloadPath", "Internal: full path of the downloaded file (Downloads folder + sFileName + .txt)."),
        _var("STRING", "sUpdatedPath", "Internal: full path of the updated copy (Downloads folder + sFileName + _updated.txt)."),
        _var("STRING", "sFileContent", "Internal: text of the downloaded file."),
        _var("STRING", "sUpdatedContent", "Internal: text written to the updated file (the original plus a review line)."),
        _var("STRING", "sReadBack", "Internal: text read back from the updated file."),
    ]
    init = step("Initialize outputs", [
        comment("Outputs are set first so a failure anywhere below still leaves well-defined values."),
        bool_assign("bSuccess", True), str_assign("sErrorMessage", ""), str_assign("sTitle", ""), bool_assign("bUpdateVerified", False),
    ])
    init["children"] += _downloads_dir_steps(C, target) + [
        comment("The Downloads folder is resolved at run time so the same logic works for any user on this OS."),
        str_assign("sDownloadPath", "$sDownloadsDir$/$sFileName$.txt"),
        str_assign("sUpdatedPath", "$sDownloadsDir$/$sFileName$_updated.txt"),
    ]
    download = step("Download the file", C([
        {"package": "Browser", "command_key": "browser#downloadfile",
         "fields": {"url": "$sDownloadUrl$", "filePath": "$sDownloadPath$", "overwrite": True, "version": 3810}},
    ]))
    read = step("Read the downloaded file", C([
        {"package": "TextFile", "command_key": "textfile#readfile", "return_to": VAR("sFileContent"),
         "fields": {"filePath": "$sDownloadPath$", "encoding": "UTF-8", "trimLeadingSpace": True, "trimTrailingSpace": True}},
    ]))
    parse = step("Parse the JSON", C([
        {"package": "Json", "command_key": "json#startsession", "return_to": SESSION("Todo"),
         "fields": {"inputType": "text", "data": "$sFileContent$"}},
        {"package": "Json", "command_key": "json#getnodevalue", "return_to": VAR("sTitle"),
         "fields": {"session": "Todo", "nodePath": "$.title"}},
        {"package": "Json", "command_key": "json#endsession", "fields": {"session": "Todo"}},
    ]))
    update = step("Write an updated copy", [
        str_assign("sUpdatedContent", "$sFileContent$ | reviewed-by: AAClaudeSkill"),
    ] + C([
        {"package": "LogToFile", "command_key": "logtofile#logtofile",
         "fields": {"filePath": "$sUpdatedPath$", "logContent": "$sUpdatedContent$", "appendTimestamp": False,
                    "logOption": "OVERWRITE_FILE", "encodingValue": "UTF8"}},
    ]))
    verify = step("Read the updated file back and verify", C([
        {"package": "TextFile", "command_key": "textfile#readfile", "return_to": VAR("sReadBack"),
         "fields": {"filePath": "$sUpdatedPath$", "encoding": "UTF-8", "trimLeadingSpace": True, "trimTrailingSpace": True}},
    ]) + [
        string_eq("sReadBack", "__placeholder__", [], []),
    ])
    cond = verify["children"][-1]
    for a in cond["attributes"][0]["attributes"]:
        if a["name"] == "value":
            a["value"] = {"type": "STRING", "expression": "$sUpdatedContent$"}
    cond["children"] = [bool_assign("bUpdateVerified", True)]
    cond["branches"] = [{"uid": __import__("uuid").uuid4().hex, "commandName": "else", "packageName": "If", "disabled": False,
                         "children": [bool_assign("bSuccess", False), str_assign("sErrorMessage", "The updated file did not read back with the text that was written.")]}]
    if debug:  # no try/catch: the failing step's real error surfaces as the run's error (first-run diagnosis)
        return _finish([init, download, read, parse, update, verify], variables, catalog)
    body = try_catch([download, read, parse, update, verify], [
        bool_assign("bSuccess", False),
        str_assign("sErrorMessage", "The file round trip failed; see this run's log for the underlying error."),
        try_catch(C([{"package": "Json", "command_key": "json#endsession", "fields": {"session": "Todo"}}]), [comment("Session was not open.")]),
    ])
    content = _finish([init, body], variables, catalog)
    if "SystemVariablesPackage" in catalog and not any(p["name"] == "SystemVariablesPackage" for p in content["packages"]) \
            and "GetDownloads" in json.dumps(content["nodes"]):
        sv = catalog["SystemVariablesPackage"]
        content["packages"].append({"name": "SystemVariablesPackage", "version": sv["packageVersion"], "settingsAttributes": []})
    return content


BUILDS = {
    "ApiRestRoundTrip": ("api_task", lambda cat: build_api_task(cat)),
    "FileRoundTrip_macOS": ("taskbot_macos", lambda cat: build_taskbot(cat, "taskbot_macos")),
    "FileRoundTrip_Windows": ("taskbot_windows", lambda cat: build_taskbot(cat, "taskbot_windows")),
}
DESCRIPTIONS = {
    "ApiRestRoundTrip": "Test-suite API Task: GETs a post from jsonplaceholder, parses it with Json, PUTs an edited copy, parses the echo and outputs the parsed values plus bSuccess/sErrorMessage.",
    "FileRoundTrip_macOS": "Test-suite macOS TaskBot: downloads a small JSON file, reads and parses it, writes an updated copy, reads that back and reports bUpdateVerified/bSuccess.",
    "FileRoundTrip_Windows": "Test-suite Windows TaskBot: downloads a small JSON file, reads and parses it, writes an updated copy, reads that back and reports bUpdateVerified/bSuccess.",
}
