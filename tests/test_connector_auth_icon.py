"""What the builder adds for real-world APIs (found building an eBay connector): authentication, a logo, and descriptions that
fit the editor's limits. The authentication document shapes are exactly what the Control Room editor saved for each type
(tests/fixtures/connectors/ebay_auth_probe_*.json)."""

import base64
import json
import os

import pytest

from scripts import connector_builder as cb

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures", "connectors")


def spec(security_schemes=None, security=None, servers=None):
    s = {"openapi": "3.0.0", "info": {"title": "Demo", "description": "d"},
         "servers": servers or [{"url": "https://api.example.com"}],
         "paths": {"/things": {"get": {"summary": "List things",
                                       "responses": {"200": {"description": "ok", "content": {"application/json": {
                                           "schema": {"type": "object", "properties": {"total": {"type": "integer"}}}}}}}}}}}
    if security_schemes:
        s["components"] = {"securitySchemes": security_schemes}
    if security:
        s["security"] = security
    return s


def load(name):
    with open(os.path.join(FIXTURES, name)) as f:
        return json.load(f)


# ------------------------------------------------------------------ authentication

def test_no_security_means_no_authentication():
    assert "authAction" not in cb.connector_from_openapi(spec())


def test_an_api_key_header_becomes_api_key_authentication():
    doc = cb.connector_from_openapi(spec({"k": {"type": "apiKey", "in": "header", "name": "X-Api-Key"}}, [{"k": []}]))
    assert doc["authAction"] == {"authType": "API_KEY", "apiAuth": {"location": "HEADER", "header": [{"keyName": "X-Api-Key", "prefix": ""}]},
                                 "error": {"hasError": False, "errors": []}}


def test_http_bearer_becomes_api_key_authentication_with_a_bearer_prefix():
    doc = cb.connector_from_openapi(spec({"b": {"type": "http", "scheme": "bearer"}}, [{"b": []}]))
    # no trailing space: the Control Room adds one between prefix and value ("Bearer  abc" with two spaces reached eBay as "missing token")
    assert doc["authAction"]["apiAuth"]["header"] == [{"keyName": "Authorization", "prefix": "Bearer"}]


def test_the_editors_api_key_document_is_what_the_builder_makes():
    saved = load("ebay_auth_probe_api_key.json")["authAction"]         # the probe typed "Bearer " with a space; the builder must not
    saved["apiAuth"]["header"][0]["prefix"] = saved["apiAuth"]["header"][0]["prefix"].strip()
    doc = cb.connector_from_openapi(spec({"b": {"type": "http", "scheme": "bearer"}}, [{"b": []}]))
    assert doc["authAction"] == saved


OAUTH = {"o": {"type": "oauth2", "flows": {"clientCredentials": {
    "tokenUrl": "https://api.example.com/identity/v1/oauth2/token",
    "scopes": {"https://api.example.com/oauth/api_scope": "public data"}}}}}


def test_oauth2_client_credentials_becomes_a_custom_token_request():
    auth = cb.connector_from_openapi(spec(OAUTH, [{"o": []}]))["authAction"]
    c = auth["customAuth"]
    assert auth["authType"] == "CUSTOM" and (c["method"], c["uri"]) == ("POST", "/identity/v1/oauth2/token")
    assert c["request"]["type"] == "FORM_URLENCODED"
    form = {a["name"]: a["value"]["string"] for a in c["request"]["formUrlEncoded"]["attributes"]}
    assert form == {"grant_type": "client_credentials", "scope": "https://api.example.com/oauth/api_scope"}


def test_the_token_request_takes_the_basic_header_as_a_secured_input():
    c = cb.connector_from_openapi(spec(OAUTH, [{"o": []}]))["authAction"]["customAuth"]
    header = c["params"][0]["attribute"][0]
    assert header["name"] == "Authorization" and header["secure"] is True and header["requiredInput"] is True and header["optional"] is False
    assert "base64" in header["description"].lower()


