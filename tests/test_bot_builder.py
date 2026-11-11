from __future__ import annotations

import pytest

from scripts.build_catalog import build_catalog, load_schema
from scripts.bot_builder import (
    TARGET_REQUIRED_TAG,
    TARGET_REQUIRED_TAGS,
    CredentialRef,
    UnknownCommandError,
    UnsupportedForTargetError,
    collect_packages_used,
    find_type_mismatches,
    make_attribute,
    make_attribute_value,
    make_node,
    new_uid,
    validate_command_for_target,
)
from pathlib import Path

FIXTURE = Path(__file__).parent / "fixtures" / "mini_schema.json"


def _catalog():
    return build_catalog(load_schema(str(FIXTURE)))


def test_target_required_tags():
    assert TARGET_REQUIRED_TAG["api_task"] == "HEADLESS"
    assert TARGET_REQUIRED_TAG["taskbot_windows"] == "WINDOWS"
    assert TARGET_REQUIRED_TAG["taskbot_macos"] == "MAC_OS"


def test_target_required_tags_plural_accepts_cloud_only_commands_for_api_task():
    """Regression: PythonAPITask and LogToFile's logToServer are both real
    building blocks of real, working api_task bots (confirmed live in
    UpsertListings) despite never listing "HEADLESS" in
    allowedAgentTargets -- only REALTIME_CLOUD/ONDEMAND_CLOUD. The old
    single-tag TARGET_REQUIRED_TAG wrongly rejected both."""
    assert "HEADLESS" in TARGET_REQUIRED_TAGS["api_task"]
    assert "REALTIME_CLOUD" in TARGET_REQUIRED_TAGS["api_task"]
    assert "ONDEMAND_CLOUD" in TARGET_REQUIRED_TAGS["api_task"]
    assert TARGET_REQUIRED_TAGS["taskbot_windows"] == {"WINDOWS", "HEADLESS"}
    assert TARGET_REQUIRED_TAGS["taskbot_macos"] == {"MAC_OS"}


def test_validate_command_for_target_succeeds_for_api_task():
    catalog = _catalog()
    entry = validate_command_for_target(catalog, "Database", "database#insertupdatedelete", "api_task")
    assert entry["commandName"] == "insertUpdateDelete"


_MAC_ONLY_CATALOG = {"AppleThing": {"packageKey": "AppleThing", "packageVersion": "1.0", "commands": {
    "applething#do": {"commandName": "do", "allowedAgentTargets": ["MAC_OS"], "attributes": []}}}}


def test_validate_command_for_target_rejects_wrong_target():
    # a MAC_OS-only command must be rejected for Windows and API Tasks
    for target in ("taskbot_windows", "api_task"):
        with pytest.raises(UnsupportedForTargetError):
            validate_command_for_target(_MAC_ONLY_CATALOG, "AppleThing", "applething#do", target)
    validate_command_for_target(_MAC_ONLY_CATALOG, "AppleThing", "applething#do", "taskbot_macos")


def test_headless_core_commands_are_valid_for_windows_taskbots():
    """Real Windows TaskBots use Step/If/Loop/String.assign/Json.startSession, which the catalog tags only
    HEADLESS+MAC_OS -- so HEADLESS must be accepted for taskbot_windows."""
    catalog = _catalog()
    entry = validate_command_for_target(catalog, "Database", "database#insertupdatedelete", "taskbot_windows")
    assert entry["commandName"] == "insertUpdateDelete"


def test_validate_command_for_target_rejects_unknown_command():
    catalog = _catalog()
    with pytest.raises(UnknownCommandError):
        validate_command_for_target(catalog, "Database", "database#doesnotexist", "api_task")


def test_validate_command_for_target_accepts_cloud_only_command_for_api_task():
    """A command tagged only REALTIME_CLOUD/ONDEMAND_CLOUD (no HEADLESS) --
    like PythonAPITask's real commands -- must still validate for
    target="api_task"."""
    catalog = {"PythonAPITask": {"packageVersion": "1.0.0", "commands": {
        "pythonapitask#pythonapitask.commands.executefunction": {
            "commandName": "executeFunction", "allowedAgentTargets": ["ONDEMAND_CLOUD", "REALTIME_CLOUD"],
            "attributes": [],
        },
    }}}
    entry = validate_command_for_target(catalog, "PythonAPITask", "pythonapitask#pythonapitask.commands.executefunction", "api_task")
    assert entry["commandName"] == "executeFunction"


def test_find_type_mismatches_flags_bare_number_var_in_string_field():
    """Regression: a REST `uri` (STRING) built with a bare $nLatitude$
    token, where nLatitude is a NUMBER variable -- confirmed live in the
    Control Room editor as a real, flagged type error (red "String"
    banner) before this checker existed."""
    variables = [{"name": "nLatitude", "type": "NUMBER"}]
    node = make_node("restGet", "Rest", [
        make_attribute("uri", "TEXT", "https://example.com?lat=$nLatitude$"),
    ])
    issues = find_type_mismatches([node], variables)
    assert len(issues) == 1
    assert "nLatitude" in issues[0]
    assert "NUMBER" in issues[0]


def test_find_type_mismatches_flags_bare_string_var_in_number_field():
    variables = [{"name": "sRaw", "type": "STRING"}]
    node = make_node("assignToNumber", "Number", [
        make_attribute("input", "NUMBER", "$sRaw$"),
    ])
    issues = find_type_mismatches([node], variables)
    assert len(issues) == 1
    assert "sRaw" in issues[0]


