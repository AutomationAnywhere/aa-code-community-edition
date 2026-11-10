"""Document Automation without .dw files: build from a spec, edit in place, and the direct-extraction TaskBot.

The shapes here are the ones confirmed live on a Control Room (see scripts/da_api.py and scripts/da_extract_bot.py)."""
import copy
import json

import pytest

from scripts import da_api, da_extract_bot, da_li, doc_automation


def _as_the_control_room_returns_it(li: dict) -> dict:
    """What GET /cognitive/v3/learninginstances/{id} gives back for an instance: nested objects, no flat ids, and no
    domainLanguageProviderId."""
    got = copy.deepcopy(li)
    got["domain"] = {"id": got.pop("domainId"), "version": 1, "name": "Invoices", "systemDomain": True}
    got["provider"] = {"id": got.pop("providerId"), "name": "Automation Anywhere (Pre-trained)"}
    got["ocrEngine"] = {"id": got.pop("ocrEngineId"), "name": "ABBYY"}
    got["languages"] = [{"languageId": got.pop("domainLanguageId"), "name": "English", "code": "EN"}]
    got.pop("domainLanguageProviderId")
    got["processes"] = [{"id": 1, "path": "x", "processStatus": "PUBLIC"}]
    return got


# ---------------------------------------------------------------- build from a spec, nothing on disk

def test_a_spec_builds_the_same_instance_as_build_li():
    spec = {"name": "t_spec", "genai": "Open_AI", "fields": "invoice_number,total_amount"}
    li = da_li.li_from_spec(spec)
    assert li["name"] == "t_spec" and li["genaiProvider"] == "Open_AI"
    assert [f["name"] for f in li["fields"]] == ["invoice_number", "total_amount"]
    assert da_li.check_li(li) == []


def test_a_spec_needs_a_name_and_a_vendor_and_rejects_unknown_keys():
    with pytest.raises(da_li.LIError, match="genai"):
        da_li.li_from_spec({"name": "x"})
    with pytest.raises(da_li.LIError, match="name"):
        da_li.li_from_spec({"genai": "Open_AI"})
    with pytest.raises(da_li.LIError, match="unknown spec keys"):
        da_li.li_from_spec({"name": "x", "genai": "Open_AI", "vendor": "oops"})


def test_a_spec_can_carry_custom_fields():
    li = da_li.li_from_spec({"name": "t_spec2", "genai": "Gemini",
                             "custom_fields": [{"name": "is_credit_memo", "prompt": "Is this a credit memo? Yes or No."}]})
    assert any(f["name"] == "is_credit_memo" and f["isCustom"] for f in li["fields"])
    assert da_li.check_li(li) == []


# ---------------------------------------------------------------- the GET shape is not the PUT shape

def test_the_update_body_has_the_five_flat_ids_and_drops_the_nested_objects():
    built = da_li.build_li("t_update")
    got = _as_the_control_room_returns_it(built)
    assert "domainId" not in got and "domainLanguageProviderId" not in got
    body = da_li.li_to_update_body(got)
    for key in ("domainId", "providerId", "ocrEngineId", "domainLanguageId", "domainLanguageProviderId"):
        assert body[key] == built[key], key
    for key in ("domain", "provider", "ocrEngine", "languages"):
        assert key not in body


def test_the_missing_domain_language_provider_id_comes_from_the_catalog():
    got = _as_the_control_room_returns_it(da_li.build_li("t_update2"))
    dom = next(iter(da_li.load_catalog()["domains"].values()))
    assert da_li.li_to_update_body(got)["domainLanguageProviderId"] == dom["domainLanguageProviderId"]


def test_an_instance_from_a_domain_outside_the_catalog_says_what_is_missing():
    got = _as_the_control_room_returns_it(da_li.build_li("t_update3"))
    got["domain"]["id"] = "00000000-0000-0000-0000-000000000000"
    with pytest.raises(da_li.LIError, match="domainLanguageProviderId"):
        da_li.li_to_update_body(got)


def test_the_update_body_does_not_change_the_dict_it_was_given():
    got = _as_the_control_room_returns_it(da_li.build_li("t_update4"))
    before = copy.deepcopy(got)
    da_li.li_to_update_body(got)
    assert got == before


# ---------------------------------------------------------------- edits in place

def _invoice_with_vendor_off():
    li = da_li.build_li("t_edit", fields=["invoice_number"])
    cat = next(f for f in da_li.load_catalog()["domains"]["invoice"]["fields"] if f["name"] == "vendor_name")
    off = da_li._from_catalog(cat, "KEY_VALUE")
    off["isEnabled"] = False
    li["fields"].append(off)
    return li


def test_enabling_a_built_in_field_instead_of_adding_a_custom_one():
    li = _invoice_with_vendor_off()
    done = da_li.apply_changes(li, {"enable": ["vendor_name"], "genai": "Open_AI"})
    assert da_li.find_field(li, "vendor_name")["isEnabled"] is True
    assert done == ["vendor -> Open_AI", "enabled vendor_name"]


