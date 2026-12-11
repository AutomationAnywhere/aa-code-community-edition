"""Compile a target-aware, declarative step list into AA bot JSON."""

from __future__ import annotations
import json
import re
import urllib.parse
import uuid

# A command is usable for a target if it's tagged with ANY of these, not
# necessarily all. api_task accepts more than just "HEADLESS": commands
# whose allowedAgentTargets only lists REALTIME_CLOUD/ONDEMAND_CLOUD (e.g.
# PythonAPITask, LogToFile's "Log to Server") are also real, valid
# building blocks of a real api_task bot -- confirmed live, since
# UpsertListings (a real, working api_task built by the user) uses
# PythonAPITask successfully despite it never listing "HEADLESS". An
# earlier version of this dict required an exact single tag match and
# wrongly rejected both of those commands for api_task.
TARGET_REQUIRED_TAGS = {
    "api_task": {"HEADLESS", "REALTIME_CLOUD", "ONDEMAND_CLOUD"},
    # HEADLESS commands (Step, If, Loop, Comment, String, Json, Rest, ...) are the shared "core" set that
    # also runs on Windows Bot Agents: real Windows TaskBots in the tenant use Step/If/Loop/String.assign
    # (UniversalClawAgent_Windows) and Json.startSession (W2 Form Document Automation, which also uses
    # Windows-only Document-Extraction), all tagged only HEADLESS+MAC_OS. Requiring a literal "WINDOWS"
    # tag wrongly rejected them (found while building the end-to-end Windows TaskBot).
    "taskbot_windows": {"WINDOWS", "HEADLESS"},
    "taskbot_macos": {"MAC_OS"},
}
# Backward-compatible singular alias some callers may still import; picks
# the tag most commands actually use for that target.
TARGET_REQUIRED_TAG = {
    "api_task": "HEADLESS",
    "taskbot_windows": "WINDOWS",
    "taskbot_macos": "MAC_OS",
}


class UnknownCommandError(Exception):
    """Raised when a (package, command) pair is not in the catalog at all."""


class UnsupportedForTargetError(Exception):
    """Raised when a command exists but isn't valid for the requested target."""


class UnknownFieldError(Exception):
    """Raised when a step field name is not an attribute of that command."""


class MissingRequiredFieldError(Exception):
    """Raised when a step omits an attribute the catalog marks required."""


def new_uid() -> str:
    return str(uuid.uuid4())


def validate_command_for_target(catalog: dict, package_name: str, command_key: str, target: str) -> dict:
    if target not in TARGET_REQUIRED_TAGS:
        raise ValueError(f"Unknown target {target!r}; must be one of {sorted(TARGET_REQUIRED_TAGS)}")

    package = catalog.get(package_name)
    entry = package["commands"].get(command_key) if package else None
    if entry is None:
        raise UnknownCommandError(
            f"{package_name}:{command_key} is not in the catalog. "
            "Either the package isn't enabled in this Control Room, or the "
            "schema extraction needs to be re-run."
        )

    acceptable_tags = TARGET_REQUIRED_TAGS[target]
    if acceptable_tags.isdisjoint(entry["allowedAgentTargets"]):
        raise UnsupportedForTargetError(
            f"{package_name}:{entry['commandName']} does not support target "
            f"{target!r} (needs one of {sorted(acceptable_tags)!r}, has "
            f"{entry['allowedAgentTargets']!r})."
        )

    return entry


def make_node(command_name: str, package_name: str, attributes: list, children: list | None = None, branches: list | None = None, return_to: dict | None = None) -> dict:
    node = {
        "uid": new_uid(),
        "commandName": command_name,
        "packageName": package_name,
        "disabled": False,
        "attributes": attributes,
    }
    if children is not None:
        node["children"] = children
    if branches is not None:
        node["branches"] = branches
    if return_to is not None:
        node["returnTo"] = _normalize_return_to(return_to)
    return node


def session_ref(name: str) -> dict:
    """returnTo (or value) for a SESSION: Json/Python/Database sessions use the NESTED shape. A bare string sessionName
    is rejected on push ("incompatible content")."""
    return {"type": "SESSION", "sessionName": {"type": "STRING", "string": name}, "sessionTarget": "LOCAL"}


def _normalize_return_to(rt):
    """Accept the easy spellings and emit the shape Control Room saves: a bare variable name becomes a VARIABLE returnTo, and
    a SESSION whose sessionName is a plain string (or has no sessionTarget) is nested properly."""
    if isinstance(rt, str):
        return {"type": "VARIABLE", "variableName": rt}
    if isinstance(rt, dict) and rt.get("type") == "SESSION":
        name = rt.get("sessionName")
        if isinstance(name, str):
            return session_ref(name)
        rt = {**rt}
        rt.setdefault("sessionTarget", "LOCAL")
    return rt


class UnmappedAttributeTypeError(Exception):
    """Raised when an AttributeType has no confirmed DataType mapping yet."""


class Var:
    """Marks a step-field value as a reference to an existing bot variable."""

    def __init__(self, name: str):
        self.name = name


class Literal:
    """Marks a STRING field value as literal text in which NO dollar sign starts a variable: an Excel formula with absolute references
    (`=SUM($C$2:$C$4)`), a price list (`Pay $500 and $1,200.50`). Without it a `$..$` pair that looks like a token is read as a variable.
    Saved as an expression with every dollar doubled (`=SUM($$C$$2:$$C$$4)`), the editor's own escape; see text_value for what was run."""

    def __init__(self, text: str):
        self.text = text


class CredentialRef:
    """Marks a CREDENTIAL-typed field value as a reference to a Credential
    Vault attribute -- e.g. Basic Auth's basicUserName/basicPassword, or
    Database.connect's "auth" field. Confirmed shape (tests/fixtures/
    real_bots/UpsertListings.json, Database.connect's "auth" attribute,
    referencing locker "ExampleLocker" / credential "EVScout" / attribute
    "NEON_DB_API_KEY"): {"type": "CREDENTIAL", "credential": {"name":
    credential_name, "lockerName": locker_name, "attributeName":
    attribute_name}}. Prefer this over an insecure-string input variable
    whenever a matching Credential Vault entry already exists -- ask the
    user where the value lives (locker/credential/attribute names) rather
    than defaulting to a plaintext input; only fall back to an insecure
    string when the user explicitly asks for that (as they did for the
    first Twilio build in this skill's history) or no vault entry exists
    yet."""

    def __init__(self, locker_name: str, credential_name: str, attribute_name: str):
        self.locker_name = locker_name
        self.credential_name = credential_name
        self.attribute_name = attribute_name


class PlainValue:
    """A typed-in value for a CREDENTIAL-typed field when it is NOT a secret held in the bot: the editor's "Insecure string" mode.
    A custom connector's `baseUrl` (typed CREDENTIAL though it is just a URL) and its Authentication token (a variable another step
    filled) are the cases that exist. Serializes as {"type": "STRING", "string": text}, or {"type": "STRING", "expression": text} when
    the text has a $variable$ in it -- the form real bots use for such fields (Google Sheets' userEmailAddress) and the one that ran.
    {"type": "CREDENTIAL", "string": ...} also ran, but the editor shows that field as empty and flags it, so the bot looks broken
    to whoever opens it. A real secret goes through CredentialRef (Credential Vault); a bare str for a CREDENTIAL field is still
    refused on purpose."""

    def __init__(self, text: str):
        self.text = text


class OAuthConnectionRef:
    """Marks an OAUTHCONNECTION-typed field value as a reference to an
    existing OAuth Connection (Control Room's separate auth mechanism for
    packages like Google Sheets/Gmail/Calendar, distinct from
    CredentialRef/Credential Vault). Confirmed shape, consistently across
    TWO different packages in two real fixtures (tests/fixtures/real_bots/
    OpportunityIntakeListener.json's Google Sheets v1 "connect", and
    ExecutiveAssistantAgentFetchEmails.json's Rest "restGet"/"restPost"
    "oAuthConnection" field): {"type": "OAUTHCONNECTION", "oauthConnection":
    {"connectionName": ..., "isShared": bool}}. `connectionName` references
    a connection the user already set up in Control Room (Package ->
    OAuth Connections) -- this doesn't create one, just points at it, the
    same relationship CredentialRef has to the Credential Vault. Ask the
    user for the exact connection name rather than guessing it."""

    def __init__(self, connection_name: str, is_shared: bool = False):
        self.connection_name = connection_name
        self.is_shared = is_shared


