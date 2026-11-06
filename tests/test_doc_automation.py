import json
import zipfile

import pytest

from scripts import da_api, da_compare, da_li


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
