"""Calling a published custom connector's actions from an API Task or TaskBot.

A connector action is a normal package command; what is unusual (found by publishing a connector and running it):
  * every command takes `session` (the name from an Authentication action; "Default" when the connector has none)
    and `baseUrl` (typed as CREDENTIAL, but a plain URL is fine)
  * the inputs are not named after the API's fields: the editor numbers them by position (id3, userid4, title5)
  * the result is a dictionary: response (text), statusCode (a NUMBER), headers, plus each field the connector maps
"""

import json
import os

import pytest

from scripts.aa_node_helpers import connector_call
from scripts.bot_builder import PlainValue, compile_steps, make_attribute_value

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures", "connectors")
PKG = "Claude JSONPlaceholder"
BASE = "https://jsonplaceholder.typicode.com"


@pytest.fixture
def catalog():
    with open(os.path.join(FIXTURES, "jsonplaceholder_package_catalog.json")) as f:
        return json.load(f)


def call(catalog, action, inputs=None, **kw):
    return connector_call(catalog, PKG, action, inputs or {}, return_to="dResult", base_url=BASE, **kw)


# ------------------------------------------------------------------ the literal CREDENTIAL value

def test_plain_value_is_written_as_the_editors_insecure_string():
    # The editor offers three modes for a CREDENTIAL field: Credential (vault), Variable, Insecure string. Insecure string is {"type": "STRING"},
    # as in real bots (Google Sheets userEmailAddress). {"type": "CREDENTIAL", "string": ...} also ran, but the editor shows that field empty
    # and flagged (found when a person opened the generated task).
    assert make_attribute_value("CREDENTIAL", PlainValue(BASE)) == {"type": "STRING", "string": BASE}


def test_a_bare_string_for_a_credential_field_is_still_refused():
    # The guard against pasting a real secret into a bot stays: only an explicit PlainValue gets through.
    with pytest.raises(Exception, match="no literal-value serialization"):
        make_attribute_value("CREDENTIAL", BASE)


# ------------------------------------------------------------------ building the call

def test_call_fills_session_and_base_url_and_names_the_command(catalog):
    s = call(catalog, "Get a post", {"id": "3"})
    assert s["package"] == PKG and s["command_key"] == "claude jsonplaceholder#getapost"
    assert s["fields"]["session"] == "Default" and isinstance(s["fields"]["baseUrl"], PlainValue) and s["fields"]["baseUrl"].text == BASE
    assert s["return_to"] == {"type": "VARIABLE", "variableName": "dResult"}


def test_inputs_are_given_by_the_apis_field_names_not_the_numbered_ones(catalog):
    s = call(catalog, "Update a post", {"id": "3", "userId": 7, "title": "T", "body": "B"})
    assert {k: v for k, v in s["fields"].items() if k not in ("session", "baseUrl")} == {"id3": "3", "userid4": 7, "title5": "T", "body6": "B"}


def test_an_optional_input_can_be_left_out(catalog):
    assert set(call(catalog, "List posts")["fields"]) == {"session", "baseUrl"}
    assert call(catalog, "List posts", {"userId": "2"})["fields"]["userid3"] == "2"


def test_a_missing_required_input_is_named(catalog):
    with pytest.raises(ValueError, match="'id'"):
        call(catalog, "Get a post")


def test_an_unknown_input_lists_the_valid_ones(catalog):
    with pytest.raises(ValueError, match="inputs are .case ignored.: id, userid, title, body"):
        call(catalog, "Update a post", {"ID": "1", "nope": 1, "id": 1, "userId": 1, "title": "t", "body": "b"})


def test_an_unknown_action_lists_the_available_ones(catalog):
    with pytest.raises(ValueError, match="Get a post.*List posts|List posts.*Get a post"):
        call(catalog, "Fetch a post", {"id": 1})


def test_input_names_match_ignoring_case_and_punctuation(catalog):
    s = call(catalog, "Get a post", {"Id": "3"})
    assert s["fields"]["id3"] == "3"