# Confirmed empirically against real bot JSON + the schema dump — see spec
# "AA native datatypes". Extend only after confirming a new mapping the same
# way: find a real bot attribute of that AttributeType and read its
# value.type off the actual saved JSON.
ATTRIBUTE_TYPE_TO_DATA_TYPE = {
    "TEXT": "STRING",
    "TEXTAREA": "STRING",
    "SELECT": "STRING",
    "RADIO": "STRING",
    "NUMBER": "NUMBER",
    "CHECKBOX": "BOOLEAN",
    "BOOLEAN": "BOOLEAN",   # e.g. BrowserAutomation StartSessionWebAutomation "headless"; same saved shape as CHECKBOX
    "SESSION": "SESSION",
    "EXCEPTION": "EXCEPTION",
    "CREDENTIAL": "CREDENTIAL",
    "ENTRYLIST": "LIST",
    "LIST": "LIST",
    "DICTIONARY": "DICTIONARY",
    "VARIABLE": "VARIABLE",
    # CONDITIONAL (If's "condition") and ITERATOR (Loop's "iterator") are
    # registered here so make_attribute_value recognizes the type and gives
    # the clear "use make_conditional_attribute/make_iterator_attribute
    # instead" error below, rather than the generic "no confirmed DataType
    # mapping" one -- both AttributeType and DataType are literally
    # "CONDITIONAL"/"ITERATOR" in the catalog, same identity pattern as
    # EXCEPTION above.
    "CONDITIONAL": "CONDITIONAL",
    "ITERATOR": "ITERATOR",
    "OAUTHCONNECTION": "OAUTHCONNECTION",
    "DATETIME": "DATETIME",
    # FILE: a local-path (or repository://) field, e.g. TextFile.readFile / LogToFile.logToFile /
    # Browser.downloadFile "filePath". Confirmed against real TaskBots in the tenant: a literal is
    # {"type": "FILE", "string": "file:///Users/x/a.txt"}; with a $token$ it is
    # {"type": "FILE", "expression": "file://$sPath$"} -- note the "file://" prefix, which is part of the
    # saved value. make_attribute_value adds it when you pass a bare path.
    "FILE": "FILE",
    "FILE2": "FILE",   # File: Copy files / Rename / Delete, CsvTxt: Open. Same saved shape as FILE (a TaskBot using it ran on a device)
    "CODE": "STRING",  # PythonAPITask openScript "script": a STRING in tests/fixtures/real_bots/UpsertListings.json
    # VARIABLEMAP2 (Log to Server's "variables"): confirmed against a Log to Server node saved by Control Room --
    # {"type": "VARIABLEMAP", "variableMapNames": ["sfilepath", ...]} with the names LOWERCASED.
    "VARIABLEMAP2": "VARIABLEMAP",
}

_LITERAL_VALUE_KEY = {
    "STRING": "string",
    "NUMBER": "number",
    "BOOLEAN": "boolean",
    "LIST": "list",
}

# Matches an AA variable-reference token embedded in a STRING literal, e.g.
# "$valuesClause$", "$sTaxID.String:length$", "$lCleanRowParts[0]$", or
# "$ApiResponse{"Response"}$" — a "$", then a name that starts with a
# letter/underscore (never a digit) and runs on with no spaces and no
# second "$" until the closing "$". AA variable/property/index-access
# tokens use letters, digits, underscore, ".", ":", "[]", "{}" and quotes
# inside, but never contain a literal space or a bare "$" — real dollar
# amounts do (e.g. "Price: $100 or $200": each "$" is immediately followed
# by a digit, and/or the run between two "$" contains a space), so
# requiring "starts with letter/underscore" + "no internal space" rules
# those out while still matching every real $name$-style token observed
# in all four real bot fixtures (tests/fixtures/real_bots/*.json).
#
# Known limitation (accepted for v1): this is a heuristic based on AA's
# observed variable-token shape, not a guarantee. A literal string that
# happens to contain a "$identifierlike$" substring with no internal space
# that is NOT actually a variable reference (e.g. plain text mentioning
# "$fooBar$" verbatim, with no space inside) would still be misclassified
# as an expression. No such case has been observed in the real bot
# fixtures; revisit if one turns up.
#
# THE DOLLAR RULE (see text_value below, which applies it): in an expression a literal dollar sign is written `$$`.
# Once a field holds even one real $token$ it is saved as an "expression" and Control Room's deploy-time preprocessing
# scans the WHOLE text for "$". Two unescaped literal dollars then read as one variable ("$500 and $1,200.50" is the
# "variable" `500 and `) and the deploy fails with a generic "preprocessing error" that names no field. Doubling every
# literal dollar avoids it; text_value/escape_dollars do that for a lone dollar, so callers write text naturally.
# Whitespace is allowed only inside a double-quoted key, so `$dRow{"First Name"}$` is one token while
# "Pay $abc and $def" (a space outside quotes between the two dollar signs) is still plain text.
_VARIABLE_TOKEN_PATTERN = re.compile(r'\$[A-Za-z_](?:"(?:[^"\\]|\\.)*"|[^\s$"])*\$')


def scan_text(text: str):
    """Split text into ("token", "$name$"), ("escaped", "$$"), ("dollar", "$") and ("text", ...) pieces, left to right.
    A `$variable$` token wins over an escape, so "$sA$$sB$" is two tokens, not a token, an escape and text."""
    i, start, n = 0, 0, len(text)
    while i < n:
        if text[i] != "$":
            i += 1
            continue
        if start < i:
            yield "text", text[start:i]
        m = _VARIABLE_TOKEN_PATTERN.match(text, i)
        if m:
            yield "token", m.group(0)
            i = m.end()
        elif text.startswith("$$", i):
            yield "escaped", "$$"
            i += 2
        else:
            yield "dollar", "$"
            i += 1
        start = i
    if start < n:
        yield "text", text[start:]


def variable_tokens(text) -> list:
    """The `$variable$` tokens in `text`, in order, ignoring escaped dollars: "$$abc$$" holds none."""
    return [piece for kind, piece in scan_text(text) if kind == "token"] if isinstance(text, str) else []


def has_variable_token(text) -> bool:
    """True when `text` holds at least one `$variable$` token."""
    return bool(variable_tokens(text))


def escape_dollars(text: str, all_literal: bool = False) -> str:
    """Write `text` the way Control Room wants it in an expression: every dollar sign that is not part of a `$variable$`
    token doubled. `$$` already in the text is kept (it is how a person types one dollar in the editor). With `all_literal`
    nothing is a token or an escape: every dollar sign is doubled."""
    if all_literal:
        return text.replace("$", "$$")
    return "".join("$$" if kind == "dollar" else piece for kind, piece in scan_text(text))


def text_value(text, data_type: str = "STRING", literal_without_token: bool = False) -> dict:
    """The saved value for text in a STRING-like field. THE one rule for dollar signs; every helper that builds a value from
    text goes through it, so two helpers can never save the same text two ways.

    * no dollar sign: a literal, {"string": text}.
    * any dollar sign: an expression in which `$variable$` tokens stay and every other dollar is written `$$`, the editor's
      own escape. "Price: $100" is saved as the expression "Price: $$100" and runs as "Price: $100".
    * `Literal("=SUM($C$2:$C$4)")`: nothing is a token, every dollar is doubled.

    Verified live (2026-11-10, String: Assign and Json: Get node value in an API Task): the expression "Price: $$100"
    returned "Price: $100"; "Hi $sName$, price $$100" returned "Hi Ada, price $100"; "=SUM($$C$$2:$$C$$4)" returned
    "=SUM($C$2:$C$4)"; the expression "$$.id" read the JSON path "$.id". A plain {"string": "Price: $100"} also runs, but the
    editor marks a lone dollar in a text field as an error, and {"string": "Price: $$100"} runs as "Price: $$100".

    `literal_without_token` keeps text that has no token as a plain string (script source: a regex `$` or a SQL `$$` quote
    in a Python script must not be rewritten when nothing in it is a variable)."""
    if isinstance(text, Literal):
        raw = text.text
        return {"type": data_type, "expression": escape_dollars(raw, all_literal=True)} if "$" in raw else {"type": data_type, "string": raw}
    if not isinstance(text, str) or "$" not in text:
        return {"type": data_type, "string": text}
    if literal_without_token and not has_variable_token(text):
        return {"type": data_type, "string": text}
    return {"type": data_type, "expression": escape_dollars(text)}