def test_find_type_mismatches_allows_explicit_conversion_suffix():
    variables = [{"name": "nLatitude", "type": "NUMBER"}]
    node = make_node("restGet", "Rest", [
        make_attribute("uri", "TEXT", "https://example.com?lat=$nLatitude.Number:toString$"),
    ])
    assert find_type_mismatches([node], variables) == []


def test_find_type_mismatches_allows_matching_types():
    variables = [{"name": "sMessage", "type": "STRING"}]
    node = make_node("restGet", "Rest", [
        make_attribute("uri", "TEXT", "https://example.com?msg=$sMessage$"),
    ])
    assert find_type_mismatches([node], variables) == []


def test_make_attribute_value_credential_ref_matches_confirmed_fixture_shape():
    """Confirmed against tests/fixtures/real_bots/UpsertListings.json's
    Database.connect "auth" attribute: {"type": "CREDENTIAL", "credential":
    {"name": "EVScout", "lockerName": "ExampleLocker", "attributeName":
    "NEON_DB_API_KEY"}}."""
    value = make_attribute_value("CREDENTIAL", CredentialRef("ExampleLocker", "EVScout", "NEON_DB_API_KEY"))
    assert value == {
        "type": "CREDENTIAL",
        "credential": {"name": "EVScout", "lockerName": "ExampleLocker", "attributeName": "NEON_DB_API_KEY"},
    }


def test_collect_packages_used_finds_package_only_used_by_a_wrapper_helper():
    """Regression: EbayListingsFetch and WeatherLookup_demo_v2 both
    hand-listed their packages and forgot "Step" -- used by every
    top-level node via a step() wrapper helper, easy to forget precisely
    because writing step(...) doesn't visually remind you it's a
    separate package. Confirmed live: the Control Room editor flagged
    this as "Missing package version" with a blank version for Step."""
    catalog = {
        "Step": {"packageVersion": "2.7.0"},
        "String": {"packageVersion": "5.12.6"},
    }
    step_node = make_node("step", "Step", [], children=[
        make_node("assign", "String", []),
    ])
    packages = collect_packages_used([step_node], catalog)
    assert packages == [
        {"name": "Step", "version": "2.7.0", "settingsAttributes": []},
        {"name": "String", "version": "5.12.6", "settingsAttributes": []},
    ]


def test_collect_packages_used_walks_branches():
    catalog = {"If": {"packageVersion": "3.8.0"}, "ErrorHandler": {"packageVersion": "2.13.0"}}
    catch_node = make_node("catch", "ErrorHandler", [])
    try_node = make_node("try", "ErrorHandler", [], branches=[catch_node])
    packages = collect_packages_used([try_node], catalog)
    assert packages == [{"name": "ErrorHandler", "version": "2.13.0", "settingsAttributes": []}]


def test_find_type_mismatches_walks_children():
    variables = [{"name": "nLatitude", "type": "NUMBER"}]
    child = make_node("restGet", "Rest", [
        make_attribute("uri", "TEXT", "https://example.com?lat=$nLatitude$"),
    ])
    parent = make_node("step", "Step", [], children=[child])
    issues = find_type_mismatches([parent], variables)
    assert len(issues) == 1


def test_new_uid_is_unique_and_uuid_shaped():
    a, b = new_uid(), new_uid()
    assert a != b
    assert len(a) == 36 and a.count("-") == 4


def test_make_node_shape():
    node = make_node("insertUpdateDelete", "Database", attributes=[{"name": "query", "value": {"type": "STRING", "string": "SELECT 1"}}])
    assert node["commandName"] == "insertUpdateDelete"
    assert node["packageName"] == "Database"
    assert node["attributes"][0]["name"] == "query"
    assert "uid" in node and len(node["uid"]) == 36
    assert node["disabled"] is False


def test_make_node_with_children_and_branches():
    child = make_node("throw", "ErrorHandler", attributes=[])
    node = make_node("if", "If", attributes=[], children=[child], branches=[])
    assert node["children"][0]["commandName"] == "throw"
    assert node["branches"] == []


from scripts.bot_builder import (
    ATTRIBUTE_TYPE_TO_DATA_TYPE,
    UnmappedAttributeTypeError,
    Var,
    compile_bot,
    make_attribute,
    make_attribute_value,
)


def test_make_attribute_value_literal_string():
    v = make_attribute_value("TEXTAREA", "SELECT 1")
    assert v == {"type": "STRING", "string": "SELECT 1"}


def test_make_attribute_value_literal_number():
    v = make_attribute_value("NUMBER", 60000)
    assert v == {"type": "NUMBER", "number": "60000"}


def test_make_attribute_value_literal_boolean():
    v = make_attribute_value("CHECKBOX", True)
    assert v == {"type": "BOOLEAN", "boolean": True}


def test_make_attribute_value_variable_reference_uses_expression():
    v = make_attribute_value("NUMBER", Var("myVar"))
    assert v == {"type": "NUMBER", "expression": "$myVar$"}


def test_make_attribute_value_unmapped_type_raises():
    import pytest
    with pytest.raises(UnmappedAttributeTypeError):
        make_attribute_value("PDFLOCATORMAP", "whatever")


def test_make_attribute_full_shape():
    attr = make_attribute("query", "TEXTAREA", "SELECT 1")
    assert attr == {"name": "query", "value": {"type": "STRING", "string": "SELECT 1"}}