def test_a_session_name_can_be_given_for_connectors_with_authentication(catalog):
    assert call(catalog, "Get a post", {"id": "3"}, session="MyLogin")["fields"]["session"] == "MyLogin"


def test_the_package_must_be_in_the_catalog(catalog):
    with pytest.raises(ValueError, match="catalog"):
        connector_call(catalog, "Nope", "Get a post", {}, return_to="d", base_url=BASE)


# ------------------------------------------------------------------ through the real compiler

def test_the_step_compiles_to_the_node_shape_that_ran_on_a_real_api_task(catalog):
    node = compile_steps("api_task", catalog, [call(catalog, "Get a post", {"id": "3"})])[0]
    assert node["packageName"] == PKG and node["commandName"] == "GetAPost"
    assert node["attributes"] == [
        {"name": "session", "value": {"type": "STRING", "string": "Default"}},
        {"name": "baseUrl", "value": {"type": "STRING", "string": BASE}},
        {"name": "id3", "value": {"type": "STRING", "string": "3"}},
    ]
    assert node["returnTo"] == {"type": "VARIABLE", "variableName": "dResult"}


def test_a_number_input_compiles_as_a_number(catalog):
    node = compile_steps("api_task", catalog, [call(catalog, "Create a post", {"userId": 7, "title": "T", "body": "B"})])[0]
    user = next(a for a in node["attributes"] if a["name"] == "userid3")
    assert user["value"] == {"type": "NUMBER", "number": "7"}


# ------------------------------------------------------------------ the bot that ran live

def _connector_nodes(content):
    found = []

    def walk(nodes):
        for n in nodes:
            if n.get("packageName") == PKG:
                found.append(n)
            walk(n.get("children") or [])
    walk(content["nodes"])
    return found


def _without_uid(node):
    return {k: v for k, v in node.items() if k != "uid"}


def test_the_helpers_rebuild_exactly_the_nodes_of_the_api_task_that_ran_on_a_real_control_room(catalog):
    """tests/fixtures/live_runs/ConnectorCall_APITask.json ran COMPLETED against a published connector: Get 200, Create 201 (id 101),
    List 200, Get a user (an email back), Update (the new title back), Delete 200."""
    with open(os.path.join(os.path.dirname(__file__), "fixtures", "live_runs", "ConnectorCall_APITask.json")) as f:
        live = _connector_nodes(json.load(f))
    steps = [("Get a post", {"id": "3"}, "dPost"),
             ("Create a post", {"userId": 7, "title": "Hello from the plugin", "body": "A body"}, "dCreated"),
             ("List posts", {"userId": "2"}, "dList"),
             ("Get a user", {"id": "5"}, "dUser"),
             ("Update a post", {"id": "3", "userId": 1, "title": "New title", "body": "New body"}, "dUpdated"),
             ("Delete a post", {"id": "3"}, "dDeleted")]
    mine = compile_steps("api_task", catalog, [connector_call(catalog, PKG, a, i, return_to=r, base_url=BASE) for a, i, r in steps])
    assert [_without_uid(n) for n in mine] == [_without_uid(n) for n in live]


# ------------------------------------------------------------------ a connector with authentication (eBay)
# Its commands differ: the Authentication command takes session, baseUrl and the credential; every other command takes only
# `session` (no baseUrl) -- found by publishing the eBay connector and reading its catalog entry (ebay_package_catalog.json).

EBAY = "Claude eBay"


@pytest.fixture
def ebay():
    with open(os.path.join(FIXTURES, "ebay_package_catalog.json")) as f:
        return json.load(f)


def test_authentication_is_called_like_any_action_with_the_base_url_and_the_credential(ebay):
    from scripts.bot_builder import CredentialRef
    token = CredentialRef("EVScout", "ExampleLocker", "EBAY_TOKEN")
    s = connector_call(ebay, EBAY, "Authentication", {"token": token}, base_url="https://api.ebay.com", session="ebay")
    assert s["command_key"] == "claude ebay#authentication"
    assert s["fields"]["session"] == "ebay" and s["fields"]["baseUrl"].text == "https://api.ebay.com" and s["fields"]["token"] is token