def iter_nodes(nodes: list, path: str = ""):
    """Yield (node, path) for every node of a bot in document order: children AND branches (an If's Else/Else if, a Try's
    Catch/Finally) and whatever sits inside them. Checks that walk only `children` miss everything in an Else or a Catch,
    which is where error handling lives; use this walker for any check that must see the whole bot."""
    for n in nodes or []:
        node_path = f"{path}/{n.get('commandName')}"
        yield n, node_path
        yield from iter_nodes(n.get("children", []), node_path)
        yield from iter_nodes(n.get("branches", []), node_path)


def make_attribute_value(attribute_type: str, value) -> dict:
    data_type = ATTRIBUTE_TYPE_TO_DATA_TYPE.get(attribute_type)
    if data_type is None:
        raise UnmappedAttributeTypeError(
            f"AttributeType {attribute_type!r} has no confirmed DataType "
            "mapping. Find a real bot using this attribute type and add the "
            "confirmed mapping to ATTRIBUTE_TYPE_TO_DATA_TYPE before using it."
        )

    if isinstance(value, PlainValue):
        if data_type != "CREDENTIAL":
            raise ValueError("PlainValue is only for CREDENTIAL-typed fields; use a normal value for other types.")
        return text_value(value.text)                       # an expression when it reads a variable at run time

    if isinstance(value, CredentialRef):
        return {
            "type": "CREDENTIAL",
            "credential": {
                "name": value.credential_name,
                "lockerName": value.locker_name,
                "attributeName": value.attribute_name,
            },
        }

    # VARIABLE is a "pick an existing variable by name" field -- distinct
    # from a $var$ expression embedded in a STRING/NUMBER field, so it must
    # be handled before the generic Var(...) case below (which produces an
    # "expression" string, the wrong shape here). Used by List.addItem's
    # sourceList/listItem, confirmed against real bot JSON
    # (tests/fixtures/real_bots/MarketcheckListingsFetch.json):
    # {"type": "VARIABLE", "variableName": "lCleanListings_output"}. Accepts
    # either a plain variable-name string or a Var(...) for convenience.
    if data_type == "VARIABLE":
        return {"type": "VARIABLE", "variableName": value.name if isinstance(value, Var) else value}

    if data_type == "VARIABLEMAP":
        names = [value] if isinstance(value, str) else list(value or [])
        return {"type": "VARIABLEMAP", "variableMapNames": [(n.name if isinstance(n, Var) else n).lower() for n in names]}

    if data_type == "FILE":
        path = f"${value.name}$" if isinstance(value, Var) else str(value)
        if not path.startswith(("file://", "repository://")):
            path = "file://" + path
        return text_value(path, "FILE")

    if isinstance(value, Var):
        return {"type": data_type, "expression": f"${value.name}$"}

    if isinstance(value, Literal):
        if data_type != "STRING":
            raise ValueError("Literal(...) is only for STRING-typed fields.")
        return text_value(value)

    # SESSION is a compound value type: confirmed against real bot JSON
    # (tests/fixtures/real_bots/UpsertListings.json, Database
    # connect/insertUpdateDelete/disconnect nodes) — a literal session name
    # nests under "sessionName" as its own STRING value, not a flat key.
    if data_type == "SESSION":
        if isinstance(value, dict):                       # a session_ref(...) meant for returnTo: keep just the name
            name = value.get("sessionName")
            value = name.get("string") if isinstance(name, dict) else name
        return {"type": "SESSION", "sessionName": {"type": "STRING", "string": value}}

    # OAUTHCONNECTION is a compound value type for a package's OAuth
    # Connection-based auth (distinct from CREDENTIAL/Credential Vault) --
    # confirmed against a real fixture (tests/fixtures/real_bots/
    # OpportunityIntakeListener.json and ExecutiveAssistantAgentFetchEmails.json,
    # a real TaskBot and API Task respectively), consistently across TWO
    # different packages (Rest's restGet/restPost "oAuthConnection" field,
    # Google Sheets v1's "connect" "oAuthConnection" field):
    # {"type": "OAUTHCONNECTION", "oauthConnection": {"connectionName": "...", "isShared": bool}}.
    # `connectionName` references an OAuth Connection the user already set
    # up in Control Room (Package -> OAuth Connections), the same way
    # CredentialRef references an existing Credential Vault entry -- this
    # doesn't create the connection, just points at one. Pass an
    # OAuthConnectionRef(name, is_shared=False) (defined next to
    # CredentialRef) as the value.
    if data_type == "OAUTHCONNECTION":
        ref = value if isinstance(value, OAuthConnectionRef) else OAuthConnectionRef(value)
        return {"type": "OAUTHCONNECTION", "oauthConnection": {"connectionName": ref.connection_name, "isShared": ref.is_shared}}

    # EXCEPTION is another compound value type, used by ErrorHandler's
    # catch/throw "exceptionType" field -- confirmed against real bot JSON
    # (tests/fixtures/real_bots/UpsertListings.json and
    # MarketcheckListingsFetch.json, both catching/declaring the generic
    # "BotException"): {"type": "EXCEPTION", "exceptionName": "BotException",
    # "packageName": "ErrorHandler"}. Only "BotException" from "ErrorHandler"
    # has been observed; pass value as that plain name string.
    if data_type == "EXCEPTION":
        return {"type": "EXCEPTION", "exceptionName": value, "packageName": "ErrorHandler"}

    # CONDITIONAL (an If node's "condition") and ITERATOR (a Loop node's
    # "iterator" when loopType=ITERATOR) are compound types too, but unlike
    # SESSION/EXCEPTION above their own child fields do NOT nest inside this
    # value dict at all -- they sit as a SIBLING "attributes" array on the
    # outer attribute-ENTRY dict (alongside "name" and "value"), confirmed
    # against real fixtures (tests/fixtures/real_bots/ForTraining.json for
    # CONDITIONAL; UpsertListings.json/MarketcheckListingsFetch.json/
    # EbayListingsFetch.json -- three independent real bots -- for
    # ITERATOR). Because that sibling placement can't be expressed by a
    # function that only returns the "value" sub-object, there's no literal
    # value for make_attribute_value to build here -- use
    # make_conditional_attribute()/make_iterator_attribute() instead, which
    # build the whole entry. This was hand-built incorrectly at least once
    # (attributes nested inside value, a reasonable-looking guess since
    # every OTHER compound type in this file does look like a flat value
    # dict) before these dedicated helpers existed.
    if data_type in ("CONDITIONAL", "ITERATOR"):
        raise UnmappedAttributeTypeError(
            f"DataType {data_type!r} can't be built via make_attribute_value/make_attribute -- "
            f"its child fields are a sibling \"attributes\" array on the outer entry, not nested "
            f"in \"value\". Use make_conditional_attribute() or make_iterator_attribute() instead."
        )

    # A STRING or NUMBER literal that embeds a $variableName$ placeholder --
    # even mid-text, e.g. a SQL template with "$valuesClause$" spliced in, or
    # a numeric formula like "$nTempCelsius$ * 1.8 + 32" -- is saved by AA's
    # editor under the "expression" key, not "string"/"number". Confirmed for
    # STRING against tests/fixtures/real_bots/UpsertListings.json (the
    # insertUpdateDelete "query" attribute); confirmed for NUMBER against
    # tests/fixtures/real_bots/MarketcheckListingsFetch.json (an
    # assignToNumber "input" saved as {"type": "NUMBER", "expression":
    # "$StartOffset$ + $nReturnedListingsCount$"} -- arithmetic over
    # variables, not just a single token). A plain literal with no "$...$"
    # token anywhere in either fixture ever uses "expression"). DATETIME
    # follows the identical pattern -- confirmed against tests/fixtures/
    # real_bots/DateResolver.json (Datetime.toString's "source" field:
    # {"type": "DATETIME", "expression": "$dConvertedDate$"}). No confirmed
    # shape exists yet for a DATETIME *literal* (every real usage found so
    # far is a bare variable reference) -- passing a non-expression value
    # here correctly falls through to the "no literal-value serialization"
    # error below rather than guessing one.
    if data_type == "STRING" and isinstance(value, str):
        # Script source (CODE) stays a plain string unless it reads a variable; all other text follows the one rule.
        return text_value(value, literal_without_token=(attribute_type == "CODE"))
    if data_type in ("NUMBER", "DATETIME") and has_variable_token(value):
        return {"type": data_type, "expression": value}

    # LIST and DICTIONARY literals accept plain Python values (str/int/
    # float/bool/list/dict) and auto-wrap each element/value recursively
    # via this same function -- confirmed shape for both:
    # LIST: {"type": "LIST", "list": [{"type": "STRING", "string": "..."}]}
    # DICTIONARY: {"type": "DICTIONARY", "dictionary": [{"key": "billing",
    #   "value": {"type": "STRING", "string": "..."}}]} (matches
    #   unwrap_aa_value's read-direction shape for the same type -- AA
    #   doesn't tag values differently by read/write direction).
    # An item that's already a tagged dict (has a "type" key -- the shape
    # every helper in this file already produces) is passed through as-is
    # rather than re-wrapped, so existing callers building pre-tagged
    # lists (e.g. a literal LIST of already-built STRING value dicts)
    # keep working unchanged.
    if data_type == "LIST":
        return {"type": "LIST", "list": [_auto_wrap(item) for item in value]}
    if data_type == "DICTIONARY":
        return {"type": "DICTIONARY", "dictionary": [{"key": k, "value": _auto_wrap(v)} for k, v in value.items()]}

    key = _LITERAL_VALUE_KEY.get(data_type)
    if key is None:
        raise UnmappedAttributeTypeError(
            f"DataType {data_type!r} (from AttributeType {attribute_type!r}) "
            "has no literal-value serialization defined yet — only a "
            "Var(...) reference is supported for this type currently."
        )

    if key == "number":
        value = str(value)
    return {"type": data_type, key: value}


