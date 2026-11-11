"""A small Control Room in the shape `POST /v3/packages/versions/details` returns it (the keys read live from a tenant on
2026-11-10), so the catalog lookup, the preflight and the build flow can be tested with no tenant and no saved catalog.

`details_response()` is the raw answer; `catalog()` is what `build_catalog_from_package_details` makes of it. The packages
are cut down to what the tests need, but every structure the real ones use is here: a choice with nested fields (RADIO,
SELECT), a group, a tick box that adds a field, a default, a required return value, a condition, an iterator, a trigger,
a package variable, a deprecated action, an action for one platform only, and a script package."""

from __future__ import annotations

from scripts.build_catalog import build_catalog_from_package_details

REQUIRED = [{"name": "NOT_EMPTY", "value": ""}]
ALL = ["HEADLESS", "WINDOWS", "MAC_OS"]
DESKTOP = ["WINDOWS", "MAC_OS"]


def attr(name, kind, label="", required=False, description="", default=None, options=None, attributes=None, rules=None, hidden=False):
    return {"name": name, "type": kind, "label": label, "description": description, "hidden": hidden,
            "rules": (REQUIRED if required else []) + (rules or []), "options": options or [], "attributes": attributes or [],
            **({"defaultValue": default} if default is not None else {})}


def option(value, label, attributes=None):
    return {"value": value, "label": label, "attributes": attributes or []}


def command(name, label, description="", targets=ALL, attributes=None, returns=None, return_sub=None, return_required=False,
            deprecated=False, return_description=""):
    return {"name": name, "label": label, "description": description, "allowedAgentTargets": targets, "attributes": attributes or [],
            "returnType": returns or "UNDEFINED", "returnSubtype": return_sub or "UNDEFINED", "returnRequired": return_required,
            "returnLabel": "Assign the output to a variable" if returns else "", "returnDescription": return_description,
            "deprecated": deprecated, "documentationUrl": f"https://docs.example.com/{name}"}


def package(name, label, description, commands, version="1.0.0", **extra):
    return {"package": {"name": name, "label": label, "description": description, "packageVersion": version, "commands": commands,
                        "documentationUrl": f"https://docs.example.com/pkg/{name}", **extra}, "metaInfo": {"status": "DEFAULT"}}


def _rest_fields():
    return [
        attr("uriOption", "RADIO", "URI", required=True, default={"type": "STRING", "string": "text"}, options=[
            option("text", "Enter the URI", [attr("uri", "TEXT", required=True, description="e.g https://domainname.com/resource")]),
            option("credential", "Select credential as URI", [attr("uriCV", "CREDENTIAL", required=True)])]),
        attr("authenticationMode", "SELECT", "Authentication Mode", required=True, default={"type": "STRING", "string": "NoAuthentication"}, options=[
            option("NoAuthentication", "No Authentication"),
            option("Basic", "Basic", [attr("basicUserName", "CREDENTIAL", "Username", required=True),
                                      attr("basicPassword", "CREDENTIAL", "Password", required=True)])]),
        attr("advancedSetting", "GROUP", "Advanced options", attributes=[
            attr("captureFailureResponse", "CHECKBOX", "Capture failure response", default={"type": "BOOLEAN", "boolean": False}),
            attr("downloadFile", "CHECKBOX", "Download file", default={"type": "BOOLEAN", "boolean": False}, attributes=[
                attr("downloadFileName", "TEXT", "File path", required=True)]),
            attr("macNote", "HELP", description="Some authentication modes are not supported on macOS")]),
        attr("timeOut", "NUMBER", "Wait for action to complete (in milliseconds)", required=True, default={"type": "NUMBER", "number": "60000"},
             rules=[{"name": "GREATER_THAN", "value": "0"}]),
    ]