def test_compile_bot_produces_full_top_level_shape():
    catalog = _catalog()
    steps = [
        {
            "package": "Database",
            "command_key": "database#insertupdatedelete",
            "fields": {"query": "DELETE FROM t WHERE 1=0", "timeOut": 60000, "session": "Default"},
        }
    ]
    bot = compile_bot("api_task", catalog, steps)

    assert set(bot.keys()) == {"triggers", "nodes", "variables", "packages", "properties", "workItemTemplateName"}
    assert bot["triggers"] == []
    assert bot["variables"] == []
    assert bot["packages"] == [{"name": "Database", "version": "5.6.6", "settingsAttributes": []}]

    node = bot["nodes"][0]
    assert node["commandName"] == "insertUpdateDelete"
    assert node["packageName"] == "Database"
    by_name = {a["name"]: a for a in node["attributes"]}
    assert by_name["query"]["value"] == {"type": "STRING", "string": "DELETE FROM t WHERE 1=0"}
    assert by_name["timeOut"]["value"] == {"type": "NUMBER", "number": "60000"}
    assert by_name["session"]["value"] == {
        "type": "SESSION",
        "sessionName": {"type": "STRING", "string": "Default"},
    }


def test_a_session_field_given_a_session_ref_dict_takes_the_plain_name():
    """session_ref() is the returnTo shape; handing it to a SESSION field would double-nest the name and the server
    rejects the save ("incompatible content")."""
    from scripts.bot_builder import make_attribute_value, session_ref
    assert make_attribute_value("SESSION", session_ref("Quote")) == {
        "type": "SESSION", "sessionName": {"type": "STRING", "string": "Quote"}}


def test_file2_and_code_attributes_use_the_shapes_real_bots_save():
    """File: Copy files' sourceFilePath (FILE2) saved as a FILE value in a TaskBot that ran on a device; PythonAPITask's
    script (CODE) is a STRING in tests/fixtures/real_bots/UpsertListings.json."""
    from scripts.bot_builder import make_attribute_value
    assert make_attribute_value("FILE2", "/tmp/a.csv") == {"type": "FILE", "string": "file:///tmp/a.csv"}
    assert make_attribute_value("CODE", "def f():\n    return 1\n") == {"type": "STRING", "string": "def f():\n    return 1\n"}


def test_compile_bot_rejects_step_invalid_for_target():
    import pytest
    from scripts.bot_builder import UnsupportedForTargetError

    catalog = _catalog()
    steps = [{"package": "AppleThing", "command_key": "applething#do", "fields": {}}]
    with pytest.raises(UnsupportedForTargetError):
        compile_bot("taskbot_windows", _MAC_ONLY_CATALOG, steps)


def test_compile_bot_rejects_unknown_field_name_with_valid_names_listed():
    from scripts.bot_builder import UnknownFieldError

    catalog = _catalog()
    steps = [
        {
            "package": "Database",
            "command_key": "database#insertupdatedelete",
            # "querry" is a typo for "query"
            "fields": {"querry": "SELECT 1"},
        }
    ]
    with pytest.raises(UnknownFieldError) as exc:
        compile_bot("api_task", catalog, steps)

    message = str(exc.value)
    assert "querry" in message
    assert "insertUpdateDelete" in message
    assert "query" in message and "timeOut" in message


def test_compile_bot_rejects_missing_required_field():
    from scripts.bot_builder import MissingRequiredFieldError

    catalog = _catalog()
    # "query" is marked required (NOT_EMPTY) in the catalog; omit it.
    steps = [
        {
            "package": "Database",
            "command_key": "database#insertupdatedelete",
            "fields": {"timeOut": 60000},
        }
    ]
    with pytest.raises(MissingRequiredFieldError) as exc:
        compile_bot("api_task", catalog, steps)

    message = str(exc.value)
    assert "query" in message
    assert "insertUpdateDelete" in message


from scripts.bot_builder import make_run_api_task_node, make_log_to_server_node, repository_file_url


def test_repository_file_url_matches_confirmed_fixture():
    """Confirmed against a real, live-built example (ForTraining)."""
    assert repository_file_url("Automation Anywhere\\Bots\\EVScout\\Tools\\EbayListingsFetch") == \
        "repository:///Automation%20Anywhere/Bots/EVScout/Tools/EbayListingsFetch"


def test_make_run_api_task_node_matches_confirmed_fixture_shape():
    """Confirmed against ForTraining's second runApiTask node (calling
    UpsertListings with no outputs): inputVariables use the target's own
    declared type with an "expression" $var$ token, even for a LIST
    input -- not a literal {"list": [...]}. No "returnTo" when there are
    no outputs to capture."""
    target_variables = [
        {"name": "lCleanListings", "type": "LIST", "input": True},
        {"name": "sSource", "type": "STRING", "input": True},
    ]
    node = make_run_api_task_node(
        target_variables,
        "Automation Anywhere\\Bots\\EVScout\\Tools\\UpsertListings",
        input_mapping={"lCleanListings": "lCleanListings", "sSource": "sSource"},
    )
    assert node["commandName"] == "runApiTask"
    assert node["packageName"] == "ApiTask"
    apitask_value = node["attributes"][0]["value"]
    assert apitask_value["type"] == "AUTOMATION"
    automation = apitask_value["automation"]
    assert automation["file"] == {"type": "FILE", "string": "repository:///Automation%20Anywhere/Bots/EVScout/Tools/UpsertListings"}
    assert automation["inputVariables"] == [
        {"key": "lCleanListings", "value": {"type": "LIST", "expression": "$lCleanListings$"}},
        {"key": "sSource", "value": {"type": "STRING", "expression": "$sSource$"}},
    ]
    assert "returnTo" not in node