def _auto_wrap(item):
    """Helper for LIST/DICTIONARY literal auto-wrapping (see
    make_attribute_value above): infers a plain Python value's AA type and
    wraps it the same way make_attribute_value would, recursively for
    nested list/dict. A dict that already looks like a tagged AA value
    (has a "type" key) is passed through unchanged, for backward
    compatibility with callers that build pre-tagged items directly."""
    if isinstance(item, dict) and "type" in item:
        return item
    if isinstance(item, bool):
        return make_attribute_value("CHECKBOX", item)
    if isinstance(item, (int, float)):
        return make_attribute_value("NUMBER", item)
    if isinstance(item, str):
        return make_attribute_value("TEXT", item)
    if isinstance(item, list):
        return make_attribute_value("LIST", item)
    if isinstance(item, dict):
        return make_attribute_value("DICTIONARY", item)
    raise UnmappedAttributeTypeError(f"Can't auto-wrap a LIST/DICTIONARY item of type {type(item)!r} -- pass an already-tagged value dict instead.")


def make_attribute(name: str, attribute_type: str, value) -> dict:
    return {"name": name, "value": make_attribute_value(attribute_type, value)}


def make_conditional_attribute(name: str, conditional_name: str, package_name: str, sub_attributes: list) -> dict:
    """Builds a whole attribute-ENTRY dict for an If node's "condition"
    field -- confirmed shape (tests/fixtures/real_bots/ForTraining.json):
    {"name": ..., "attributes": [...], "value": {"type": "CONDITIONAL",
    "conditionalName": ..., "packageName": ...}}. "attributes" is a
    SIBLING of "value", not nested inside it -- a real, previously-hit bug
    was nesting it inside "value" instead, which looks like a reasonable
    guess (every OTHER compound type in this file -- SESSION, EXCEPTION --
    nests everything inside "value") but is wrong for this type and
    silently produces a malformed node (no exception anywhere; AA's editor
    just doesn't recognize the condition).

    `conditional_name` varies by the compared variable's type --
    "numberVariable" is the only one independently confirmed against a
    real fixture; "stringVariable" is an unconfirmed but analogous guess
    for a STRING comparison, follow the same convention until checked
    live. `package_name` is the package that owns that conditional
    (e.g. "Number"). `sub_attributes` is the condition's own fields, e.g.
    `[make_attribute("variable", "NUMBER", Var("x")), make_attribute("operator", "TEXT", "NEQ"), make_attribute("value", "NUMBER", 0)]`
    -- only "NEQ" is fixture-confirmed for `operator`; LT/GT/EQ/GTE/LTE
    follow the same convention but are unconfirmed guesses until checked
    live."""
    return {
        "name": name,
        "attributes": sub_attributes,
        "value": {"type": "CONDITIONAL", "conditionalName": conditional_name, "packageName": package_name},
    }


def make_iterator_attribute(list_variable_name: str, for_options: str = "all", return_to_variable: str | None = None) -> dict:
    """Builds a whole attribute-ENTRY dict for a Loop node's "iterator"
    field (used when that node's "loopType" attribute is "ITERATOR", i.e.
    a `for each item in list` loop). Confirmed shape -- independently, in
    THREE real fixtures (tests/fixtures/real_bots/UpsertListings.json,
    MarketcheckListingsFetch.json, EbayListingsFetch.json), all using this
    exact structure: {"name": "iterator", "returnTo": {"type": "VARIABLE",
    "variableName": <per-item output var>}, "attributes": [{"name":
    "list", "value": {"type": "VARIABLE", "variableName": <the list
    variable>}}, {"name": "forOptions", "value": {"type": "STRING",
    "string": "all"}}], "value": {"type": "ITERATOR", "iteratorName":
    "list.iterators.list", "packageName": "List"}}. The ITERATOR value's
    "iteratorName" is always the same literal "list.iterators.list" in
    every confirmed fixture regardless of what's actually being iterated
    -- what varies is the sibling "attributes" (which list) and
    "returnTo" (which variable receives each item). Same "attributes"-is-
    a-sibling-of-"value" shape as make_conditional_attribute() above."""
    return {
        "name": "iterator",
        "attributes": [
            make_attribute("list", "VARIABLE", list_variable_name),
            make_attribute("forOptions", "TEXT", for_options),
        ],
        "value": {"type": "ITERATOR", "iteratorName": "list.iterators.list", "packageName": "List"},
        **({"returnTo": {"type": "VARIABLE", "variableName": return_to_variable}} if return_to_variable else {}),
    }


def _flatten_attribute_specs(attr_defs: list, fields: dict) -> list:
    """Walk a catalog attribute-definition tree the same way the Control Room
    editor's own validation panel does: descend into GROUP wrappers
    unconditionally (they're a UI-only grouping, never present in saved
    bot JSON -- confirmed against tests/fixtures/real_bots/ForTraining.json
    and secondtry.json, where headerContentType/urlEncodedPostParameters
    are flat siblings, not nested under Rest.json's "group1"), and into a
    RADIO/SELECT's *chosen* option branch, using the value already given
    for that field in `fields` to pick the branch. Returns every leaf
    attribute spec relevant to the current selections, so required-field
    checking matches what's actually required for the choices made --
    not just the always-present top-level attributes."""
    flat = []
    for a in attr_defs:
        if a.get("type") == "GROUP":
            flat.extend(_flatten_attribute_specs(a.get("attributes", []), fields))
            continue
        flat.append(a)
        if a.get("type") == "CHECKBOX" and a.get("attributes") and fields.get(a["name"]) is True:
            # A checked CHECKBOX exposes its child attributes (e.g. MessageBox
            # closeMsgBox -> timeOut), which are required when the catalog says
            # so. Assumed to be flat siblings like GROUP children; no fixture
            # with a checked parent exists yet to confirm the saved shape.
            flat.extend(_flatten_attribute_specs(a["attributes"], fields))
        for opt in a.get("options") or []:
            if opt.get("value") == fields.get(a["name"]):
                flat.extend(_flatten_attribute_specs(opt.get("attributes", []), fields))
                break
    return flat


def validate_step_fields(entry: dict, package_name: str, fields: dict) -> None:
    """Catch typo'd and omitted field names before they become a bare KeyError
    (or a bot that fails only once the Control Room rejects it). Mirrors the
    Control Room editor's own live validation: resolves the catalog's
    GROUP/RADIO/SELECT nesting against the fields actually supplied, rather
    than checking only the flat top-level attribute list (which missed
    nested-but-required fields like Rest's headerContentType and Delay's
    delayTime/timeUnit in earlier builds)."""
    resolved = _flatten_attribute_specs(entry["attributes"], fields)
    valid_names = [a["name"] for a in resolved]
    command_name = entry["commandName"]

    unknown = [name for name in fields if name not in valid_names]
    if unknown:
        raise UnknownFieldError(
            f"{package_name}:{command_name} has no attribute(s) {sorted(unknown)!r} "
            f"(given the current selections). Valid field names are {sorted(valid_names)!r}."
        )

    missing = sorted(
        a["name"] for a in resolved if a.get("required") and a["name"] not in fields
    )
    if missing:
        raise MissingRequiredFieldError(
            f"{package_name}:{command_name} is missing required field(s) {missing!r} "
            f"(given the current selections)."
        )