def test_the_token_is_sent_on_later_calls_as_a_bearer_header():
    resp = cb.connector_from_openapi(spec(OAUTH, [{"o": []}]))["authAction"]["customAuth"]["response"]
    (var,) = resp["variables"]          # only the token: other fields would be sent as headers too
    assert var["path"] == '$["access_token"]'
    assert (var["attribute"]["name"], var["attribute"]["prefix"], var["attribute"]["location"]) == ("Authorization", "Bearer", "HEADER")


def test_the_custom_document_matches_what_the_editor_saved_apart_from_the_response_extras():
    saved = load("ebay_auth_probe_custom.json")["authAction"]["customAuth"]
    mine = cb.connector_from_openapi(spec(OAUTH, [{"o": []}]))["authAction"]["customAuth"]
    assert mine["method"] == saved["method"] and mine["uri"] == saved["uri"]
    assert mine["request"]["type"] == saved["request"]["type"]
    for key in ("name", "requiredInput", "secure"):       # `optional` differs on purpose: the probe left "mandatory" on No
        assert mine["params"][0]["attribute"][0][key] == saved["params"][0]["attribute"][0][key]


def test_a_token_url_on_another_host_is_noted_not_generated():
    other = {"o": {"type": "oauth2", "flows": {"clientCredentials": {"tokenUrl": "https://auth.other.com/token", "scopes": {}}}}}
    s = spec(other, [{"o": []}])
    assert "authAction" not in cb.connector_from_openapi(s)
    assert any("auth.other.com" in n for n in cb.spec_notes(s))


def test_bearer_override_turns_an_oauth2_spec_into_a_token_in_hand_connector():
    doc = cb.connector_from_openapi(spec(OAUTH, [{"o": []}]), auth="bearer")
    assert doc["authAction"]["authType"] == "API_KEY"


def test_unsupported_schemes_are_noted():
    s = spec({"b": {"type": "http", "scheme": "basic"}}, [{"b": []}])
    assert "authAction" not in cb.connector_from_openapi(s)
    assert any("basic" in n.lower() and "editor" in n for n in cb.spec_notes(s))


def test_generated_authentication_is_not_reported_as_missing():
    s = spec({"k": {"type": "apiKey", "in": "header", "name": "X-Api-Key"}}, [{"k": []}])
    assert not any("X-Api-Key" in n for n in cb.spec_notes(s))


# ------------------------------------------------------------------ descriptions that fit the editor

def test_html_is_stripped_and_long_text_is_cut_at_a_sentence():
    html = "<p>Searches <b>items</b> &amp; returns a page.</p> <ul><li>One</li></ul> " + "More words here. " * 40
    out = cb.tidy(html, 255)
    assert "<" not in out and "&amp;" not in out and out.startswith("Searches items & returns a page.")
    assert len(out) <= 255 and out.endswith(".")


def test_a_long_sentence_is_cut_at_a_word_with_an_ellipsis():
    out = cb.tidy("word " * 100, 40)
    assert len(out) <= 40 and out.endswith("…") and not out.endswith(" …")


def test_short_text_is_unchanged():
    assert cb.tidy("Returns the item.", 255) == "Returns the item."


def test_generated_descriptions_fit_the_limit_and_have_no_markup():
    s = spec()
    s["paths"]["/things"]["get"]["description"] = "<p>" + "Long text. " * 100 + "</p>"
    s["paths"]["/things"]["get"]["parameters"] = [{"name": "q", "in": "query", "description": "<b>Query</b> " + "x " * 300}]
    doc = cb.connector_from_openapi(s)
    act = doc["actions"][0]
    assert len(act["description"]) <= cb.DESCRIPTION_LIMIT and "<" not in act["description"]
    q = act["params"][0]["attribute"][0]
    assert len(q["description"]) <= cb.DESCRIPTION_LIMIT and "<" not in q["description"]


def test_a_parameter_default_becomes_the_inputs_default():
    s = spec()
    s["paths"]["/things"]["get"]["parameters"] = [{"name": "X-MARKET", "in": "header", "schema": {"type": "string", "default": "US"}}]
    attr = cb.connector_from_openapi(s)["actions"][0]["params"][0]["attribute"][0]
    assert attr["value"]["string"] == "US" and attr["optional"] is True