def test_make_run_api_task_node_returnTo_for_outputs():
    target_variables = [{"name": "lCleanListings_output", "type": "LIST", "output": True}]
    node = make_run_api_task_node(
        target_variables,
        "Automation Anywhere\\Bots\\EVScout\\Tools\\EbayListingsFetch",
        output_mapping={"lCleanListings_output": "lCleanListings"},
    )
    assert node["returnTo"] == {
        "type": "DICTIONARY",
        "dictionary": [{"key": "lCleanListings_output", "value": {"type": "VARIABLE", "variableName": "lCleanListings"}}],
    }


def test_make_log_to_server_node_lowercases_variable_names():
    """Confirmed against two real, live-built examples this session
    (MarketcheckListingsFetch, EbayListingsFetch): variableMapNames are
    lowercased, not the CamelCase names as declared."""
    node = make_log_to_server_node("Fetching Variables", variable_names=["StartOffset", "sSource"], log_level="Info")
    assert node["commandName"] == "logToServer"
    assert node["packageName"] == "LogToFile"
    attrs = {a["name"]: a["value"] for a in node["attributes"]}
    assert attrs["textToLog"] == {"type": "STRING", "string": "Fetching Variables"}
    assert attrs["variables"] == {"type": "VARIABLEMAP", "variableMapNames": ["startoffset", "ssource"]}
    assert attrs["logLevel"] == {"type": "STRING", "string": "Info"}


from scripts.bot_builder import unwrap_aa_value


def test_unwrap_aa_value_string():
    assert unwrap_aa_value({"type": "STRING", "string": "ebay"}) == "ebay"


def test_unwrap_aa_value_number_integer_and_fractional():
    assert unwrap_aa_value({"type": "NUMBER", "number": "292"}) == 292
    assert isinstance(unwrap_aa_value({"type": "NUMBER", "number": "292"}), int)
    assert unwrap_aa_value({"type": "NUMBER", "number": "29.5"}) == 29.5


def test_unwrap_aa_value_boolean_from_aa_string_shape():
    """Regression: AA sends BOOLEAN values as the string "true"/"false", not
    a real JSON bool -- confirmed against real execution output
    (bSuccess: {"type": "BOOLEAN", "boolean": "true", ...})."""
    assert unwrap_aa_value({"type": "BOOLEAN", "boolean": "true"}) is True
    assert unwrap_aa_value({"type": "BOOLEAN", "boolean": "false"}) is False


def test_unwrap_aa_value_list_recurses():
    value = {
        "type": "LIST",
        "list": [
            {"type": "STRING", "string": "a"},
            {"type": "STRING", "string": "b"},
        ],
    }
    assert unwrap_aa_value(value) == ["a", "b"]


def test_unwrap_aa_value_dictionary_keyed_by_entry_key():
    value = {
        "type": "DICTIONARY",
        "dictionary": [
            {"key": "vin", "value": {"type": "STRING", "string": "5YJYGDEE8MF074560"}},
            {"key": "price", "value": {"type": "NUMBER", "number": "16995"}},
        ],
    }
    assert unwrap_aa_value(value) == {"vin": "5YJYGDEE8MF074560", "price": 16995}


def test_unwrap_aa_value_unrecognized_type_returned_as_is():
    value = {"type": "SOMETHING_UNSEEN", "weird": "shape"}
    assert unwrap_aa_value(value) == value


import json
from pathlib import Path as _Path
from scripts.bot_builder import make_conditional_attribute, make_iterator_attribute, Var, UnmappedAttributeTypeError

_REAL_BOTS_DIR = _Path(__file__).parent / "fixtures" / "real_bots"


def test_make_iterator_attribute_matches_real_fixture_shape():
    """Regression: byte-for-byte match against UpsertListings.json's real
    ForEachCleanListing loop's "iterator" attribute -- confirmed
    independently across three real fixtures."""
    real_bot = json.loads((_REAL_BOTS_DIR / "UpsertListings.json").read_text())

    def find_iterator_attr(nodes):
        for n in nodes:
            for a in n.get("attributes", []):
                if a.get("name") == "iterator":
                    return a
            found = find_iterator_attr(n.get("children", []))
            if found:
                return found
        return None

    real_attr = find_iterator_attr(real_bot["nodes"])
    assert real_attr is not None, "fixture must contain an iterator attribute"

    built = make_iterator_attribute("lCleanListings", return_to_variable="sCurrentCleanListingsRow")

    assert built == real_attr


def test_make_conditional_attribute_puts_attributes_as_sibling_of_value():
    """Regression: a previous hand-built attempt nested "attributes"
    inside "value" (a reasonable-looking guess given every other compound
    type in this file works that way) -- that's wrong and silently
    produces a malformed node. Confirmed shape puts them as siblings."""
    built = make_conditional_attribute(
        "condition", "numberVariable", "Number",
        sub_attributes=[
            make_attribute("variable", "NUMBER", Var("nCount")),
            {"name": "operator", "value": {"type": "STRING", "string": "NEQ"}},
            make_attribute("value", "NUMBER", 0),
        ],
    )
    assert set(built.keys()) == {"name", "attributes", "value"}
    assert "attributes" not in built["value"]
    assert built["value"] == {"type": "CONDITIONAL", "conditionalName": "numberVariable", "packageName": "Number"}
    assert built["attributes"][0] == {"name": "variable", "value": {"type": "NUMBER", "expression": "$nCount$"}}