def find_type_mismatches(nodes: list, variables: list) -> list[str]:
    """Walk a compiled node tree and flag STRING/NUMBER field values that
    embed a bare $variableName$ reference to a variable of the *other*
    type with no explicit conversion -- e.g. a STRING-typed field (a REST
    `uri`, a `String.assign` `sourceString`) containing "...$nLatitude$..."
    where `nLatitude` is a NUMBER variable, or a NUMBER-typed field (a
    `Number.assignToNumber` `input`) set directly from a STRING variable.

    This is exactly what the Control Room editor's own validation panel
    flags (confirmed live: WeatherLookup_demo's `uri` field showed a red
    "String" mismatch banner for an embedded NUMBER variable) and which
    `validate_step_fields` does NOT catch -- that function only checks
    whether a required field is present, not whether its value's type
    actually matches the field's declared type. AA variables support an
    explicit conversion suffix on the token -- `$name.Number:toString$`,
    `$name.String:toNumber$` (confirmed against a real fixture,
    tests/fixtures/real_bots/MarketcheckListingsFetch.json, which uses
    both) -- so any token containing "." "[" or "{" is assumed to already
    be a deliberate conversion/property/index access and is left alone;
    only a *bare* `$name$` token is checked against the field's expected
    type. This is a heuristic aid to catch a real, confirmed error class
    before pushing to Control Room, not an exhaustive type-checker --
    absence of a reported mismatch is not a guarantee of correctness."""
    var_types = {v["name"]: v["type"] for v in variables}
    issues = []

    def check_value(value, path):
        if not isinstance(value, dict):
            return
        expr = value.get("expression")
        data_type = value.get("type")
        if not expr or data_type not in ("STRING", "NUMBER"):
            return
        for token in (t[1:-1] for t in variable_tokens(expr)):
            if any(c in token for c in ".[{"):
                continue
            var_type = var_types.get(token)
            if var_type in ("STRING", "NUMBER") and var_type != data_type:
                convert_to = "toString" if data_type == "STRING" else "toNumber"
                issues.append(
                    f"{path}: field expects {data_type} but embeds ${token}$, a "
                    f"{var_type} variable, with no conversion -- use "
                    f"${token}.{var_type.capitalize()}:{convert_to}$ instead."
                )

    for n, node_path in iter_nodes(nodes):
        for a in n.get("attributes", []):
            check_value(a.get("value"), f"{node_path}.{a['name']}")
    return issues


def credential_value_problem(value, var_types: dict):
    """Why the editor flags a CREDENTIAL-typed value, or None when it accepts it. `var_types` maps variable name -> type.

    The editor first maps a saved value to one of three modes -- {"type":"CREDENTIAL","credential":{...}} is the Credential Vault picker,
    {"type":"CREDENTIAL","expression"} is "Variable" (which must name a CREDENTIAL-typed variable), {"type":"STRING",...} is "Insecure
    string" -- and a CREDENTIAL value with none of those (e.g. a "string") falls back to an empty picker: "Cannot be empty"."""
    if not isinstance(value, dict) or value.get("type") != "CREDENTIAL":
        return None
    if "credential" in value:
        picked = value["credential"] or {}
        missing = [k for k in ("lockerName", "name", "attributeName") if not picked.get(k)]
        return f"the Credential Vault pick has no {', '.join(missing)}." if missing else None
    if value.get("expression"):
        for token in (t[1:-1] for t in variable_tokens(value["expression"])):
            if var_types.get(token, "CREDENTIAL") != "CREDENTIAL":
                return (f"${token}$ is a {var_types[token]} variable, but a Variable-mode credential field needs a "
                        f"credential-typed one -- use an insecure string (PlainValue) for a non-secret value.")
        return None
    return ("the editor shows this credential field empty (Cannot be empty); a typed-in value belongs in "
            "{\"type\": \"STRING\", ...} (PlainValue), a secret in the Credential Vault (CredentialRef).")


def find_credential_field_issues(nodes: list, variables: list) -> list[str]:
    """Flag credential-typed field values the Control Room editor will show as errors, though the bot still runs (see
    credential_value_problem, and references/editor-validation.md). Only values of type CREDENTIAL are checked; whether a field
    is required is the package's rule, which scripts/bot_validator.py applies."""
    var_types = {v["name"]: v["type"] for v in variables}
    issues = []

    for n, node_path in iter_nodes(nodes):
        for a in n.get("attributes", []):
            problem = credential_value_problem(a.get("value"), var_types)
            if problem:
                issues.append(f"{node_path}.{a['name']}: {problem}")
    return issues


#: Confirmed by tallying every variable name across tests/fixtures/
#: real_bots/*.json: STRING/NUMBER/BOOLEAN/LIST/DICTIONARY variables
#: overwhelmingly (52/52 STRING, 8/8 NUMBER, 10/10 LIST, 3/3 DICTIONARY
#: among prefixed names) use a single lowercase letter naming the type,
#: then PascalCase for the rest of the name (sVehicleJSON, nOffset,
#: lCleanListings, dApiResponse). BOOLEAN has two confirmed live
#: conventions -- a bare "b" prefix, or a readable "is"/"has" prefix
#: (isFirstRow, LoopActive is the one confirmed counterexample -- an
#: older bot that predates this convention being applied consistently)
#: -- either is fine, checked as a single regex below.
_VARIABLE_NAME_PREFIX_PATTERN = {
    "STRING": re.compile(r"^s[A-Z]"),
    "NUMBER": re.compile(r"^n[A-Z]"),
    "LIST": re.compile(r"^l[A-Z]"),
    "DICTIONARY": re.compile(r"^d[A-Z]"),
    "BOOLEAN": re.compile(r"^(b[A-Z]|is[A-Z]|has[A-Z])"),
}


def find_naming_issues(variables: list) -> list[str]:
    """Flags every variable whose name doesn't start with the type-prefix
    letter convention this codebase uses everywhere (see
    _VARIABLE_NAME_PREFIX_PATTERN's comment for how that convention was
    derived from real fixtures, not invented). This is a real, recurring
    slip: Control Room's own editor auto-suggests unprefixed names for a
    REST action's output (ApiResponse/ResponseStatus/ResponseBody) --
    confirmed present, unprefixed, in more than one real fixture and in a
    live-built bot from another session -- and it's easy to just accept
    those suggested names instead of renaming them. Rename to
    dApiResponse/sResponseStatus/sResponseBody (or whatever fits) before
    finalizing a build; don't keep an editor-suggested default name as-is
    just because it's ready to hand.

    CREDENTIAL/SESSION/EXCEPTION-typed and other less-common types aren't
    checked here (no confirmed convention exists for them yet in the
    fixtures this was derived from) -- absence of a reported issue for
    those types is not an endorsement, just an unchecked gap."""
    issues = []
    for v in variables:
        name = v.get("name", "")
        var_type = v.get("type")
        pattern = _VARIABLE_NAME_PREFIX_PATTERN.get(var_type)
        if pattern is None:
            continue
        if not pattern.match(name):
            issues.append(
                f"variable {name!r} (type {var_type}) doesn't follow the "
                f"type-prefix naming convention -- rename it (e.g. a STRING "
                f"needs an 's' prefix, a LIST an 'l' prefix, etc.)."
            )
    return issues


def find_missing_step_titles(nodes: list) -> list[str]:
    """Flags every Step node with no non-empty "title" attribute.
    Confirmed real failure mode (a live-built bot from another session):
    two Step nodes were pushed with `"attributes": []` -- no title
    attribute at all, not even an empty string -- because the step()
    helper used to build them was called without a title. A Step exists
    to label a phase of the automation for a human reader; an untitled
    one defeats that purpose silently (it doesn't fail validation or
    push, it just shows up blank in the editor)."""
    issues = []

    def walk(node_list, path):
        for n in node_list:
            node_path = f"{path}/{n.get('commandName')}"
            if n.get("commandName") == "step" and n.get("packageName") == "Step":
                title = next((a["value"].get("string") for a in n.get("attributes", []) if a.get("name") == "title"), None)
                if not title:
                    issues.append(f"{node_path}: Step has no (or an empty) title -- give every step a descriptive name.")
            walk(n.get("children", []), node_path)
            for b in n.get("branches", []):
                walk([b], node_path)

    walk(nodes, "")
    return issues