def details_response() -> dict:
    session = attr("session", "SESSION", "Session name", required=True)
    return {"list": [
        package("Step", "Step", "Groups actions into a named step.", [command("step", "Step", "Groups actions.", attributes=[attr("title", "TEXT", "Title")])]),
        package("Comment", "Comment", "Adds a comment.", [command("Comment", "Comment", "A note for the reader.", attributes=[attr("comment", "TEXTAREA", "Comment", required=True)])]),
        package("String", "String", "Performs various operations on a string.", [
            command("assign", "Assign", "Assigns or concatenates strings.", attributes=[attr("sourceString", "TEXTAREA", "Select the source string variable(s)/ value")],
                    returns="STRING", return_required=True),
            command("find", "Find", "Finds a substring in a string and returns its position.", attributes=[
                attr("sourceString", "TEXTAREA", "Source string", required=True), attr("findString", "TEXT", "Find string", required=True)],
                returns="NUMBER", return_required=True),
            command("toNumber", "To number", "Converts a string to a number.", attributes=[attr("sourceString", "TEXT", "Source string", required=True)],
                    returns="NUMBER", return_required=True),
        ], conditionals=[{"name": "stringVariable", "label": "String condition", "description": "Checks the string variable condition.",
                          "allowedAgentTargets": ["HEADLESS", "MAC_OS"], "attributes": [
                              attr("variable", "TEXTAREA", "Source value"),
                              attr("operator", "SELECT", "Operator", required=True, default={"type": "STRING", "string": "EQ"}, options=[
                                  option("EQ", "Equals to(=)"), option("NEQ", "Not equal to"), option("INCLUDE", "Includes"), option("NOTINCLUDE", "Does not Include")]),
                              attr("value", "TEXTAREA", "Target value")]}],
            variables=[{"name": "Newline", "type": "STRING", "description": "A line break", "allowedAgentTargets": ["HEADLESS"]},
                       {"name": "OldTab", "type": "STRING", "description": "", "deprecated": True, "allowedAgentTargets": ["HEADLESS"]}]),
        package("Boolean", "Boolean", "Operations on Boolean values.", [command("assign", "Assign", "Assigns a Boolean.", attributes=[
            attr("source", "TEXT", "Source"), attr("userDefined", "TEXT", "Value")], returns="BOOLEAN", return_required=True)]),
        package("Number", "Number", "Operations on numbers.", [command("assignToNumber", "Assign", "Assigns a number.", attributes=[
            attr("input", "NUMBER", "Number", required=True)], returns="NUMBER", return_required=True)]),
        package("If", "If", "Runs actions when a condition holds.", [command("if", "If", attributes=[attr("condition", "CONDITIONAL", "Condition")]),
                                                                    command("else", "Else")]),
        package("ErrorHandler", "Error handler", "Provides commands to handle the error in the bot.", [
            command("try", "Try", "Attempt a sequence of commands that might fail with an exception."),
            command("catch", "Catch", "Run a sequence of commands if the commands in Try fail.", attributes=[attr("exceptionType", "EXCEPTION", "Exception", required=True)])]),
        package("Rest", "REST Web Services", "Sends requests to and receives responses from a REST API.", [
            command("restGet", "Get method", "Retrieves information identified by parameters included in the URI.", targets=["HEADLESS", "MAC_OS"],
                    attributes=_rest_fields(), returns="DICTIONARY", return_sub="STRING", return_required=True,
                    return_description="Use 'Body' as key to fetch body of response"),
            command("restOld", "Get method (legacy)", "Old GET.", attributes=_rest_fields(), returns="DICTIONARY", deprecated=True)], version="3.26.1"),
        package("Json", "JSON utilities", "Extracts the required information from a JSON text or file.", [
            command("startSession", "Start session", "Starts a JSON session.", attributes=[
                attr("inputType", "RADIO", "Source", required=True, default={"type": "STRING", "string": "text"}, options=[
                    option("text", "Text", [attr("data", "TEXTAREA", "JSON text", required=True)]),
                    option("file", "File", [attr("filePath", "FILE", "File", required=True)])])], returns="SESSION"),
            command("getNodeValue", "Get node value", "Reads one value by its JSON path.", attributes=[session, attr("nodePath", "TEXT", "Node key or path", required=True)],
                    returns="STRING", return_required=True),
            command("endSession", "End session", "Ends a JSON session.", attributes=[session])]),
        package("Excel_MS", "Excel advanced", "Automates Microsoft Excel workbooks on a device.", [
            command("openSpreadsheet", "Open", "Opens a workbook.", targets=DESKTOP, attributes=[attr("filePath", "FILE", "File path", required=True)], returns="SESSION"),
            command("readExcelRow", "Read row", "Extracts data from a row and stores it in a list variable.", targets=DESKTOP, attributes=[session],
                    returns="LIST", return_sub="STRING", return_required=True),
            command("closeSpreadsheet", "Close", "Closes the workbook.", targets=DESKTOP, attributes=[session, attr("isSave", "CHECKBOX", "Save changes")])],
            iterators=[{"name": "loop.iterators.excel", "label": "For each row in worksheet", "description": "Iterator for each row in Excel.",
                        "allowedAgentTargets": DESKTOP, "returnType": "RECORD", "attributes": [session]}]),
        package("PDF", "PDF", "Automates various operations on a PDF file.", [
            command("extractText", "Extract text", "Extracts the text of a PDF document into a text file.", targets=["WINDOWS"],
                    attributes=[attr("filePath", "FILE", "PDF path", required=True)], returns="DICTIONARY")]),
        package("Delay", "Delay", "Pauses the automation for a set time.", [command("delay", "Delay", "Waits for a period of time.", attributes=[
            attr("delayType", "RADIO", "Delay", required=True, default={"type": "STRING", "string": "regular"}, options=[
                option("regular", "Regular delay", [attr("delayTime", "NUMBER", "Time", required=True), attr("timeUnit", "SELECT", "Unit", required=True, options=[
                    option("seconds", "Seconds"), option("milliseconds", "Milliseconds")])])])])]),
        package("Python", "Python Script", "Runs a Python script you write.", [
            command("runScript", "Run script", "Runs Python code.", attributes=[attr("script", "CODE", "Script", required=True)], returns="STRING")]),
        package("Emailtrigger", "Email trigger", "Starts an automation when an email arrives.", [],
                triggers=[{"name": "EmailTrigger", "label": "Email event", "description": "Start when a new email arrives in a mailbox.",
                           "allowedAgentTargets": DESKTOP, "returnType": "RECORD", "attributes": [attr("host", "TEXT", "Host", required=True)]}]),
    ]}


def catalog() -> dict:
    return build_catalog_from_package_details(details_response())
