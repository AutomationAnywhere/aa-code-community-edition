import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from scripts import da_api, da_compare, da_li

ROOT_DIR = Path(__file__).resolve().parent.parent


def test_build_default_invoice_li_is_valid_and_optional():
    li = da_li.build_li("t_invoices")
    assert da_li.check_li(li) == []
    assert [f["name"] for f in li["fields"]] == ["invoice_number", "invoice_date", "po_number", "receiver_address",
                                                 "ship_to_address", "total_amount"]
    assert len(li["tables"][0]["tableHeaders"]) == 4
    assert all(f["isRequired"] is False for f in li["fields"])
    assert li["isCloudExtraction"] is True and li["genaiProvider"] == "Open_AI"
    assert li["ocrEngineId"] == da_li.OCR_ENGINES["abbyy"]


def test_build_with_custom_field_and_options():
    li = da_li.build_li("t2", genai="Gemini", ocr="google", cloud=False, fields=["invoice_number"],
                        custom_fields=[{"name": "Is Credit", "prompt": "Is this a credit? Yes or No.[@GenAIVision]"}])
    assert li["isCloudExtraction"] is False and li["genaiProvider"] == "Gemini"
    assert li["ocrEngineId"] == da_li.OCR_ENGINES["google"]
    custom = li["fields"][-1]
    assert custom["isCustom"] and custom["customAliases"] == [] and custom["domainObjectId"] == ""


def test_unknown_builtin_and_missing_constants_are_rejected():
    with pytest.raises(da_li.LIError):
        da_li.build_li("x", fields=["nope"])
    with pytest.raises(da_li.LIError, match="domain constants"):
        da_li.build_li("x", domain="waybill")


def test_prompt_limit_and_duplicate_display_names_are_caught():
    li = da_li.build_li("t3")
    da_li.set_prompt(li, "invoice_number", "x" * 1001)
    assert any("1001 chars" in p for p in da_li.check_li(li))
    li = da_li.build_li("t3")
    da_li.add_custom_field(li, {"name": "other", "displayName": "Invoice Number"})
    assert any("duplicate field displayName" in p for p in da_li.check_li(li))


def test_alias_rules_only_check_custom_aliases():
    li = da_li.build_li("t4")
    assert da_li.check_li(li) == []          # AA's own defaultAliases contain duplicates; must not be flagged
    f = da_li.find_field(li, "po_number")
    f["customAliases"] = ["Order Ref", "Order Ref"]
    assert any("appears twice" in p for p in da_li.check_li(li))
    f["customAliases"] = ["INVOICE NO."]     # collides case-insensitively with invoice_number's default alias
    assert any("collides" in p for p in da_li.check_li(li))


def test_write_and_read_dw_roundtrip_with_asq(tmp_path):
    li = da_li.build_li("t5")
    cid = "11111111-2222-3333-4444-555555555555"
    cluster = {"fingerprint": {"fileName": "a.pdf", "learningInstanceId": li["id"]}}
    da_li.add_field_asq(cluster, li["id"], cid, "invoice_number", "What is the voucher number?")
    da_li.add_column_asq(cluster, li["id"], cid, "description", "Return only the description column.")
    da_li.add_column_asq(cluster, li["id"], cid, "description", "Replaced prompt.")   # replaces, no duplicate
    path = da_li.write_dw(tmp_path / "t5.dw", li, {cid: cluster})
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        assert names[0] == "learningInstance.json" and names[-1] == "metadata.json"
        assert f"clusterFiles/{cid}.json" in names
        assert not z.read("learningInstance.json").endswith(b"\n")
    li2, meta, clusters = da_li.read_dw(path)
    assert meta["clusterFiles"] == [cid] and li2["id"] == li["id"]
    fb = clusters[cid]["feedback"]
    assert len(fb["adaptiveKeyValues"]) == 1 and fb["adaptiveKeyValues"][0]["isDefaultQueryProvided"] is False
    cols = fb["adaptiveTables"][0]["adaptiveColumns"]
    assert [c["adaptiveSearchQuery"] for c in cols] == ["Replaced prompt."]
    assert fb["adaptiveTables"][0]["isDefaultPromptProvided"] is True
    assert da_li.check_li(li2, clusters) == []
    long = "y" * 1001
    da_li.add_field_asq(clusters[cid], li["id"], cid, "po_number", long)
    assert any("ASQ po_number" in p for p in da_li.check_li(li2, clusters))