def find_outdated_packages(bot_packages: list, active_versions: dict) -> list[str]:
    """Compares a bot's own top-level "packages" array (the versions it
    was actually built/saved against) to the tenant's CURRENT active
    versions (scripts.build_catalog.active_package_versions(client) --
    always a live call, never a cached one, since a stale local catalog
    proves nothing about what the tenant has today). Returns one
    human-readable string per package that's behind, or [] if the bot is
    fully current.

    This is a detect-and-report helper ONLY -- it never modifies
    anything. An existing automation legitimately may be pinned to an
    older package version on purpose (a newer version could change
    behavior); silently bumping it on the bot's own behalf would be a
    real, unwanted side effect the user never asked for. Report what's
    outdated, then only update if the user explicitly says to -- via
    POST /v2/repository/files/packagesVersionUpdate (see
    references/control-room-api.md's Repository Management section),
    never automatically."""
    issues = []
    for pkg in bot_packages:
        name = pkg.get("name")
        current_version = active_versions.get(name)
        bot_version = pkg.get("version")
        if current_version and bot_version and current_version != bot_version:
            issues.append(f"{name}: bot uses {bot_version}, tenant's current version is {current_version}")
    return issues


def collect_packages_used(nodes: list, catalog: dict) -> list:
    """Walk a fully assembled node tree and return the bot's top-level
    "packages" manifest -- one entry per distinct packageName actually
    referenced anywhere in the tree (nodes, branches, and children,
    recursively), versioned from `catalog`.

    Hand-listing the packages a build script uses (as every build script
    in this skill did before this function existed) is a real, confirmed
    failure mode: it is easy to forget one that gets used only via a
    small helper (e.g. every `step()` wrapper node uses packageName
    "Step", but nothing about writing `step(...)` calls reminds you to
    also add "Step" to a separate hand-maintained package list). A
    packageName missing from "packages" doesn't fail catalog validation,
    doesn't fail `find_type_mismatches`, and doesn't fail `hasErrors` on
    push -- it shows up ONLY as "Missing package version" in the Control
    Room editor (confirmed live: EbayListingsFetch and WeatherLookup_demo_v2
    both silently omitted "Step" from their hand-built packages lists,
    despite every one of their top-level nodes being Step-wrapped, and
    both editors flagged it with a blank "--" version for that package
    once opened). This was misdiagnosed once, earlier in this skill's
    history, as a Control Room deployment-compile cache issue -- it is
    not; the earlier "toggle a package version and save" fix worked
    because editing any package field in the UI causes the editor to
    fill in every package the bot actually uses, including the ones its
    own manifest was missing, not because of any caching effect. Prefer
    calling this function over hand-listing packages in any new build
    script."""
    names: set = set()

    def attribute_packages(value):
        """A condition (If) or iterator (Loop) names the package it comes from INSIDE its attribute value, e.g.
        {"type": "CONDITIONAL", "conditionalName": "booleanVariable", "packageName": "Boolean"}."""
        if isinstance(value, dict):
            if isinstance(value.get("packageName"), str):
                names.add(value["packageName"])
            for v in value.values():
                attribute_packages(v)
        elif isinstance(value, list):
            for v in value:
                attribute_packages(v)

    def walk(node_list):
        for n in node_list:
            if n.get("packageName"):
                names.add(n["packageName"])
            attribute_packages(n.get("attributes", []))
            walk(n.get("children", []))
            for b in n.get("branches", []):
                walk([b])
                walk(b.get("children", []))

    walk(nodes)
    # A package can be used ONLY through a token method, e.g. "$nLat.Number:toString$" or "$s.String:toNumber$": no node has
    # packageName "Number", so the walk above misses it and the run fails at compile time with "could not find the action
    # 'toString' in package 'Number'". Scan every string/expression in the tree for "<Pkg>:<method>" and add those too.
    # Likewise a package variable such as "$System:Date$": without "System" in the manifest the deploy fails with "could not find variable
    # Date in package System"; adding System 3.18.2 by hand fixed it (verified live, 2026-11-05).
    for pkg in _token_method_packages(nodes) | _package_variable_packages(nodes):
        if pkg in catalog:
            names.add(pkg)
    return [
        {"name": name, "version": catalog[name]["packageVersion"], "settingsAttributes": []}
        for name in sorted(names)
    ]


_TOKEN_METHOD = re.compile(r"\$[^$\s]*?\.(\w+):\w+[^$]*\$")


def _token_method_packages(nodes: list) -> set:
    found = set()
    blob = json.dumps(nodes)
    for m in _TOKEN_METHOD.finditer(blob.replace('\\"', '"')):
        found.add(m.group(1))
    return found


_PACKAGE_VARIABLE = re.compile(r"\$([A-Za-z]\w*):\w+")


def _package_variable_packages(nodes: list) -> set:
    """Packages named by a package variable at the start of a token: `$System:Date$`, `$System:Date.DateTime:toString(...)$`."""
    return {m.group(1) for m in _PACKAGE_VARIABLE.finditer(json.dumps(nodes).replace('\\"', '"'))}


def find_lossy_number_conversions(nodes: list) -> list[str]:
    """Flags `$x.Number:toString$` tokens. That conversion formats as a whole number: 40.71 became "40" in a real build (a
    weather lookup silently queried the wrong coordinates). For any value that may be fractional use the Number: To string
    ACTION (number#tostring, numFormatDigits=4) into a STRING variable and embed that."""
    blob = json.dumps(nodes).replace('\\"', '"')
    hits = sorted(set(re.findall(r"\$(\w+)\.Number:toString\$", blob)))
    return [f"${h}.Number:toString$ truncates decimals (40.71 -> 40); if {h} can be fractional, convert it with the "
            f"'Number: To string' action (numFormatDigits) and embed that STRING variable instead." for h in hits]


def find_unsubtyped_collections(nodes: list, variables: list) -> list[str]:
    """Flags DICTIONARY/LIST variables with no `subtype`. A REST action's response variable must be a DICTIONARY of STRING
    (deploy fails with "returns DICTIONARY of STRING" otherwise), and every LIST needs an explicit subtype."""
    issues = []
    for v in variables:
        if v.get("type") in ("DICTIONARY", "LIST") and not v.get("subtype"):
            issues.append(f"variable {v.get('name')} is a {v['type']} with no subtype -- set subtype (STRING for REST responses).")
    return issues


def repository_file_url(backslash_path: str) -> str:
    """Converts a Control Room path as shown in the UI/API ("Automation
    Anywhere\\Bots\\EVScout\\Tools\\UpsertListings") into the
    "repository:///..." URL form ApiTask.runApiTask's "file" field needs.
    Confirmed against a real fixture (a live ForTraining bot the user
    built by hand): "Automation Anywhere\\Bots\\EVScout\\Tools\\
    EbayListingsFetch" -> "repository:///Automation%20Anywhere/Bots/
    EVScout/Tools/EbayListingsFetch" -- backslashes become forward
    slashes, then the whole thing is percent-encoded except "/".
    Idempotent: an already-encoded path or a full "repository:///..." URL
    (e.g. read back from an existing node) is decoded first, and any
    "?fileId=..." suffix is dropped, so nothing is encoded twice."""
    forward = backslash_path.replace("\\", "/")
    if forward.startswith("repository:///"):
        forward = forward[len("repository:///"):]
    forward = urllib.parse.unquote(forward.split("?")[0])
    return "repository:///" + urllib.parse.quote(forward, safe="/")