def test_make_attribute_value_rejects_conditional_and_iterator_with_clear_error():
    """These compound types can't go through the normal make_attribute_value
    path (their child fields are a sibling "attributes" array, not nested
    in "value") -- confirm the error steers toward the real helpers instead
    of a generic "unmapped type" message."""
    with pytest.raises(UnmappedAttributeTypeError, match="make_conditional_attribute"):
        make_attribute("condition", "CONDITIONAL", "whatever")
    with pytest.raises(UnmappedAttributeTypeError, match="make_iterator_attribute"):
        make_attribute("iterator", "ITERATOR", "whatever")


from scripts.bot_builder import find_naming_issues, find_missing_step_titles


def test_find_naming_issues_flags_unprefixed_variables():
    """Regression: Control Room's own editor auto-suggests unprefixed
    names for REST action outputs -- confirmed present, unprefixed, in
    both a real fixture and a live-built bot from another session."""
    variables = [
        {"name": "sVehicleJSON", "type": "STRING"},
        {"name": "VinList", "type": "LIST"},
        {"name": "VehicleDict", "type": "DICTIONARY"},
        {"name": "CurrentVin", "type": "STRING"},
        {"name": "ApiResponse", "type": "DICTIONARY"},
    ]
    issues = find_naming_issues(variables)
    flagged_names = {i.split("'")[1] for i in issues}
    assert flagged_names == {"VinList", "VehicleDict", "CurrentVin", "ApiResponse"}


def test_find_naming_issues_accepts_both_boolean_conventions():
    variables = [
        {"name": "bIsValid", "type": "BOOLEAN"},
        {"name": "isFirstRow", "type": "BOOLEAN"},
        {"name": "hasMoreResults", "type": "BOOLEAN"},
        {"name": "LoopActive", "type": "BOOLEAN"},
    ]
    issues = find_naming_issues(variables)
    assert len(issues) == 1
    assert "LoopActive" in issues[0]


def test_find_naming_issues_ignores_unchecked_types():
    variables = [{"name": "MyCredential", "type": "CREDENTIAL"}]
    assert find_naming_issues(variables) == []


def test_find_missing_step_titles_flags_untitled_steps():
    """Regression: a real live-built bot pushed two Step nodes with
    "attributes": [] -- no title attribute at all."""
    nodes = [
        make_node("step", "Step", [], children=[
            make_node("step", "Step", [], children=[]),
        ]),
    ]
    issues = find_missing_step_titles(nodes)
    assert len(issues) == 2


def test_find_missing_step_titles_passes_titled_steps():
    nodes = [make_node("step", "Step", [make_attribute("title", "TEXT", "Fetch listings")], children=[])]
    assert find_missing_step_titles(nodes) == []


from scripts.bot_builder import compile_steps


def test_compile_steps_supports_return_to():
    """Regression: the flat {package, command_key, fields} step shape had
    no way to express a returnTo (capturing a command's result into a
    variable) -- real feedback from another session that had to bypass
    compile_bot entirely and hand-build with make_node for exactly this."""
    catalog = _catalog()
    steps = [{
        "package": "Database",
        "command_key": "database#insertupdatedelete",
        "fields": {"query": "SELECT 1", "timeOut": 30, "session": "Default"},
        "return_to": {"type": "VARIABLE", "variableName": "nRowsAffected"},
    }]
    nodes = compile_steps("api_task", catalog, steps)
    assert nodes[0]["returnTo"] == {"type": "VARIABLE", "variableName": "nRowsAffected"}


def test_compile_steps_supports_nested_children():
    """Regression: same gap for a command's own children (a Loop body, a
    Step's contents) -- previously unreachable via compile_bot."""
    catalog = _catalog()
    inner_step = {
        "package": "Database",
        "command_key": "database#insertupdatedelete",
        "fields": {"query": "SELECT 1", "timeOut": 30, "session": "Default"},
    }
    outer_steps = [{
        "package": "Database",
        "command_key": "database#insertupdatedelete",
        "fields": {"query": "SELECT 2", "timeOut": 30, "session": "Default"},
        "children": [inner_step],
    }]
    nodes = compile_steps("api_task", catalog, outer_steps)
    assert len(nodes) == 1
    assert len(nodes[0]["children"]) == 1
    assert nodes[0]["children"][0]["attributes"][0]["value"]["string"] == "SELECT 1"


def test_compile_steps_supports_prebuilt_branches():
    """Regression: same gap for "branches" (an If's else, an ErrorHandler's
    catch) -- a full sibling node with its own commandName/packageName,
    taken as-is rather than compiled as another instance of the parent's
    command."""
    catalog = _catalog()
    catch_node = make_node("catch", "ErrorHandler", [make_attribute("exceptionType", "EXCEPTION", "BotException")])
    steps = [{
        "package": "Database",
        "command_key": "database#insertupdatedelete",
        "fields": {"query": "SELECT 1", "timeOut": 30, "session": "Default"},
        "branches": [catch_node],
    }]
    nodes = compile_steps("api_task", catalog, steps)
    assert nodes[0]["branches"] == [catch_node]


def test_compile_bot_end_to_end_with_children_and_return_to():
    """The full compile_bot entry point, not just compile_steps directly --
    confirms the plumbing reaches all the way through."""
    catalog = _catalog()
    steps = [{
        "package": "Database",
        "command_key": "database#insertupdatedelete",
        "fields": {"query": "SELECT 1", "timeOut": 30, "session": "Default"},
        "return_to": {"type": "VARIABLE", "variableName": "nResult"},
        "children": [{
            "package": "Database",
            "command_key": "database#insertupdatedelete",
            "fields": {"query": "SELECT 2", "timeOut": 30, "session": "Default"},
        }],
    }]
    bot = compile_bot("api_task", catalog, steps)
    node = bot["nodes"][0]
    assert node["returnTo"] == {"type": "VARIABLE", "variableName": "nResult"}
    assert len(node["children"]) == 1