def test_review_flags_text_over_the_editors_limits():
    doc = cb.connector_from_openapi(spec())
    doc["actions"][0]["params"] = [{"type": "QUERY_PARAM", "attribute": [{
        "name": "q", "label": "x" * 41, "description": "d" * 256, "requiredInput": True, "optional": True,
        "value": {"type": "STRING", "string": ""}}]}]
    problems = cb.review_connector(doc)
    assert any("label" in p and "40" in p for p in problems) and any("description" in p and "255" in p for p in problems)


# ------------------------------------------------------------------ the logo

SVG_WIDE = '<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg" width="1000" height="400" viewBox="0 0 1000 400"><rect width="1000" height="400" fill="red"/></svg>'
SVG_SQUARE = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/></svg>'


def decoded(icon):
    return base64.b64decode(icon["data"]).decode()


def test_the_icon_has_the_shape_the_editor_saves():
    icon = cb.icon_from_svg(SVG_SQUARE, name="ebay.svg")
    assert (icon["name"], icon["format"], icon["isSystemDefault"]) == ("ebay.svg", "svg", False)
    assert "circle" in decoded(icon)


def test_the_editors_default_icon_has_the_same_keys():
    default = load("ebay_auth_probe_api_key.json")["icon"]
    assert set(cb.icon_from_svg(SVG_SQUARE, name="x.svg")) == set(default)


def test_a_wide_logo_is_centred_in_a_square():
    svg = decoded(cb.icon_from_svg(SVG_WIDE, name="w.svg"))
    assert 'viewBox="0 0 1000 1000"' in svg
    assert 'y="300' in svg          # (1000 - 400) / 2


def test_a_square_logo_is_left_as_it_is():
    assert decoded(cb.icon_from_svg(SVG_SQUARE, name="s.svg")).count("<svg") == 1


def test_an_icon_can_be_read_from_a_file(tmp_path):
    p = tmp_path / "logo.svg"
    p.write_text(SVG_SQUARE)
    assert cb.icon_from_svg(str(p))["name"] == "logo.svg"


@pytest.mark.parametrize("bad, why", [
    ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><script>alert(1)</script></svg>', "script"),
    ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><foreignObject/></svg>', "foreignObject"),
    ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1" onload="x()"/>', "onload"),
    ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><image href="https://x.example/a.png"/></svg>', "external"),
    ("not an svg", "svg"),
])
def test_unsafe_or_broken_svgs_are_refused(bad, why):
    with pytest.raises(cb.ConnectorError, match=why):
        cb.icon_from_svg(bad, name="bad.svg")


def test_an_icon_over_the_size_limit_is_refused():
    big = SVG_SQUARE.replace("</svg>", "<!--" + "x" * 101_000 + "--></svg>")
    with pytest.raises(cb.ConnectorError, match="100"):
        cb.icon_from_svg(big, name="big.svg")


def test_the_custom_document_has_no_error_block_inside_the_token_request():
    # Control Room answers 400 "Invalid request payload" when customAuth carries its own `error` (found by saving variants)
    saved = load("ebay_auth_probe_custom.json")["authAction"]
    assert "error" not in saved["customAuth"] and "error" in saved
    assert "error" not in cb.connector_from_openapi(spec(OAUTH, [{"o": []}]))["authAction"]["customAuth"]


def test_the_token_request_form_fields_have_text_not_nulls_like_the_editors():
    form = cb.connector_from_openapi(spec(OAUTH, [{"o": []}]))["authAction"]["customAuth"]["request"]["formUrlEncoded"]["attributes"]
    assert all(a["label"] == "" and a["description"] == "" for a in form)


SVG_INKSCAPE = ('<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg" xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" '
                'xmlns:sodipodi="http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd" width="1000" height="400" viewBox="0 0 1000 400" '
                'sodipodi:docname="x.svg" xml:space="preserve"><sodipodi:namedview id="n" inkscape:zoom="0.5"/>'
                '<rect inkscape:label="r" width="1000" height="400" fill="red"/></svg>')