def make_run_api_task_node(target_variables: list, target_repository_path: str,
                            input_mapping: dict | None = None, output_mapping: dict | None = None) -> dict:
    """Builds an ApiTask.runApiTask node that calls another API Task as a
    subtask -- confirmed shape against a real, live-built example
    (ForTraining, a bot the user built by hand this session calling
    EbayListingsFetch then UpsertListings).

    target_variables: the FULL "variables" array of the TARGET automation,
        exactly as fetched from its own saved content -- Control Room
        embeds a full snapshot of the target's variable interface inside
        the calling node itself, not just a reference. Re-fetch this
        fresh before building if the target may have changed.
    target_repository_path: the target's Control Room path with backslash
        separators, e.g. "Automation Anywhere\\Bots\\EVScout\\Tools\\
        UpsertListings" -- must be a path this caller bot can actually
        resolve, which in practice means the target must exist in the
        SAME workspace (private or public) as the caller; a private
        caller cannot reference a public-only dependency or vice versa.
    input_mapping: {target_input_variable_name: caller_variable_name} for
        each of the target's own INPUT-flagged variables to wire up.
        Confirmed shape per entry: {"key": target_name, "value": {"type":
        <target variable's own declared type, e.g. "STRING"/"LIST">,
        "expression": "$<caller_variable_name>$"}} -- note this "expression"
        convention applies even to LIST/DICTIONARY-typed inputs, not just
        STRING/NUMBER (confirmed: a real LIST input used {"type": "LIST",
        "expression": "$lCleanListings$"}, not a {"list": [...]} literal
        shape).
    output_mapping: {target_output_variable_name: caller_variable_name}
        for each of the target's own OUTPUT-flagged variables to capture.
        Becomes this node's "returnTo" DICTIONARY -- omitted entirely
        (no "returnTo" key at all) if the target has no outputs or none
        are needed, matching the confirmed UpsertListings-calling example
        (no outputs, no returnTo present)."""
    input_mapping = input_mapping or {}
    output_mapping = output_mapping or {}
    var_types = {v["name"]: v["type"] for v in target_variables}

    input_variables = [
        {"key": target_name, "value": {"type": var_types[target_name], "expression": f"${caller_var}$"}}
        for target_name, caller_var in input_mapping.items()
    ]

    node = make_node("runApiTask", "ApiTask", [
        {
            "name": "apitask",
            "value": {
                "type": "AUTOMATION",
                "automation": {
                    "variables": target_variables,
                    "inputVariables": input_variables,
                    "outputAnnotations": [],
                    "inputOptions": [],
                    "metaData": [],
                    "inputData": [],
                    "previewData": [],
                    "file": {"type": "FILE", "string": repository_file_url(target_repository_path)},
                },
            },
        },
    ])
    if output_mapping:
        node["returnTo"] = {
            "type": "DICTIONARY",
            "dictionary": [
                {"key": target_name, "value": {"type": "VARIABLE", "variableName": caller_var}}
                for target_name, caller_var in output_mapping.items()
            ],
        }
    return node


def make_log_to_server_node(text: str, variable_names: list | None = None, log_level: str = "Info", tags: str = "") -> dict:
    """Confirmed shape (two real, live-built examples this session --
    MarketcheckListingsFetch and EbayListingsFetch both got a hand-added
    Log to Server node): "variables" is {"type": "VARIABLEMAP",
    "variableMapNames": [...]} with variable names LOWERCASED (matches
    the same lowercasing convention seen in the debugger protocol's
    watchVariables earlier this session) -- not the CamelCase names as
    declared in the bot's own "variables" array."""
    attributes = [
        {"name": "textToLog", "value": text_value(text)},
        {"name": "variables", "value": {"type": "VARIABLEMAP", "variableMapNames": [n.lower() for n in (variable_names or [])]}},
        {"name": "tags", "value": {"type": "STRING", "string": tags}},
        {"name": "logLevel", "value": {"type": "STRING", "string": log_level}},
    ]
    return make_node("logToServer", "LogToFile", attributes)


#: Log to Server keeps a line only when the text plus the mapped variable values stay under roughly this many
#: characters (found live with a probe API Task: 800 combined kept, 1000 combined dropped, no error either way).
LOG_SIZE_LIMIT = 900


# (package, command that opens) -> commands that close it. Names are compared in lower case. Anything that opens a workbook,
# document, browser, session or connection must be closed by the same bot: the next bot on the runner must start clean.
_OPEN_CLOSE = {
    ("excel_ms", "openspreadsheet"): {"closespreadsheet"}, ("excel", "openspreadsheet"): {"closespreadsheet"},
    ("csvtxt", "opencsvtxt"): {"closecsvtxt"},
    ("json", "startsession"): {"endsession"}, ("xml", "startsession"): {"endsession"},
    ("database", "connect"): {"disconnect"}, ("ftp", "connect"): {"disconnect"}, ("ftp", "connectv2"): {"disconnect"},
    ("gmail", "connect"): {"disconnect"},
    ("google sheets v1", "connect"): {"disconnect"}, ("google sheets v1", "open"): {"closespreadsheet"},
    ("msword", "opendocument"): {"closedocument"}, ("mspowerpoint", "open"): {"close"}, ("applepages", "open"): {"close"},
    ("python", "python.commands.openscript"): {"python.commands.closescript"},
    ("pythonapitask", "pythonapitask.commands.openscript"): {"pythonapitask.commands.closescript"},
    ("browser", "openbrowser"): {"close"}, ("browser", "launchwebsite"): {"close"},
}


def _session_name(node: dict, where: str):
    """The session a node opens (its returnTo) or closes (its session attribute); "" when it names none."""
    if where == "open":
        rt = node.get("returnTo") or {}
        if rt.get("type") == "SESSION":
            nm = rt.get("sessionName")
            return nm.get("string", "") if isinstance(nm, dict) else (nm or "")
    for a in node.get("attributes", []):
        if a.get("name") in ("session", "sessionName"):
            v = a.get("value") or {}
            nm = v.get("sessionName", v)
            nm = nm.get("string", nm.get("expression", "")) if isinstance(nm, dict) else (nm or "")
            return nm if isinstance(nm, str) else ""
    return ""


#: Excel commands that change the workbook; a workbook they touched must be saved before it is closed.
_EXCEL_WRITES = {"setcell", "setcellformula", "writedatatabletoworksheet", "insertdeleterowcolumn", "deletecells", "createworksheet",
                 "renameworksheet", "appendworkbook", "appendworksheet", "replace", "sorttable", "sorttablev2", "removeblankrows",
                 "deletetablecolumn", "inserttablecolumn", "filtertable", "filtertablev2", "runmacro"}


def _closes_with_save(node: dict) -> bool:
    for a in node.get("attributes", []):
        if a.get("name") == "isSave":
            return bool((a.get("value") or {}).get("boolean"))
    return False


def find_unclosed_sessions(nodes: list) -> list:
    """Rule: whatever a bot opens (workbook, document, browser, JSON/Python session, connection) it closes itself, on every
    path, because you never know what runs next on the bot runner. Flags an open with no matching close, and an open whose
    close sits only inside the same Try body (a failing step would skip it): close in the Catch or a Finally, or after the Try.
    A session handed to a sub-task on purpose is the exception; close it in the bot that is the last to use it."""
    flat = []        # (node, slots) in document order; slots = ((try uid, "children" | branch name), ...) the node sits in

    def walk(items, slots):
        for n in items:
            flat.append((n, slots))
            walk(n.get("children", []), slots + ((n["uid"], "children"),))
            for b in n.get("branches", []):
                walk(b.get("children", []), slots + ((n["uid"], b.get("commandName", "branch")),))
    walk(nodes, ())
    problems = []
    for i, (node, slots) in enumerate(flat):
        if node.get("disabled"):
            continue
        pkg, cmd = (node.get("packageName") or "").lower(), (node.get("commandName") or "").lower()
        closers = _OPEN_CLOSE.get((pkg, cmd))
        if not closers:
            continue
        name = _session_name(node, "open")
        mine = [(n, sl) for n, sl in flat[i + 1:] if not n.get("disabled") and (n.get("packageName") or "").lower() == pkg
                and (n.get("commandName") or "").lower() in closers and _session_name(n, "close") == name]
        label = f"{node.get('packageName')}: {node.get('commandName')} (session {name!r})"
        close_hint = "/".join(sorted(closers))
        if not mine:
            problems.append(f"{label} is never closed. Always close what you open ({close_hint}), even when a step fails: the next bot "
                            "on the runner must find a clean slate.")
            continue
        if pkg in ("excel_ms", "excel"):
            later = [n for n, _ in flat[i + 1:] if not n.get("disabled") and (n.get("packageName") or "").lower() == pkg
                     and _session_name(n, "close") == name]
            writes = any((n.get("commandName") or "").lower() in _EXCEL_WRITES for n in later)
            saved = any((n.get("commandName") or "").lower() in ("savespreadsheet", "saveas") for n in later)
            if writes and not saved and not all(_closes_with_save(n) for n, _ in mine):
                problems.append(f"{label} is written to but closed without saving, so the changes are lost. Tick Save on "
                                "CloseSpreadsheet (or run SaveSpreadSheet first), then close.")
        tries = [slot for slot in slots if slot[1] == "children" and next(
            (x for x, _ in flat if x["uid"] == slot[0] and (x.get("commandName") or "").lower() == "try"), None)]
        if tries and all(slot in sl for _, sl in mine for slot in tries[-1:]):
            problems.append(f"{label} is closed only inside the same Try, so if a step fails the close is skipped and it stays open. "
                            f"Close it in the Catch too (or a Finally, or after the Try).")
    return problems


