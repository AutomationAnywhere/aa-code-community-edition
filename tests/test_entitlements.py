"""What this user can actually build: the licence (read from the Control Room), their role, a smoke test, and their own word.

Evidence is combined, never trusted alone: a smoke test the tenant accepted or refused beats everything; the user's own statement
comes next; licence + role is an inference ("likely"), and anything missing is "unknown", never assumed.
"""
import pytest
import requests

from scripts import entitlements as ent
from scripts.aa_client import AAClient


# ------------------------------------------------------------------ fixtures
def product(name, **metrics):
    return {"id": 1, "name": name, "licenseType": "PURCHASED",
            "productMetrics": [{"name": k, "unit": "u", "purchasedCount": v[0], "usedCountByThisCr": 0,
                                "usedCountByAllCr": 0, "availableCount": v[1]} for k, v in metrics.items()]}


FULL = [product("AutomationCredits", AIAutomationCredits=(122000, 100000), DocAutomationCredits=(122000, 100000)),
        product("AutomationAnywhereRoboticInterface", CPCInteractions=(100000, 99000)),
        product("APIAsService", apicall=(1000900, 628905)),
        product("ControlRoom")]


def perms(*pairs):
    return [{"resourceType": r, "action": a} for r, a in pairs]


class FakeClient:
    def __init__(self, products=FULL, features=("DEVELOPMENT",), permissions=None, details=None, fail=()):
        self._p, self._f, self._perm, self._d, self._fail = products, features, permissions, details, fail

    def _go(self, what, value):
        if what in self._fail:
            raise requests.HTTPError(f"{what} exploded")
        return value

    def license_details(self):
        return self._go("details", self._d if self._d is not None else {"type": "PURCHASED", "licenseMode": "CloudLicense",
                                                                        "expirationDate": "2029-07-31T23:59:59Z"})

    def license_products(self):
        return self._go("products", self._p)

    def my_user_record(self):
        return self._go("user", None if self._f is None and self._perm is None
                        else {"licenseFeatures": self._f, "permissions": self._perm})


# ------------------------------------------------------------------ licence evidence
def test_automation_credits_mean_ai_skills_and_agents():
    ev = ent.licence_evidence(FULL, ["DEVELOPMENT"])
    assert ev["ai_skill"]["state"] == "yes" and ev["ai_agent"]["state"] == "yes"
    assert "ai automation credits" in ev["ai_skill"]["basis"].lower()


def test_a_zero_ai_credit_purchase_is_not_a_licence_for_ai():
    ev = ent.licence_evidence([product("AutomationCredits", AIAutomationCredits=(0, 0))], ["DEVELOPMENT"])
    assert ev["ai_skill"]["state"] == "no" and ev["ai_agent"]["state"] == "no"


def test_credits_that_are_used_up_are_still_licensed_but_say_so():
    ev = ent.licence_evidence([product("AutomationCredits", AIAutomationCredits=(1000, 0))], ["DEVELOPMENT"])
    assert ev["ai_skill"]["state"] == "yes" and "none left" in ev["ai_skill"]["note"]


def test_a_product_missing_from_a_readable_list_is_no_but_an_unreadable_list_is_unknown():
    assert ent.licence_evidence([product("ControlRoom")], ["DEVELOPMENT"])["ai_skill"]["state"] == "no"
    unreadable = ent.licence_evidence(None, None)
    assert {e["state"] for e in unreadable.values()} == {"unknown"}


def test_taskbots_need_the_development_licence_on_the_users_own_account():
    assert ent.licence_evidence(FULL, ["DEVELOPMENT"])["taskbot"]["state"] == "yes"
    assert ent.licence_evidence(FULL, ["RUNTIME"])["taskbot"]["state"] == "no"
    assert ent.licence_evidence(FULL, None)["taskbot"]["state"] == "unknown"


def test_process_and_api_task_rules_are_marked_inferred_not_stated():
    ev = ent.licence_evidence(FULL, ["DEVELOPMENT"])
    assert ev["process"]["state"] == "yes" and ev["process"]["confidence"] == "inferred"
    assert ev["api_task"]["state"] == "yes" and ev["api_task"]["confidence"] == "inferred"
    assert ev["ai_skill"]["confidence"] == "stated"