def test_editor_metadata_is_dropped_so_the_wrapped_svg_is_valid_xml():
    import xml.etree.ElementTree as ET
    for svg in (decoded(cb.icon_from_svg(SVG_INKSCAPE, name="i.svg")), decoded(cb.icon_from_svg(SVG_INKSCAPE.replace("1000 400", "400 400").replace('height="400"', 'height="400"'), name="j.svg"))):
        assert "sodipodi" not in svg and "inkscape" not in svg
        ET.fromstring(svg)          # raises if not well-formed
    assert "<rect" in svg


def test_an_svg_that_is_not_well_formed_is_refused():
    with pytest.raises(cb.ConnectorError, match="well-formed"):
        cb.icon_from_svg('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><g></svg>', name="b.svg")


def test_review_flags_a_prefix_with_a_trailing_space():
    doc = cb.connector_from_openapi(spec())
    doc["authAction"] = {"authType": "API_KEY", "apiAuth": {"location": "HEADER", "header": [{"keyName": "Authorization", "prefix": "Bearer "}]}}
    assert any("prefix" in p and "space" in p for p in cb.review_connector(doc))
    doc["authAction"]["apiAuth"]["header"][0]["prefix"] = "Bearer"
    assert not any("prefix" in p for p in cb.review_connector(doc))


def test_review_flags_a_trailing_space_in_the_custom_token_prefix():
    doc = cb.connector_from_openapi(spec(OAUTH, [{"o": []}]))
    assert cb.review_connector(doc) == []
    doc["authAction"]["customAuth"]["response"]["variables"][0]["attribute"]["prefix"] = "Bearer "
    assert any("prefix" in p for p in cb.review_connector(doc))


# ------------------------------------------------------------------ the logo: no DTD, no entities, no processing instructions

BILLION_LAUGHS = ('<?xml version="1.0"?><!DOCTYPE svg [<!ENTITY a "lol"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">]>'
                  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><text>&b;</text></svg>')


def _must_not_parse(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("the icon was parsed before it was refused")
    monkeypatch.setattr(cb.ElementTree, "fromstring", boom)


def test_an_svg_with_a_doctype_is_refused(monkeypatch):
    _must_not_parse(monkeypatch)
    svg = '<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"/>'
    with pytest.raises(cb.ConnectorError, match="DOCTYPE"):
        cb.icon_from_svg(svg, name="d.svg")
    with pytest.raises(cb.ConnectorError, match="DOCTYPE"):
        cb.icon_from_svg('<?xml version="1.0"?>\n' + svg.lower().replace("<!doctype", "<!DocType"), name="d.svg")


def test_an_svg_with_an_internal_entity_declaration_is_refused_without_parsing_it(monkeypatch):
    _must_not_parse(monkeypatch)
    with pytest.raises(cb.ConnectorError, match="DOCTYPE|ENTITY"):
        cb.icon_from_svg(BILLION_LAUGHS, name="b.svg")
    inside = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><!ENTITY a "x"></svg>'
    with pytest.raises(cb.ConnectorError, match="ENTITY"):
        cb.icon_from_svg(inside, name="b.svg")


def test_an_svg_with_an_external_entity_is_refused(monkeypatch):
    _must_not_parse(monkeypatch)
    xxe = ('<?xml version="1.0"?><!DOCTYPE svg [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
           '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><text>&xxe;</text></svg>')
    with pytest.raises(cb.ConnectorError, match="DOCTYPE|ENTITY"):
        cb.icon_from_svg(xxe, name="x.svg")
    with pytest.raises(cb.ConnectorError, match="ENTITY"):
        cb.icon_from_svg('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><!ENTITY xxe SYSTEM "file:///etc/passwd"></svg>', name="x.svg")


def test_an_svg_with_a_processing_instruction_is_refused(monkeypatch):
    _must_not_parse(monkeypatch)
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><?xml-stylesheet href="#s"?><g/></svg>'
    with pytest.raises(cb.ConnectorError, match="processing instruction"):
        cb.icon_from_svg(svg, name="p.svg")


def test_a_normal_svg_with_an_xml_declaration_is_still_accepted():
    icon = cb.icon_from_svg('<?xml version="1.0"?>' + SVG_SQUARE, name="ok.svg")
    assert icon["format"] == "svg" and "circle" in decoded(icon)
    assert "<rect" in decoded(cb.icon_from_svg(SVG_WIDE, name="w.svg"))