def find_oversized_log_text(nodes: list) -> list:
    """Lint: Log to Server lines Control Room will silently drop. A literal text over LOG_SIZE_LIMIT is certain; a text
    taken from a variable with many mapped variables is a risk (the sizes are only known at run time)."""
    issues = []

    def walk(items):
        for n in items:
            if n.get("packageName") == "LogToFile" and n.get("commandName") == "logToServer":
                attrs = {a["name"]: a["value"] for a in n.get("attributes", [])}
                text = attrs.get("textToLog", {})
                mapped = (attrs.get("variables") or {}).get("variableMapNames", [])
                if "string" in text and len(text["string"]) > LOG_SIZE_LIMIT:
                    issues.append(f"Log to Server text is {len(text['string'])} characters; lines over about {LOG_SIZE_LIMIT} "
                                  "(text plus variable values) are silently dropped -- split it, or log to a file")
                elif "expression" in text and len(mapped) > 5:
                    issues.append(f"Log to Server logs a variable's text with {len(mapped)} mapped variables; if the combined size "
                                  f"passes about {LOG_SIZE_LIMIT} characters the line is silently dropped -- map fewer variables")
            walk(n.get("children", []))
            for b in n.get("branches", []):
                walk(b.get("children", []))

    walk(nodes)
    return issues


def unwrap_aa_value(value: dict):
    """Converts one of AA's tagged runtime value dicts (the
    {"type": "STRING", "string": ..., "list": [], "dictionary": [], ...}
    shape returned in botOutVariables by both the hotbot and
    /v4/automations/deploy execution paths -- see AAClient.run_and_capture_
    output) into a plain Python value, so a self-test's output can be
    inspected/asserted on without every caller re-deriving which key holds
    the real payload for each type. Confirmed against real execution output
    (this session's MasterUpsertTest/EbayListingsFetch/MarketcheckListingsFetch
    v4-deploy captures): STRING -> str, NUMBER -> float (int when the value
    has no fractional part, matching AA's own NUMBER round-tripping),
    BOOLEAN -> bool (AA sends the string "true"/"false", not a real JSON
    bool), LIST -> a plain list of recursively-unwrapped items, DICTIONARY ->
    a plain dict keyed by each entry's "key". Any other/unrecognized "type"
    is returned as-is (the raw dict) rather than raising -- a self-test
    inspecting one specific variable shouldn't break because a sibling
    variable's type isn't handled yet."""
    if not isinstance(value, dict) or "type" not in value:
        return value

    data_type = value["type"]
    if data_type == "STRING":
        return value.get("string", "")
    if data_type == "NUMBER":
        raw = value.get("number", "0")
        f = float(raw)
        return int(f) if f.is_integer() else f
    if data_type == "BOOLEAN":
        return str(value.get("boolean", "")).strip().lower() == "true"
    if data_type == "LIST":
        return [unwrap_aa_value(item) for item in value.get("list", [])]
    if data_type == "DICTIONARY":
        return {entry["key"]: unwrap_aa_value(entry["value"]) for entry in value.get("dictionary", [])}
    return value


# Optional fields the catalog does not require, but whose absence fails the RUN (not the save or deploy). Filled in only when the step leaves them out.
# TextFile ReadFile without trimLeadingSpace/trimTrailingSpace: RUN_FAILED "unexpected error null"; with both as false it ran (verified live 2026-11-04).
_RUN_TIME_DEFAULTS = {
    "textfile#readfile": {"trimLeadingSpace": False, "trimTrailingSpace": False},
}


def compile_steps(target: str, catalog: dict, steps: list) -> list:
    """Compiles a list of step dicts into catalog-validated AA node dicts
    -- the same logic compile_bot uses for a bot's top-level nodes,
    factored out so it can recurse for a nested body (a Loop's per-
    iteration children, a Step's contents, an If's then-branch) without
    duplicating the validation. This is what makes loops/conditionals/
    output-capturing commands buildable through the declarative step list
    at all, rather than forcing every automation with control flow to
    bypass compile_bot entirely and hand-build with make_node -- a real,
    previously-reported gap (the flat {package, command_key, fields}
    shape alone can't express any of the three things below).

    Each step dict supports the existing required
    `{"package", "command_key", "fields"}`, plus three optional keys:
    - `"children"`: a nested list of step dicts, compiled recursively via
      this same function -- e.g. a Loop's per-iteration body, or a Step's
      contents. (For a `Step` wrapper specifically, prefer the `step()`
      convenience shape most build scripts already use if one exists in
      the caller, or just nest `"children"` here directly -- either
      produces the same node shape.)
    - `"branches"`: a list of ALREADY-BUILT node dicts (from `make_node`,
      or a whole `compile_steps` call for a branch's own children) --
      AA's "branches" are full sibling nodes with their own
      `commandName`/`packageName` (an `ErrorHandler` `catch`, an `If`
      `else`), not more instances of the *same* command, so they're taken
      as-is rather than run through catalog validation for this step's
      command.
    - `"return_to"`: a `returnTo` dict (e.g. `{"type": "VARIABLE",
      "variableName": "sResult"}`) for a command whose result should be
      captured into a variable -- confirmed shape used throughout this
      codebase (`make_run_api_task_node`, the Database/REST/Json
      examples in `references/confirmed-node-shapes.md`), just not
      previously reachable from the declarative step-list path.

    See `references/confirmed-node-shapes.md`'s "Control-flow patterns
    with compile_steps" section for worked Loop/If examples, and
    `tests/fixtures/real_bots/*.json` for what a real, human-built bot's
    loop/if/session nodes actually look like when in doubt."""
    nodes = []

    for step in steps:
        package_name = step["package"]
        command_key = step["command_key"]
        entry = validate_command_for_target(catalog, package_name, command_key, target)
        defaults = _RUN_TIME_DEFAULTS.get(command_key.strip().lower(), {})
        if defaults:
            step = dict(step, fields={**step["fields"], **{k: v for k, v in defaults.items() if k not in step["fields"]}})

        # Resolved via _flatten_attribute_specs (the same RADIO/GROUP-aware
        # walk validate_step_fields uses), NOT entry["attributes"] directly
        # -- a naive top-level-only dict here is a real, previously-shipped
        # bug: a field that only exists nested under a RADIO's chosen
        # branch (Rest's uriOption="text" -> uri, exactly the case
        # documented as a GROUP/RADIO gotcha elsewhere in this file) raised
        # a bare KeyError, since it was never in the top-level list at all.
        # This made compile_bot silently unusable for any such command,
        # forcing a fallback to hand-built make_node() calls.
        attribute_types = {a["name"]: a["type"] for a in _flatten_attribute_specs(entry["attributes"], step["fields"])}
        # "compound_attributes": pre-built whole attribute-entry dicts for a
        # field whose type make_attribute_value can't build at all --
        # CONDITIONAL/ITERATOR (make_conditional_attribute()/
        # make_iterator_attribute()) are the confirmed case. These are
        # opaque to normal field-value construction by design (their own
        # child fields sit as a sibling "attributes" array, not a value),
        # so they bypass make_attribute entirely -- but the field NAME
        # still needs to satisfy validate_step_fields's required-field
        # check, so it's included there as a presence-only placeholder.
        compound_attributes = step.get("compound_attributes", [])
        compound_names = {a["name"] for a in compound_attributes}
        validate_step_fields(entry, package_name, {**step["fields"], **dict.fromkeys(compound_names)})
        attributes = [
            make_attribute(field_name, attribute_types[field_name], field_value)
            for field_name, field_value in step["fields"].items()
        ]
        attributes.extend(compound_attributes)
        children = compile_steps(target, catalog, step["children"]) if "children" in step else None
        nodes.append(make_node(
            entry["commandName"], package_name, attributes,
            children=children,
            branches=step.get("branches"),
            return_to=step.get("return_to"),
        ))

    return nodes


def compile_bot(target: str, catalog: dict, steps: list, variables: list | None = None) -> dict:
    nodes = compile_steps(target, catalog, steps)

    return {
        "triggers": [],
        "nodes": nodes,
        "variables": variables or [],
        "packages": collect_packages_used(nodes, catalog),
        "properties": {
            "botCodeVersion": "7",
            "improvedNumberSupport": True,
            "timeout": "0s",
            "automationPriority": "PRIORITY_MEDIUM",
            "runInChildWindow": False,
            "runInChildWindowMode": "DESKTOP",
        },
        "workItemTemplateName": None,
    }