def test_bump_version_and_builtin_field_deletion():
    li = da_li.build_li("t6")
    assert da_li.bump_version(li) == 2
    da_li.delete_builtin_field(li, "total_amount")
    assert "total_amount" not in [f["name"] for f in li["fields"]]
    with pytest.raises(da_li.LIError):
        da_li.delete_builtin_field(li, "total_amount")


def test_process_paths_and_uri():
    assert da_api.process_path("My LI") == "Automation Anywhere\\Bots\\Document Workspace Processes\\My LI\\My LI"
    assert da_api.process_uri("My LI") == ("repository:///Automation%20Anywhere/Bots/Document%20Workspace%20Processes/"
                                           "My%20LI/My%20LI")


def test_discover_documents(tmp_path):
    (tmp_path / "a.pdf").write_bytes(b"x")
    (tmp_path / "b.txt").write_bytes(b"x")
    assert [p.name for p in da_api.discover_documents(tmp_path)] == ["a.pdf"]
    with pytest.raises(da_api.DAError):
        da_api.discover_documents(tmp_path / "missing")
    with pytest.raises(da_api.DAError):
        da_api.discover_documents(tmp_path, [str(tmp_path / "nope.pdf")])


@pytest.mark.parametrize("label,truth,got,status", [
    ("Total", 1234.5, "$1,234.50", "match"),
    ("Total", "(7054.22)", "-7054.22", "match"),
    ("Lease ID", "09177L01", "09177L01", "match"),
    ("Lease ID", "09177L01", "4049049", "mismatch"),
    ("Date", "07/03/2025", "7/3/2025", "match"),
    ("Name", "Acme Corp.", "ACME CORP", "match"),
    ("Name", None, "abc", "extra"),
    ("Name", "abc", "", "mismatch"),
    ("Name", "?", "abc", "unverified"),
    ("Name", "", "", "match"),
])
def test_compare_field(label, truth, got, status):
    assert da_compare.compare_field(label, truth, got)[0] == status


def test_compare_table_matches_by_amount():
    matched, missing, extra = da_compare.compare_table([("Widget", 100.0), ("Gadget", 50.0)],
                                                       [("Widget", 100.0), ("Gizmo", 20.0)])
    assert len(matched) == 1 and matched[0][2] is True
    assert missing == [("Gadget", 50.0)] and extra == [("Gizmo", 20.0)]