def test_compile_steps_supports_compound_attributes_bypassing_normal_field_construction():
    """Regression: a field passed via "compound_attributes" (pre-built,
    e.g. from make_iterator_attribute/make_conditional_attribute) must
    satisfy validate_step_fields's required-field check without going
    through make_attribute at all (which would reject CONDITIONAL/
    ITERATOR types by design). Uses "session" (a real required field on
    this fixture's command) as a stand-in compound attribute purely to
    exercise the plumbing -- the RADIO/GROUP-resolution half of this fix
    is exercised live against the real schema, see
    references/confirmed-node-shapes.md's worked Rest example."""
    catalog = _catalog()
    session_attr = {"name": "session", "value": {"type": "SESSION", "sessionName": {"type": "STRING", "string": "Default"}}}
    steps = [{
        "package": "Database",
        "command_key": "database#insertupdatedelete",
        "fields": {"query": "SELECT 1", "timeOut": 30},
        "compound_attributes": [session_attr],
    }]
    nodes = compile_steps("api_task", catalog, steps)
    attrs_by_name = {a["name"]: a for a in nodes[0]["attributes"]}
    assert attrs_by_name["session"] == session_attr
    assert attrs_by_name["query"]["value"]["string"] == "SELECT 1"


def test_make_attribute_value_dictionary_literal_auto_wraps_plain_values():
    result = make_attribute_value("DICTIONARY", {"billing": "acme corp", "count": 3, "active": True})
    assert result == {
        "type": "DICTIONARY",
        "dictionary": [
            {"key": "billing", "value": {"type": "STRING", "string": "acme corp"}},
            {"key": "count", "value": {"type": "NUMBER", "number": "3"}},
            {"key": "active", "value": {"type": "BOOLEAN", "boolean": True}},
        ],
    }


def test_make_attribute_value_list_literal_auto_wraps_plain_values():
    """Regression: LIST literal support previously required every item to
    already be a pre-tagged value dict -- confirmed real friction (a
    caller had to write its own string_list_value() helper just to build
    a literal LIST of strings). Plain Python values now auto-wrap."""
    result = make_attribute_value("LIST", ["a", "b", 3])
    assert result == {
        "type": "LIST",
        "list": [
            {"type": "STRING", "string": "a"},
            {"type": "STRING", "string": "b"},
            {"type": "NUMBER", "number": "3"},
        ],
    }


def test_make_attribute_value_list_literal_passes_through_pretagged_items():
    pretagged = [{"type": "STRING", "string": "already tagged"}]
    result = make_attribute_value("LIST", pretagged)
    assert result == {"type": "LIST", "list": pretagged}


def test_make_attribute_value_dictionary_literal_supports_nested_list():
    result = make_attribute_value("DICTIONARY", {"tags": ["a", "b"]})
    assert result == {
        "type": "DICTIONARY",
        "dictionary": [{"key": "tags", "value": {"type": "LIST", "list": [{"type": "STRING", "string": "a"}, {"type": "STRING", "string": "b"}]}}],
    }


from scripts.bot_builder import find_outdated_packages


def test_find_outdated_packages_flags_version_drift():
    bot_packages = [
        {"name": "Database", "version": "5.6.6", "settingsAttributes": []},
        {"name": "String", "version": "5.12.6", "settingsAttributes": []},
    ]
    active_versions = {"Database": "5.7.0", "String": "5.12.6"}

    issues = find_outdated_packages(bot_packages, active_versions)

    assert len(issues) == 1
    assert "Database" in issues[0]
    assert "5.6.6" in issues[0]
    assert "5.7.0" in issues[0]


def test_find_outdated_packages_empty_when_current():
    bot_packages = [{"name": "Database", "version": "5.6.6", "settingsAttributes": []}]
    active_versions = {"Database": "5.6.6"}
    assert find_outdated_packages(bot_packages, active_versions) == []


def test_find_outdated_packages_ignores_package_not_in_active_versions():
    """A package the tenant no longer reports as active (removed/disabled)
    -- nothing to compare against, so it's not flagged as "outdated"
    (that's a different situation this helper doesn't claim to cover)."""
    bot_packages = [{"name": "RetiredPkg", "version": "1.0.0", "settingsAttributes": []}]
    assert find_outdated_packages(bot_packages, {}) == []


from scripts.bot_builder import OAuthConnectionRef


def test_make_attribute_value_oauth_connection_matches_confirmed_fixture_shape():
    """Confirmed against two real fixtures (a TaskBot's Google Sheets v1
    "connect" and an API Task's Rest "restGet"), consistently across two
    different packages: {"type": "OAUTHCONNECTION", "oauthConnection":
    {"connectionName": ..., "isShared": bool}}."""
    value = make_attribute_value("OAUTHCONNECTION", OAuthConnectionRef("oli-capstone-project"))
    assert value == {
        "type": "OAUTHCONNECTION",
        "oauthConnection": {"connectionName": "oli-capstone-project", "isShared": False},
    }