# ------------------------------------------------------------------ role evidence
def test_a_process_role_is_the_view_and_manage_permission():
    assert ent.role_evidence(perms(("process", "viewandmanageallprocess")))["process"]["state"] == "yes"
    assert ent.role_evidence(perms(("process", "viewandmanagemyfoldersprocess")))["process"]["state"] == "yes"
    assert ent.role_evidence(perms(("process", "viewallrequests")))["process"]["state"] == "no"


def test_ai_roles_need_model_connections_and_agents_need_agent_connections_too():
    only_models = ent.role_evidence(perms(("modelconnections", "viewmodelconnections")))
    assert only_models["ai_skill"]["state"] == "yes" and only_models["ai_agent"]["state"] == "no"
    both = ent.role_evidence(perms(("modelconnections", "viewmodelconnections"), ("agentconnections", "viewagentconnections")))
    assert both["ai_agent"]["state"] == "yes"


def test_an_unreadable_role_is_unknown_not_no():
    assert {e["state"] for e in ent.role_evidence(None).values()} == {"unknown"}


# ------------------------------------------------------------------ the verdict
def v(licence="unknown", role="unknown", smoke=None, attested=None):
    return ent.verdict(licence={"state": licence, "basis": "b"}, role={"state": role, "basis": "r"}, smoke=smoke, attested=attested)


def test_a_smoke_test_the_tenant_accepted_beats_a_licence_that_says_no():
    assert v(licence="no", smoke={"ok": True, "detail": "created and removed"})["state"] == "confirmed"


def test_a_smoke_test_the_tenant_refused_beats_the_users_word():
    out = v(licence="yes", smoke={"ok": False, "detail": "403 no permission"}, attested=True)
    assert out["state"] == "unavailable" and "403 no permission" in out["reason"]


def test_the_users_word_comes_before_inference_both_ways():
    assert v(licence="no", attested=True)["state"] == "attested"
    assert v(licence="yes", role="yes", attested=False)["state"] == "unavailable"


def test_licence_and_role_agreeing_is_likely_and_any_no_is_unlikely():
    assert v(licence="yes", role="yes")["state"] == "likely"
    assert v(licence="yes", role="unknown")["state"] == "likely"
    assert v(licence="yes", role="no")["state"] == "unlikely"
    assert v(licence="no", role="yes")["state"] == "unlikely"
    assert v()["state"] == "unknown"


def test_usable_means_confirmed_attested_or_likely():
    assert [ent.usable(s) for s in ("confirmed", "attested", "likely", "unlikely", "unavailable", "unknown")] == \
           [True, True, True, False, False, False]


def test_only_unproven_states_need_a_question_or_a_smoke_test():
    assert [ent.needs_confirmation(s) for s in ("confirmed", "attested", "likely", "unlikely", "unavailable", "unknown")] == \
           [False, False, True, True, False, True]


# ------------------------------------------------------------------ gathering (never raises, never assumes)
def test_refresh_stores_licence_and_role_evidence_and_keeps_the_rest_of_the_profile(tmp_path):
    path = str(tmp_path / "profile.json")
    from scripts.config import save_profile, load_profile
    save_profile({"test_email": "me@example.com"}, path)
    out = ent.refresh(FakeClient(permissions=perms(("process", "viewandmanageallprocess"))), path)
    saved = load_profile(path)
    assert saved["test_email"] == "me@example.com"
    assert saved["entitlements"]["licence"]["ai_skill"]["state"] == "yes"
    assert saved["entitlements"]["role"]["process"]["state"] == "yes"
    assert saved["entitlements"]["licence_details"]["licenseMode"] == "CloudLicense"
    assert out["process"]["state"] == "likely"


def test_when_every_read_is_denied_everything_is_unknown_and_nothing_raises(tmp_path):
    out = ent.refresh(FakeClient(products=None, features=None, permissions=None, details=None, fail=("details",)),
                      str(tmp_path / "p.json"))
    assert {x["state"] for x in out.values()} == {"unknown"}