def test_compare_report_end_to_end(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Doc A"
    ws["A1"], ws["A2"] = "a.pdf", "test invoice"
    for r in [["Form Fields"], ["Field", "Truth Value", "Notes"], ["invoice_number", "INV-1", ""],
              ["total_amount", 1234.5, ""], [], ["Table Line Items"], ["Row #", "description", "Amount", "Notes"],
              [1, "Widget", 100.0, ""]]:
        ws.append(r)
    wb.save(tmp_path / "truth.xlsx")
    ok = tmp_path / "res" / "Success"
    ok.mkdir(parents=True)
    (ok / "11111111-aaaa-bbbb-cccc-000000000001_a.pdf.csv").write_text(
        "invoice_number,total_amount,description,total_price\nINV-2,\"$1,234.50\",Widget,100.00\n", encoding="utf-8")
    report, tally = da_compare.run(tmp_path / "res", tmp_path / "truth.xlsx", {}, ("description", "total_price"))
    assert "| invoice_number | INV-1 | INV-2 |" in report
    assert tally["total_amount"] == [1, 1] and tally["invoice_number"] == [0, 1]


def test_to_number_strips_a_cr_suffix():
    from scripts.da_compare import to_number
    assert to_number("1,234.56 CR") == 1234.56
    assert to_number("(1,234.56)") == -1234.56
    assert to_number("09177L01") is None


def test_model_connection_is_optional_and_checked_only_when_chosen():
    li = da_li.build_li("mc1", genai="Gemini")
    assert li["modelConnectionId"] == "" and da_li.check_li(li) == []        # AAI-hosted model: valid as is
    entry = {"id": "c-1", "name": "SE GPT", "vendor": {"name": "OpenAI"}, "model": {"displayName": "GPT-5"}}
    with pytest.raises(da_li.LIError, match="cloud extraction"):           # cloud extraction is AAI-hosted only
        da_li.set_model_connection(li, da_li.connection_from_validate(entry))
    da_li.set_model_connection(li, da_li.connection_from_validate(entry), task_bot=True)
    assert li["isCloudExtraction"] is False
    assert li["genaiProvider"] == "NA" and li["modelConnectionName"] == "SE GPT" and da_li.check_li(li) == []
    li["modelConnectionId"] = ""
    assert any("model connection" in p for p in da_li.check_li(li))
    da_li.set_model_connection(li, None, "Anthropic")
    assert li["genaiProvider"] == "Anthropic" and da_li.check_li(li) == []


def test_build_cli_requires_a_vendor(tmp_path):
    with pytest.raises(SystemExit):
        da_li._cli(["build", "--name", "x", "--out", str(tmp_path / "x.dw")])


class _FakeClient:
    base_url = "https://cr.example"

    def __init__(self):
        self.sent = []

    def request(self, method, url, **kw):
        self.sent.append((method, url, kw))
        return type("R", (), {"status_code": 204, "text": ""})()


class _StatusClient:
    base_url = "https://cr.example"

    def __init__(self, lookup_status):
        self.lookup_status, self.urls = lookup_status, []

    def request(self, method, url, **kw):
        self.urls.append(url.rsplit("/", 1)[-1])
        status = self.lookup_status if url.endswith("/lookup") else 200
        return type("R", (), {"status_code": status, "text": "", "json": lambda self: {"processId": 1}})()


def test_ensure_published_publishes_only_when_needed():
    c = _StatusClient(404)
    assert da_api.ensure_published(c, "LI") == "published" and c.urls == ["lookup", "publish"]
    c = _StatusClient(200)
    assert da_api.ensure_published(c, "LI") == "already published" and c.urls == ["lookup"]
    c = _StatusClient(200)
    assert da_api.ensure_published(c, "LI", force=True) == "published" and c.urls == ["publish"]
    with pytest.raises(da_api.DAError):
        da_api.ensure_published(_StatusClient(500), "LI")


def test_import_sends_the_model_connection_like_the_ui():
    c = _FakeClient()
    da_api.import_dw(c, {"fileKey": "k1", "isNew": True, "isCloudExtraction": False, "modelConnectionId": "mc-1"})
    files = c.sent[0][2]["files"]
    assert {k: v[1] for k, v in files.items()} == {"fileKey": "k1", "feedbackOperation": "NO_OPERATION",
                                                    "isCloudExtraction": "false", "modelConnectionId": "mc-1"}
    c2 = _FakeClient()
    da_api.import_dw(c2, {"fileKey": "k2", "isNew": False, "isCloudExtraction": True, "modelConnectionId": ""},
                     genai_provider="Open_AI")
    files2 = {k: v[1] for k, v in c2.sent[0][2]["files"].items()}
    assert files2 == {"fileKey": "k2", "feedbackOperation": "MERGE", "isCloudExtraction": "true",
                      "genaiProvider": "Open_AI"}                        # AAI-hosted model, as the UI sends it


def test_check_flags_a_model_connection_with_cloud_extraction():
    li = da_li.build_li("mc2", genai="Open_AI", cloud=True)
    li.update({"genaiProvider": "NA", "modelConnectionId": "c-1", "modelConnectionName": "SE GPT"})
    assert any("cloud extraction" in p for p in da_li.check_li(li))


def test_the_generated_process_is_looked_up_in_the_private_workspace():
    """Import creates the process in the user's private workspace; an unscoped file search finds nothing there."""
    seen = {}

    class Client:
        def find_file_by_path(self, path, workspace=None):
            seen.update(path=path, workspace=workspace)
            return {"id": "9", "path": path}

    assert da_api.find_process(Client(), "my_li")["id"] == "9"
    assert seen["workspace"] == "private" and seen["path"].endswith("\\my_li\\my_li")


def test_the_generated_process_falls_back_to_the_public_workspace():
    """A person can check the generated process in to the public workspace themselves (for example so another bot's
    Process.CreateRequestV2 can reference it) -- it must still be found, from the other workspace, not reported missing."""
    seen = []

    class Client:
        def find_file_by_path(self, path, workspace=None):
            seen.append(workspace)
            if workspace == "private":
                raise ValueError("no file at that path")
            return {"id": "9", "path": path}

    result = da_api.find_process(Client(), "my_li")
    assert result["id"] == "9"
    assert seen == ["private", "public"]


def test_a_custom_field_may_not_reuse_the_label_of_an_unused_built_in_field():
    """The API holds every built-in field of the domain (unused ones with isEnabled false) and refuses duplicate display
    names (IQLI114), so a custom 'Vendor Name' fails on the server even though the file lists only the enabled fields."""
    with pytest.raises(da_li.LIError, match="built-in.*Vendor Name|Vendor Name.*built-in"):
        da_li.build_li("t_dup", custom_fields=[{"name": "vendor_name", "displayName": "Vendor Name", "dataType": "TEXT",
                                                 "prompt": "Who issued this invoice?"}])


def test_a_custom_field_with_a_new_label_is_fine_and_the_check_ignores_case():
    ok = da_li.build_li("t_ok", custom_fields=[{"name": "vendor_company", "displayName": "Vendor Company", "dataType": "TEXT",
                                                 "prompt": "Who issued this invoice?"}])
    assert da_li.check_li(ok) == []
    with pytest.raises(da_li.LIError, match="built-in"):
        da_li.build_li("t_case", custom_fields=[{"name": "x", "displayName": "vendor name", "dataType": "TEXT", "prompt": "p"}])


def test_a_hand_edited_file_with_the_clash_is_caught_by_check():
    li = da_li.build_li("t_edit", custom_fields=[{"name": "vendor_company", "displayName": "Vendor Company", "dataType": "TEXT",
                                                   "prompt": "p"}])
    li["fields"][-1]["displayName"] = "Vendor Name"
    assert any("built-in" in p for p in da_li.check_li(li))


def test_a_built_in_field_that_is_enabled_is_not_reported_as_its_own_duplicate():
    assert da_li.check_li(da_li.build_li("t_plain")) == []


# ------------------------------------------------------------------ creating an instance directly (what the UI wizard does)
def _body(**kw):
    return da_li.to_create_body(da_li.build_li("t_direct", **kw))


def test_the_create_body_names_the_domain_the_way_the_wizard_does():
    b = _body()
    assert b["domain"] == {"id": b["domainId"], "version": 1, "name": "Invoices", "description": "Invoices domain", "systemDomain": True}
    assert b["status"] == "PRIVATE" and b["domainVersion"] == 1 and b["name"] == "t_direct"
    assert b["domainLanguageId"] and b["ocrEngineId"] and b["genaiProvider"] == "Open_AI" and b["isCloudExtraction"] is True


def test_the_create_body_carries_every_built_in_field_with_the_unused_ones_switched_off():
    li = da_li.build_li("t_direct")
    b = da_li.to_create_body(li)
    catalog = da_li.load_catalog()["domains"]["invoice"]
    assert len(b["fields"]) == catalog["totalFields"]
    assert {f["name"] for f in b["fields"] if f["isEnabled"]} == {f["name"] for f in li["fields"]}
    off = [f for f in b["fields"] if not f["isEnabled"]]
    assert off and all(f["domainObjectId"] and f["isCustom"] is False for f in off)
    assert len({f["id"] for f in b["fields"]}) == len(b["fields"])


def test_the_create_body_keeps_custom_fields_and_every_table_column():
    b = _body(custom_fields=[{"name": "vendor_company", "displayName": "Vendor Company Name", "dataType": "TEXT", "prompt": "Who sent it?"}])
    custom = [f for f in b["fields"] if f["isCustom"]]
    assert [f["name"] for f in custom] == ["vendor_company"] and custom[0]["searchQuery"]["searchQueryValue"] == "Who sent it?"
    names = [f["displayName"] for f in b["fields"]]
    assert len(names) == len(set(names))                        # the server refuses duplicate labels (IQLI114)
    cols = b["tables"][0]["tableHeaders"]
    assert len(cols) == da_li.load_catalog()["domains"]["invoice"]["totalColumns"] and sum(c["isEnabled"] for c in cols) == 4


def test_making_the_create_body_leaves_the_instance_untouched():
    li = da_li.build_li("t_direct")
    before = json.dumps(li, sort_keys=True)
    da_li.to_create_body(li)
    assert json.dumps(li, sort_keys=True) == before


def test_a_domain_the_catalog_does_not_know_cannot_be_created_directly():
    li = da_li.build_li("t_direct")
    li["domainId"] = "00000000-0000-0000-0000-000000000000"
    with pytest.raises(da_li.LIError, match="import"):
        da_li.to_create_body(li)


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


def test_create_li_posts_the_body_as_json_to_the_learning_instances_endpoint():
    c = _Rec(_Resp(200, {"id": "abc", "name": "n"}))
    assert da_api.create_li(c, {"name": "n"})["id"] == "abc"
    method, url, kw = c.calls[0]
    assert method == "post" and url.endswith("/cognitive/v3/learninginstances") and kw["json"] == {"name": "n"}


def test_create_li_reports_the_servers_reason_when_it_refuses():
    c = _Rec(_Resp(400, {"code": "IQLI114", "message": "duplicate field display names Vendor Name"}))
    with pytest.raises(da_api.DAError, match="Vendor Name"):
        da_api.create_li(c, {"name": "n"})


def test_the_name_check_url_encodes_the_name_and_reads_available():
    c = _Rec(_Resp(200, {"available": False}))
    assert da_api.name_available(c, "my li/x") is False
    assert c.calls[0][1].endswith("/cognitive/v3/learninginstances/checkavailability/my%20li%2Fx")


def test_the_cli_has_a_create_command_and_the_skill_prefers_it_for_a_new_instance():
    text = (ROOT_DIR / "capabilities" / "document-automation" / "ROLE.md").read_text()
    assert "doc_automation.py create" in text
    out = subprocess.run([sys.executable, str(ROOT_DIR / "scripts" / "doc_automation.py"), "create", "--help"],
                         capture_output=True, text=True)
    assert out.returncode == 0 and "--yes" in out.stdout


# ------------------------------------------------------------------ the Unstructured document type (no built-in fields)
LEASE_FIELDS = [
    {"name": "landlord_name", "displayName": "Landlord Name", "prompt": "What is the Landlord Name?"},
    {"name": "property_address", "displayName": "Rental Property Address", "prompt": "What is the address of the rental property?"},
    {"name": "renter_name", "displayName": "Renter Name", "prompt": "What is the name of the renter in this lease document?"},
    {"name": "lease_start_date", "displayName": "Lease Start Date", "prompt": "What is the start date of this lease?"},
    {"name": "lease_end_date", "displayName": "Lease End Date", "prompt": "What is the end date of this lease?"},
]


def _lease(**kw):
    return da_li.build_li("t_lease", domain="unstructured", custom_fields=LEASE_FIELDS, **kw)


def test_an_unstructured_instance_has_only_the_fields_you_define_and_the_constants_the_wizard_sent():
    li = _lease()
    assert da_li.check_li(li) == []
    assert li["domainId"] == "8cfac775-8dea-4cf0-85db-6683d90d6f73"
    assert li["providerId"] == "c9c9a577-ee89-4dbd-9ed3-22da484ee4e8"
    assert li["domainLanguageProviderId"] == "6c847b8d-9a9d-4c4a-98aa-7426f8fe3486"
    assert [f["name"] for f in li["fields"]] == [f["name"] for f in LEASE_FIELDS] and all(f["isCustom"] for f in li["fields"])
    assert li["tables"][0]["tableHeaders"] == []


def test_each_prompt_you_wrote_is_kept_word_for_word():
    prompts = {f["name"]: f["searchQuery"]["searchQueryValue"] for f in _lease()["fields"]}
    assert prompts["property_address"] == "What is the address of the rental property?"
    assert prompts["renter_name"] == "What is the name of the renter in this lease document?"


def test_an_unstructured_instance_does_not_use_validator_feedback_learning():
    li = _lease()
    assert li["isHeuristicFeedbackEnabled"] is False and all(f["isFieldHeuristicFeedbackEnabled"] is False for f in li["fields"])


def test_a_field_with_no_prompt_asks_for_its_label_not_its_internal_name():
    li = da_li.build_li("t_p", domain="unstructured", custom_fields=[{"name": "lease_end_date", "displayName": "Lease End Date"}])
    assert li["fields"][0]["searchQuery"]["searchQueryValue"] == "What is the Lease End Date?"


def test_an_unstructured_instance_needs_at_least_one_field():
    with pytest.raises(da_li.LIError, match="no built-in fields"):
        da_li.build_li("t_empty", domain="unstructured")


def test_the_unstructured_create_body_matches_the_wizards():
    b = da_li.to_create_body(_lease())
    assert b["domain"] == {"id": "8cfac775-8dea-4cf0-85db-6683d90d6f73", "version": 1, "name": "Unstructured document",
                           "description": "Unstructured domain like contracts", "systemDomain": True}
    assert len(b["fields"]) == 5 and b["tables"][0]["tableHeaders"] == [] and b["isHeuristicFeedbackEnabled"] is False
    assert b["isCloudExtraction"] is True


def test_cloud_extraction_is_the_default_and_on_prem_can_be_chosen():
    assert _lease()["isCloudExtraction"] is True and _lease(cloud=False)["isCloudExtraction"] is False


def test_the_catalog_knows_all_four_domains():
    assert set(da_li.load_catalog()["domains"]) >= {"invoice", "waybill", "bol", "unstructured"}