def test_a_custom_field_that_reuses_a_built_ins_label_is_caught_before_the_server_does():
    li = _invoice_with_vendor_off()
    da_li.apply_changes(li, {"custom_fields": [{"name": "vendor_label", "displayName": "Vendor Name"}]})
    assert any("duplicate field displayName" in p for p in da_li.check_li(li))


def test_a_bad_vendor_or_change_key_is_refused_locally():
    li = da_li.build_li("t_edit2")
    with pytest.raises(da_li.LIError, match="genai"):
        da_li.apply_changes(li, {"genai": "BadVendor123"})
    with pytest.raises(da_li.LIError, match="unknown change keys"):
        da_li.apply_changes(li, {"colour": "red"})


# ---------------------------------------------------------------- the API calls

class _Resp:
    def __init__(self, status=200, data=None):
        self.status_code, self._data, self.text = status, data or {}, json.dumps(data or {})

    def json(self):
        return self._data


class _Rec:
    def __init__(self, resp):
        self.resp, self.calls, self.base_url = resp, [], "https://cr.example"

    def request(self, method, url, **kw):
        self.calls.append((method, url, kw))
        return self.resp


def test_get_li_reads_the_instance_url():
    c = _Rec(_Resp(200, {"id": "abc", "name": "n"}))
    assert da_api.get_li(c, "abc")["name"] == "n"
    assert c.calls[0][0] == "get" and c.calls[0][1].endswith("/cognitive/v3/learninginstances/abc")


def test_update_li_puts_the_flat_body_to_the_instance_url():
    got = _as_the_control_room_returns_it(da_li.build_li("t_put"))
    c = _Rec(_Resp(200, {"id": "abc"}))
    da_api.update_li(c, "abc", got)
    method, url, kw = c.calls[0]
    assert method == "put" and url.endswith("/cognitive/v3/learninginstances/abc")
    assert kw["json"]["domainLanguageProviderId"] and "domain" not in kw["json"]


def test_update_li_reports_the_servers_reason_and_accepts_an_empty_answer():
    got = _as_the_control_room_returns_it(da_li.build_li("t_put2"))
    with pytest.raises(da_api.DAError, match="IQLI114"):
        da_api.update_li(_Rec(_Resp(400, {"code": "IQLI114"})), "abc", got)

    class _Empty(_Resp):
        def json(self):
            raise ValueError("no body")
    assert da_api.update_li(_Rec(_Empty(204)), "abc", got) == {}


# ---------------------------------------------------------------- the command line needs no file

class _Fake:
    base_url, username = "https://cr.example", "someone"


@pytest.fixture
def cr(monkeypatch):
    """A Control Room that records what the CLI sends."""
    seen = {"created": [], "updated": []}
    stored = _as_the_control_room_returns_it(_invoice_with_vendor_off())
    stored["id"] = "id-1"
    monkeypatch.setattr(doc_automation, "client", lambda: _Fake())
    monkeypatch.setattr(da_api, "name_available", lambda c, n: True)
    monkeypatch.setattr(da_api, "create_li", lambda c, body: seen["created"].append(body) or {"id": "id-1", "name": body["name"]})
    monkeypatch.setattr(da_api, "find_process", lambda c, n: {"path": "p"})
    monkeypatch.setattr(da_api, "find_li", lambda c, n: {"label": n, "value": "id-1", "detail": {}} if n == "t_edit" else None)
    monkeypatch.setattr(da_api, "get_li", lambda c, i: copy.deepcopy(stored))
    monkeypatch.setattr(da_api, "update_li", lambda c, i, li: seen["updated"].append(li) or {})
    return seen