def test_one_failing_call_does_not_lose_the_others(tmp_path):
    out = ent.refresh(FakeClient(fail=("products",), permissions=perms(("process", "viewandmanageallprocess"))), str(tmp_path / "p.json"))
    assert out["taskbot"]["licence"]["state"] == "yes"       # from the user record
    assert out["ai_skill"]["licence"]["state"] == "unknown"  # the product list failed
    assert out["process"]["role"]["state"] == "yes"


def test_a_refresh_keeps_a_smoke_result_and_an_attestation_already_recorded(tmp_path):
    path = str(tmp_path / "p.json")
    ent.record_smoke("ai_agent", True, "created and removed", path)
    ent.record_attestation("process", False, path)
    out = ent.refresh(FakeClient(products=[]), path)
    assert out["ai_agent"]["state"] == "confirmed"
    assert out["process"]["state"] == "unavailable"


def test_current_reads_the_saved_verdicts_without_calling_the_tenant(tmp_path):
    path = str(tmp_path / "p.json")
    ent.refresh(FakeClient(), path)
    assert ent.current(path)["ai_skill"]["state"] == "likely"
    assert ent.current(str(tmp_path / "none.json"))["ai_skill"]["state"] == "unknown"


def test_an_unknown_capability_name_is_refused(tmp_path):
    with pytest.raises(ValueError, match="process, taskbot"):
        ent.record_attestation("bots", True, str(tmp_path / "p.json"))


# ------------------------------------------------------------------ Process first
def verdicts(**states):
    base = {c: {"state": "unknown"} for c in ent.CAPABILITIES}
    base.update({k: {"state": s} for k, s in states.items()})
    return base


def test_with_processes_available_every_solution_is_a_process_calling_workers():
    shape = ent.solution_shape(verdicts(process="confirmed", taskbot="likely", api_task="unavailable"))
    assert shape["wrapper"] == "process" and shape["workers"] == ["taskbot"]


def test_without_processes_the_plugin_builds_standalone_and_says_what_a_process_would_add():
    shape = ent.solution_shape(verdicts(process="unavailable", taskbot="confirmed"))
    assert shape["wrapper"] is None and "process" in shape["note"].lower()


def test_an_unproven_process_licence_means_ask_and_try_not_skip():
    shape = ent.solution_shape(verdicts(process="unknown", taskbot="confirmed"))
    assert shape["wrapper"] is None and shape["confirm_first"] == "process"


# ------------------------------------------------------------------ client calls
class _Resp:
    def __init__(self, status=200, body=None):
        self.status_code, self._b, self.text = status, body, ""

    def json(self):
        return self._b

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}")


@pytest.fixture
def aa(tmp_path):
    c = AAClient("https://example.cloud.automationanywhere.digital", "u", "k", token_cache_path=str(tmp_path / "t.json"))
    c.authenticate = lambda: "tok"
    return c


def test_license_details_reads_the_documented_endpoint_and_returns_none_when_denied(aa, monkeypatch):
    seen = []
    monkeypatch.setattr("scripts.aa_client.requests.get", lambda url, **kw: seen.append(url) or _Resp(200, {"type": "PURCHASED"}))
    assert aa.license_details() == {"type": "PURCHASED"}
    assert seen == ["https://example.cloud.automationanywhere.digital/v2/license/details"]
    monkeypatch.setattr("scripts.aa_client.requests.get", lambda url, **kw: _Resp(403))
    assert aa.license_details() is None


def test_license_products_pages_through_the_list_and_returns_none_when_denied(aa, monkeypatch):
    pages = [{"list": [{"name": f"P{i}"} for i in range(200)]}, {"list": [{"name": "last"}]}]
    sent = []
    monkeypatch.setattr("scripts.aa_client.requests.post", lambda url, **kw: sent.append((url, kw["json"])) or _Resp(200, pages[len(sent) - 1]))
    out = aa.license_products()
    assert len(out) == 201 and out[-1]["name"] == "last"
    assert sent[0][0].endswith("/v2/license/product/list") and sent[1][1]["page"]["offset"] == 200
    monkeypatch.setattr("scripts.aa_client.requests.post", lambda url, **kw: _Resp(401))
    assert aa.license_products() is None