def test_make_attribute_value_datetime_expression_matches_confirmed_fixture_shape():
    """Confirmed against a real fixture (Datetime.toString's "source"
    field): {"type": "DATETIME", "expression": "$dConvertedDate$"}."""
    value = make_attribute_value("DATETIME", "$dConvertedDate$")
    assert value == {"type": "DATETIME", "expression": "$dConvertedDate$"}


def test_make_attribute_value_datetime_literal_still_unmapped():
    """No confirmed shape exists for a DATETIME literal (every real usage
    found so far is a bare variable reference) -- must not guess one."""
    with pytest.raises(UnmappedAttributeTypeError):
        make_attribute_value("DATETIME", "2026-01-01")


def test_file_attribute_shapes_match_real_taskbots():
    # confirmed against real TaskBots (LogToFile.logToFile, Browser.downloadFile, File.openFile)
    assert make_attribute_value("FILE", "$sLogFile$") == {"type": "FILE", "expression": "file://$sLogFile$"}
    assert make_attribute_value("FILE", "file://$SystemVariablesPackage:UserDownloadsDirectory$/c.xlsx") == {
        "type": "FILE", "expression": "file://$SystemVariablesPackage:UserDownloadsDirectory$/c.xlsx"}
    assert make_attribute_value("FILE", "file:///Users/example.user/Downloads/test.txt") == {
        "type": "FILE", "string": "file:///Users/example.user/Downloads/test.txt"}
    assert make_attribute_value("FILE", "/tmp/a.txt") == {"type": "FILE", "string": "file:///tmp/a.txt"}
    assert make_attribute_value("FILE", Var("sP")) == {"type": "FILE", "expression": "file://$sP$"}


# --- nested attributes under CHECKBOX / BOOLEAN (message-box "close after N seconds" class) ---

_MSGBOX_ENTRY = {
    "commandName": "messageBox",
    "attributes": [
        {"name": "title", "type": "TEXT", "required": True, "attributes": [], "options": []},
        {"name": "closeMsgBox", "type": "CHECKBOX", "required": False, "options": [], "attributes": [
            {"name": "timeOut", "type": "NUMBER", "required": True, "attributes": [], "options": []},
        ]},
    ],
}


def test_checked_checkbox_requires_its_required_child():
    """Regression: a message box with closeMsgBox=True and no timeOut passed validation
    and then failed at run time."""
    from scripts.bot_builder import MissingRequiredFieldError, validate_step_fields
    with pytest.raises(MissingRequiredFieldError, match="timeOut"):
        validate_step_fields(_MSGBOX_ENTRY, "MessageBox", {"title": "t", "closeMsgBox": True})


def test_checked_checkbox_accepts_its_child():
    from scripts.bot_builder import validate_step_fields
    validate_step_fields(_MSGBOX_ENTRY, "MessageBox", {"title": "t", "closeMsgBox": True, "timeOut": 5})


def test_unchecked_checkbox_does_not_require_or_allow_child():
    from scripts.bot_builder import UnknownFieldError, validate_step_fields
    validate_step_fields(_MSGBOX_ENTRY, "MessageBox", {"title": "t", "closeMsgBox": False})
    validate_step_fields(_MSGBOX_ENTRY, "MessageBox", {"title": "t"})
    with pytest.raises(UnknownFieldError, match="timeOut"):
        validate_step_fields(_MSGBOX_ENTRY, "MessageBox", {"title": "t", "closeMsgBox": False, "timeOut": 5})


def test_collect_packages_used_includes_the_package_a_condition_or_iterator_comes_from():
    """Regression (live): a bot whose only If used the Boolean condition (no Boolean assign anywhere) was deployed without
    Boolean in its manifest and failed: "couldn't find the while condition ... from package ..."."""
    from scripts.aa_node_helpers import if_bool_eq, step
    catalog = {n: {"packageVersion": "1.0.0"} for n in ("Step", "If", "Boolean", "Excel_MS", "Loop")}
    packages = collect_packages_used([step("s", [if_bool_eq("bLogging", True, [])])], catalog)
    assert {p["name"] for p in packages} == {"Step", "If", "Boolean"}

    from scripts.aa_node_helpers import excel_row_iterator
    loop = {"uid": "l", "commandName": "loop.commands.start", "packageName": "Loop", "children": [],
            "attributes": [excel_row_iterator("S", "rRow")]}
    assert "Excel_MS" in {p["name"] for p in collect_packages_used([loop], catalog)}


# ---- credential-typed fields, as the editor reads them (its validator maps the saved value to a mode, then checks the mode)
from scripts.bot_builder import find_credential_field_issues


def _node_with(value, children=None):
    return {"uid": "u", "commandName": "authentication", "packageName": "P", "disabled": False,
            "attributes": [{"name": "baseUrl", "value": value}], "children": children or []}


def test_credential_literal_is_flagged_because_the_editor_shows_it_empty():
    # Live: {"type": "CREDENTIAL", "string": ...} runs, but the editor reads no mode from it and reports baseUrl.credentialPicker "Cannot be empty".
    issues = find_credential_field_issues([_node_with({"type": "CREDENTIAL", "string": "https://api.ebay.com"})], [])
    assert len(issues) == 1 and "baseUrl" in issues[0] and "empty" in issues[0]


def test_credential_variable_must_be_a_credential_typed_variable():
    # Live: Variable mode over a STRING variable -> token.credentialExpression "Invalid expression".
    node = _node_with({"type": "CREDENTIAL", "expression": "$sToken$"})
    assert "credential-typed" in find_credential_field_issues([node], [{"name": "sToken", "type": "STRING"}])[0]
    assert find_credential_field_issues([node], [{"name": "sToken", "type": "CREDENTIAL"}]) == []