def test_create_with_a_name_and_a_vendor_writes_no_file(cr, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    rc = doc_automation.main(["create", "--name", "t_nofile", "--genai", "Open_AI", "--fields", "invoice_number", "--yes", "--wait", "0"])
    assert rc == 0
    assert cr["created"][0]["name"] == "t_nofile" and cr["created"][0]["genaiProvider"] == "Open_AI"
    assert list(tmp_path.iterdir()) == []


def test_create_with_neither_a_file_nor_a_vendor_asks_for_the_vendor(cr):
    rc = doc_automation.main(["create", "--name", "t_nofile", "--yes"])
    assert rc == 1 and cr["created"] == []


def test_check_with_a_name_and_a_vendor_lints_in_memory(capsys):
    assert doc_automation.main(["check", "--name", "t_lint", "--genai", "Gemini"]) == 0
    assert capsys.readouterr().out.strip() == "OK"


def test_update_enables_a_field_and_switches_the_vendor_in_place(cr):
    rc = doc_automation.main(["update", "t_edit", "--enable", "vendor_name", "--genai", "Open_AI", "--yes"])
    assert rc == 0
    sent = cr["updated"][0]
    assert da_li.find_field(sent, "vendor_name")["isEnabled"] is True and sent["genaiProvider"] == "Open_AI"


def test_update_refuses_an_unknown_instance_and_an_empty_change(cr):
    with pytest.raises(SystemExit):
        doc_automation.main(["update", "nope", "--genai", "Open_AI", "--yes"])
    with pytest.raises(SystemExit):
        doc_automation.main(["update", "t_edit", "--yes"])
    assert cr["updated"] == []


def test_update_stops_on_a_problem_the_lint_finds(cr, tmp_path):
    spec = tmp_path / "c.json"
    spec.write_text(json.dumps({"custom_fields": [{"name": "x", "displayName": "Vendor Name"}]}))
    assert doc_automation.main(["update", "t_edit", "--spec", str(spec), "--yes"]) == 1
    assert cr["updated"] == []


def test_build_li_without_out_writes_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert doc_automation.main(["build-li", "--name", "t_b", "--genai", "Open_AI"]) == 0
    assert list(tmp_path.iterdir()) == [] and "t_b" in capsys.readouterr().out


# ---------------------------------------------------------------- the direct-extraction TaskBot

def _node(bot, command):
    found = []

    def walk(nodes):
        for n in nodes:
            if n["commandName"] == command:
                found.append(n)
            walk(n.get("children") or [])
    walk(bot["nodes"])
    return found[0]


def test_the_extractor_bot_picks_the_instance_by_name_in_variable_mode():
    bot = da_extract_bot.build_extractor_bot()
    attrs = {a["name"]: a["value"] for a in _node(bot, "ExtractionCommand")["attributes"]}
    assert attrs["SelectLearningInstance"]["string"] == "FROM_TEXT"
    assert attrs["learningInstanceFromText"]["expression"] == "$sLearningInstanceName$"
    assert attrs["inputFilePath"] == {"type": "FILE", "expression": "$fInputFile$"}
    assert da_extract_bot.find_problems(bot) == []


def test_the_extractor_bot_reads_the_record_slots_that_were_confirmed():
    bot = da_extract_bot.build_extractor_bot()
    sources = {n["returnTo"]["variableName"]: n["attributes"][0]["value"]["expression"]
               for n in (_node(bot, "assign"),) }          # first assign only: the document id
    assert sources == {"sDocumentId": "$rExtractResult[0]$"}
    assigns = []

    def walk(nodes):
        for n in nodes:
            if n["commandName"] == "assign":
                assigns.append((n["returnTo"]["variableName"], n["attributes"][0]["value"]["expression"]))
            walk(n.get("children") or [])
    walk(bot["nodes"])
    assert ("sExtractStatus", "$rExtractResult[3]$") in assigns
    assert ("sExtractedDataJson", "$rGetResult[3]$") in assigns


def test_the_extractor_bot_has_inputs_outputs_titles_and_only_the_packages_it_uses():
    bot = da_extract_bot.build_extractor_bot()
    by_name = {v["name"]: v for v in bot["variables"]}
    assert by_name["sLearningInstanceName"]["input"] and by_name["fInputFile"]["input"] and by_name["fInputFile"]["type"] == "FILE"
    assert by_name["sExtractedDataJson"]["output"] and by_name["sExtractStatus"]["output"]
    assert {p["name"] for p in bot["packages"]} == {"Document-Extraction", "Step", "String"}
    titles = [n["attributes"][0]["value"]["string"] for n in bot["nodes"]]
    assert all(titles)


def test_the_check_catches_the_server_instance_mode_that_the_editor_rejects():
    bot = da_extract_bot.build_extractor_bot()
    for a in _node(bot, "ExtractionCommand")["attributes"]:
        if a["name"] == "SelectLearningInstance":
            a["value"]["string"] = "FROM_API"
    assert any("FROM_API" in p for p in da_extract_bot.find_problems(bot))


def test_creating_the_extractor_bot_makes_a_windows_taskbot_and_saves_its_content():
    calls = []

    class C:
        def ensure_folder(self, path):
            calls.append(("folder", path))
            return "f1"

        def create_bot(self, name, desc, folder_id, target):
            calls.append(("create", name, folder_id, target))
            return "b1"

        def save_bot_content(self, file_id, bot, target):
            calls.append(("save", file_id, target, len(bot["nodes"])))

        def get_file_info(self, file_id):
            return {"path": "Automation Anywhere\\Bots\\X\\DA_Extractor"}

    assert da_extract_bot.create_extractor_bot(C(), "DA_Extractor", "Bots\\X").endswith("DA_Extractor")
    assert ("create", "DA_Extractor", "f1", "taskbot_windows") in calls and ("save", "b1", "taskbot_windows", 2) in calls