def test_actions_of_an_authenticated_connector_take_no_base_url(ebay):
    s = connector_call(ebay, EBAY, "Search items", {"q": "tesla", "limit": 3}, return_to="dResult", session="ebay")
    assert s["fields"] == {"session": "ebay", "q2": "tesla", "limit7": 3}


def test_a_command_that_wants_a_base_url_says_so(ebay):
    with pytest.raises(ValueError, match="base_url"):
        connector_call(ebay, EBAY, "Authentication", {"token": "x"}, session="ebay")


def test_the_authenticated_nodes_compile(ebay):
    from scripts.bot_builder import CredentialRef
    steps = [connector_call(ebay, EBAY, "Authentication", {"token": CredentialRef("L", "K", "A")}, base_url="https://api.ebay.com", session="ebay"),
             connector_call(ebay, EBAY, "Get default category tree ID", {"marketplace_id": "EBAY_US"}, return_to="dTree", session="ebay")]
    auth, call = compile_steps("api_task", ebay, steps)
    assert [a["name"] for a in auth["attributes"]] == ["session", "baseUrl", "token"]
    assert [a["name"] for a in call["attributes"]] == ["session", "marketplaceId2"]


# ------------------------------------------------------------------ a token another step fetched, passed to a CREDENTIAL field

def test_a_variable_in_a_credential_field_is_saved_as_an_insecure_string_expression():
    # eBay's token (fetched with vault credentials by a REST step) went into the connector's `token` CREDENTIAL field this way and the
    # next calls were authorized. Nothing secret is written into the bot, only the variable's name.
    assert make_attribute_value("CREDENTIAL", PlainValue("$sEbayAccessToken$")) == {"type": "STRING", "expression": "$sEbayAccessToken$"}


def test_a_literal_without_a_variable_stays_a_literal():
    assert make_attribute_value("CREDENTIAL", PlainValue("https://api.ebay.com")) == {"type": "STRING", "string": "https://api.ebay.com"}


def test_the_helpers_rebuild_exactly_the_connector_nodes_of_the_ebay_task_that_ran_on_a_real_control_room(ebay):
    """tests/fixtures/live_runs/EbayConnector_APITask.json ran COMPLETED: the token came from the Credential Vault through a REST
    node, went into the connector's Authentication, and eight actions ran (seven answered 200; the made-up item group, 404)."""
    with open(os.path.join(os.path.dirname(__file__), "fixtures", "live_runs", "EbayConnector_APITask.json")) as f:
        live = [n for n in _all_nodes(json.load(f)["nodes"]) if n.get("packageName") == EBAY]
    session = "ebay"
    call = lambda action, inputs, ret: connector_call(ebay, EBAY, action, inputs, return_to=ret, session=session)
    steps = [connector_call(ebay, EBAY, "Authentication", {"token": PlainValue("$sEbayAccessToken$")}, base_url="https://api.ebay.com", session=session),
             call("Get default category tree ID", {"marketplace_id": "EBAY_US"}, "dTree"),
             call("Search items", {"q": "tesla model 3", "category_ids": "6001", "limit": "3"}, "dSearch"),
             call("Get an item", {"item_id": "$sItemIdEncoded$"}, "dItem"),
             call("Get an item by legacy ID", {"legacy_item_id": "$sLegacyId$"}, "dLegacy"),
             call("Suggest categories", {"category_tree_id": "$sTreeId$", "q": "tesla model 3"}, "dSuggest"),
             call("Get a category subtree", {"category_tree_id": "$sTreeId$", "category_id": "293"}, "dSubtree"),
             call("Get item aspects for a category", {"category_tree_id": "$sTreeId$", "category_id": "9355"}, "dAspects"),
             call("Get items in an item group", {"item_group_id": "999999999999"}, "dGroup")]
    mine = compile_steps("api_task", ebay, steps)
    assert [_without_uid(n) for n in mine] == [_without_uid(n) for n in live]


def _all_nodes(nodes):
    for n in nodes:
        yield n
        yield from _all_nodes(n.get("children") or [])