def test_credential_picker_needs_locker_credential_and_attribute():
    full = {"type": "CREDENTIAL", "credential": {"lockerName": "L", "name": "C", "attributeName": "A"}}
    assert find_credential_field_issues([_node_with(full)], []) == []
    partial = {"type": "CREDENTIAL", "credential": {"lockerName": "L", "name": "C", "attributeName": ""}}
    assert "attribute" in find_credential_field_issues([_node_with(partial)], [])[0]


def test_insecure_string_in_a_credential_field_is_clean_and_children_are_walked():
    ok = _node_with({"type": "STRING", "expression": "$sToken$"})
    assert find_credential_field_issues([ok], [{"name": "sToken", "type": "STRING"}]) == []
    nested = _node_with({"type": "STRING", "string": "x"}, children=[_node_with({"type": "CREDENTIAL", "string": "y"})])
    assert len(find_credential_field_issues([nested], [])) == 1


@pytest.mark.parametrize("given", [
    "Automation Anywhere\Bots\X\T",
    "Automation Anywhere/Bots/X/T",
    "Automation%20Anywhere/Bots/X/T",
    "repository:///Automation%20Anywhere/Bots/X/T",
    "repository:///Automation%20Anywhere/Bots/X/T?fileId=123",
])
def test_repository_file_url_is_idempotent(given):
    """A path read back from an existing node is already encoded; encoding it again broke skill, API Task and Bot nodes."""
    assert repository_file_url(given) == "repository:///Automation%20Anywhere/Bots/X/T"


def test_literal_doubles_every_dollar_so_nothing_reads_as_a_variable():
    """Verified live 2026-11-10: the expression "=SUM($$C$$2:$$C$$4)" runs as "=SUM($C$2:$C$4)"."""
    from scripts.bot_builder import Literal, make_attribute_value
    assert make_attribute_value("TEXT", "=SUM($C$2:$C$4)") == {"type": "STRING", "expression": "=SUM($C$2:$C$4)"}      # $C$ reads as a variable
    assert make_attribute_value("TEXT", Literal("=SUM($C$2:$C$4)")) == {"type": "STRING", "expression": "=SUM($$C$$2:$$C$$4)"}
    assert make_attribute_value("TEXT", Literal("no dollars")) == {"type": "STRING", "string": "no dollars"}


def test_read_file_gets_both_trim_flags_unless_given():
    """Verified live: TextFile ReadFile without the two trim checkboxes fails the run with 'unexpected error null'."""
    from scripts.bot_builder import compile_steps
    catalog = {"TextFile": {"packageKey": "textfile", "packageVersion": "1.0.0", "commands": {"textfile#readfile": {
        "commandName": "readFile", "label": "Read", "allowedAgentTargets": ["WINDOWS", "HEADLESS", "MAC_OS"], "attributes": [
            {"name": "filePath", "type": "FILE", "required": True, "attributes": [], "options": []},
            {"name": "trimLeadingSpace", "type": "CHECKBOX", "required": False, "attributes": [], "options": []},
            {"name": "trimTrailingSpace", "type": "CHECKBOX", "required": False, "attributes": [], "options": []}]}}}}
    def attrs(fields):
        node = compile_steps("taskbot_windows", catalog, [{"package": "TextFile", "command_key": "textfile#readfile", "fields": fields}])[0]
        return {a["name"]: a["value"] for a in node["attributes"]}
    got = attrs({"filePath": "C:/Temp/a.txt"})
    assert got["trimLeadingSpace"] == {"type": "BOOLEAN", "boolean": False} and got["trimTrailingSpace"] == {"type": "BOOLEAN", "boolean": False}
    assert attrs({"filePath": "C:/Temp/a.txt", "trimLeadingSpace": True})["trimLeadingSpace"] == {"type": "BOOLEAN", "boolean": True}


def test_a_package_variable_brings_its_package_into_the_manifest():
    """Verified live: $System:Date$ deployed only once System was in the packages list ('could not find variable Date in package System')."""
    from scripts.bot_builder import collect_packages_used
    catalog = {"String": {"packageVersion": "1"}, "System": {"packageVersion": "3.18.2"}, "Step": {"packageVersion": "1"}}
    node = {"uid": "u", "commandName": "assign", "packageName": "String", "attributes": [
        {"name": "sourceString", "value": {"type": "STRING", "expression": "$System:Date.DateTime:toString(\"yyyyMMdd\")$"}}]}
    assert [p["name"] for p in collect_packages_used([node], catalog)] == ["String", "System"]
    node["attributes"][0]["value"] = {"type": "STRING", "string": "Pay $500: now"}
    assert [p["name"] for p in collect_packages_used([node], catalog)] == ["String"]


def test_a_number_system_variable_in_text_brings_system_and_number():
    """$System:Day$ is a NUMBER; in text it is converted inline ($System:Day.Number:toString$), as in a bot built in the editor."""
    from scripts.bot_builder import collect_packages_used
    catalog = {"MessageBox": {"packageVersion": "3.8.1"}, "Number": {"packageVersion": "3.11.5"}, "System": {"packageVersion": "3.18.2"}}
    node = {"uid": "u", "commandName": "messageBox", "packageName": "MessageBox", "attributes": [
        {"name": "content", "value": {"type": "STRING", "expression": "Day: $System:Day.Number:toString$"}}]}
    assert [p["name"] for p in collect_packages_used([node], catalog)] == ["MessageBox", "Number", "System"]