def test_my_user_record_returns_none_when_the_user_may_not_read_it(aa, monkeypatch):
    aa.current_user_id = lambda: "42"
    monkeypatch.setattr("scripts.aa_client.requests.get", lambda url, **kw: _Resp(200, {"licenseFeatures": ["DEVELOPMENT"]}))
    assert aa.my_user_record()["licenseFeatures"] == ["DEVELOPMENT"]
    monkeypatch.setattr("scripts.aa_client.requests.get", lambda url, **kw: _Resp(403))
    assert aa.my_user_record() is None


# ------------------------------------------------------------------ the smoke test (builds a throw-away asset, then removes it)
class SmokeClient:
    def __init__(self, create_error=None, delete_error=None):
        self.created, self.deleted, self._ce, self._de = [], [], create_error, delete_error

    def create_bot(self, name, description, parent_folder_id, target):
        if self._ce:
            raise self._ce
        self.created.append((name, target, parent_folder_id))
        return "f1"

    def delete_file(self, file_id):
        if self._de:
            raise self._de
        self.deleted.append(file_id)


def http_error(status, text="refused"):
    r = requests.Response()
    r.status_code = status
    r._content = text.encode()
    return requests.HTTPError(f"{status} -- {text}", response=r)


def test_a_smoke_test_creates_the_right_kind_of_file_then_removes_it_and_records_success(tmp_path):
    path, c = str(tmp_path / "p.json"), SmokeClient()
    out = ent.smoke_test(c, "ai_agent", "folder9", path=path)
    assert out["ok"] is True
    assert c.created[0][1] == "ai_agent" and c.created[0][2] == "folder9" and c.created[0][0].startswith("_aa_smoke_ai_agent_")
    assert c.deleted == ["f1"]
    assert ent.current(path)["ai_agent"]["state"] == "confirmed"


def test_taskbots_are_smoke_tested_for_the_users_platform(tmp_path):
    c = SmokeClient()
    ent.smoke_test(c, "taskbot", "f", platform="macos", path=str(tmp_path / "p.json"))
    assert c.created[0][1] == "taskbot_macos"
    ent.smoke_test(c, "taskbot", "f", path=str(tmp_path / "p.json"))
    assert c.created[1][1] == "taskbot_windows"


def test_a_refusal_from_the_control_room_is_recorded_with_its_own_words_and_nothing_is_deleted(tmp_path):
    path, c = str(tmp_path / "p.json"), SmokeClient(create_error=http_error(403, "You do not have permission to create this"))
    out = ent.smoke_test(c, "process", "f", path=path)
    assert out["ok"] is False and "do not have permission" in out["detail"]
    assert ent.current(path)["process"]["state"] == "unavailable" and c.deleted == []


def test_a_licence_limit_reply_counts_as_a_refusal(tmp_path):
    c = SmokeClient(create_error=http_error(402, "license.exceeded"))
    assert ent.smoke_test(c, "api_task", "f", path=str(tmp_path / "p.json"))["ok"] is False


def test_a_server_or_network_failure_is_not_a_refusal_and_records_nothing(tmp_path):
    path = str(tmp_path / "p.json")
    with pytest.raises(requests.HTTPError):
        ent.smoke_test(SmokeClient(create_error=http_error(500, "boom")), "ai_skill", "f", path=path)
    assert ent.current(path)["ai_skill"]["state"] == "unknown"


def test_if_the_test_file_cannot_be_removed_it_still_counts_and_names_the_leftover(tmp_path):
    path = str(tmp_path / "p.json")
    out = ent.smoke_test(SmokeClient(delete_error=http_error(412, "checked out")), "api_task", "f", path=path)
    assert out["ok"] is True and "_aa_smoke_api_task_" in out["detail"] and "could not remove" in out["detail"]
