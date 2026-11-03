"""One folder per project. The main executable thing is in its root; what it needs sits in sub-folders:
agent -> Tools, process / automation -> Dependencies, AI Skills in a sub-folder of those, an agent inside a process in its own folder."""
import pytest

from scripts.project_layout import ProjectLayout, lint_placement, resolve_project_parent


def test_an_agent_project_keeps_its_tools_and_their_skills_below_it():
    L = ProjectLayout("agent", "Quakes", "Bots\\Claude")
    assert L.folder("main") == "Bots\\Claude\\Quakes"
    assert L.folder("tool") == "Bots\\Claude\\Quakes\\Tools"
    assert L.folder("skill") == "Bots\\Claude\\Quakes\\Tools\\AI Skills"


@pytest.mark.parametrize("kind", ["process", "automation"])
def test_a_process_or_automation_project_keeps_what_it_needs_in_dependencies(kind):
    L = ProjectLayout(kind, "Triage", "Bots\\Claude")
    assert L.folder("main") == "Bots\\Claude\\Triage"
    assert L.folder("dependency") == "Bots\\Claude\\Triage\\Dependencies"
    assert L.folder("skill") == "Bots\\Claude\\Triage\\Dependencies\\AI Skills"


def test_an_agent_inside_a_process_gets_its_own_folder_with_tools_and_skills():
    L = ProjectLayout("process", "Trip", "Bots\\Claude")
    assert L.folder("agent", agent="Booker") == "Bots\\Claude\\Trip\\Dependencies\\Booker"
    assert L.folder("tool", agent="Booker") == "Bots\\Claude\\Trip\\Dependencies\\Booker\\Tools"
    assert L.folder("skill", agent="Booker") == "Bots\\Claude\\Trip\\Dependencies\\Booker\\Tools\\AI Skills"


def test_roles_that_do_not_fit_the_project_kind_are_refused():
    with pytest.raises(ValueError):
        ProjectLayout("agent", "P", "Bots").folder("dependency")        # an agent's helpers are tools
    with pytest.raises(ValueError):
        ProjectLayout("process", "P", "Bots").folder("tool")            # a process's own helpers are dependencies; an agent's tools need agent=
    with pytest.raises(ValueError):
        ProjectLayout("agent", "P", "Bots").folder("agent", agent="X")   # an agent project is itself the agent
    with pytest.raises(ValueError):
        ProjectLayout("nonsense", "P", "Bots")


def test_all_folders_lists_every_folder_to_create_in_order():
    L = ProjectLayout("process", "Trip", "Bots\\Claude")
    assert L.all_folders(agents=["Booker"]) == [
        "Bots\\Claude\\Trip", "Bots\\Claude\\Trip\\Dependencies", "Bots\\Claude\\Trip\\Dependencies\\AI Skills",
        "Bots\\Claude\\Trip\\Dependencies\\Booker", "Bots\\Claude\\Trip\\Dependencies\\Booker\\Tools",
        "Bots\\Claude\\Trip\\Dependencies\\Booker\\Tools\\AI Skills"]


def test_lint_placement_reports_assets_in_the_wrong_folder():
    L = ProjectLayout("agent", "Quakes", "Bots\\Claude")
    ok = [("main", None, "Automation Anywhere\\Bots\\Claude\\Quakes\\QuakeAgent"),
          ("tool", None, "Automation Anywhere\\Bots\\Claude\\Quakes\\Tools\\ListQuakes"),
          ("skill", None, "Automation Anywhere\\Bots\\Claude\\Quakes\\Tools\\AI Skills\\Briefing")]
    assert lint_placement(L, ok) == []
    bad = ok[:2] + [("skill", None, "Automation Anywhere\\Bots\\Claude\\Briefing")]
    out = lint_placement(L, bad)
    assert len(out) == 1 and "Briefing" in out[0] and "AI Skills" in out[0]


def test_the_project_parent_defaults_to_the_saved_default_folder():
    assert resolve_project_parent({"default_folder_path": "Bots\\Claude"}) == "Bots\\Claude"
    assert resolve_project_parent({}) == "Bots\\Claude"


def test_a_saved_pattern_is_filled_from_the_answers_and_missing_ones_are_named():
    prof = {"project_path_pattern": "Bots\\{Region}\\{Department}", "default_folder_path": "Bots\\Claude"}
    assert resolve_project_parent(prof, {"Region": "US", "Department": "HR"}) == "Bots\\US\\HR"
    with pytest.raises(KeyError) as e:
        resolve_project_parent(prof, {"Region": "US"})
    assert "Department" in str(e.value)


def test_an_explicit_answer_beats_the_saved_preference():
    prof = {"project_path_pattern": "Bots\\{Region}", "default_folder_path": "Bots\\Claude"}
    assert resolve_project_parent(prof, explicit="Bots\\Finance\\AP") == "Bots\\Finance\\AP"


def test_references_by_path_are_repointed_in_both_spellings_without_touching_longer_names():
    from scripts.project_layout import repoint_references
    old = "Automation Anywhere\\Bots\\Claude\\WowPWJudge"
    new = "Automation Anywhere\\Bots\\Claude\\Price Watch\\Tools\\WowPWJudge"
    content = {"a": {"string": "repository:///Automation%20Anywhere/Bots/Claude/WowPWJudge"},
               "b": ["Automation Anywhere\\Bots\\Claude\\WowPWJudge"],
               "c": "Automation Anywhere\\Bots\\Claude\\WowPWJudgeSkill",
               "d": "repository:///Automation%20Anywhere/Bots/Claude/WowPWJudgeSkill", "n": 3}
    out, count = repoint_references(content, {old: new})
    assert out["a"]["string"] == "repository:///Automation%20Anywhere/Bots/Claude/Price%20Watch/Tools/WowPWJudge"
    assert out["b"] == [new]
    assert out["c"] == content["c"] and out["d"] == content["d"] and out["n"] == 3
    assert count == 2 and content["b"] == [old]                 # counted, and the input is left alone


class FakeClient:
    """Records what rehome_assets does to Control Room."""
    def __init__(self, infos, contents):
        self.infos, self.contents, self.calls, self.n = infos, contents, [], 100
        self.saved, self.created = {}, {}

    def ensure_folder(self, path, workspace="private"):
        return "F:" + path

    def get_file_info(self, i):
        return self.infos[i]

    def get_bot_content(self, i):
        return self.contents[i]

    def create_bot(self, name, description, parent, target):
        self.n += 1
        self.created[str(self.n)] = (name, parent, target)
        return str(self.n)

    def save_bot_content(self, i, content, target="api_task"):
        self.saved[i] = (content, target)

    def check_in(self, ids, comment, **kw):
        self.calls.append(("check_in", list(ids)))
        return {i: "pub" + i for i in ids}


def test_rehome_creates_copies_in_the_project_folders_repoints_them_and_checks_them_in_callees_first(monkeypatch):
    import scripts.project_layout as pl
    saved_skills = {}
    monkeypatch.setattr("scripts.aa_assets.save_ai_skill", lambda c, i, name, content: saved_skills.setdefault(i, (name, content)))
    old = "Automation Anywhere\\Bots\\Claude\\Brief"
    infos = {"1": {"name": "Brief", "path": old, "type": "application/vnd.aa.prompt", "description": "d"},
             "2": {"name": "Tool", "path": "Automation Anywhere\\Bots\\Claude\\Tool", "type": "application/vnd.aa.headlessbot", "description": "d2"},
             "3": {"name": "Agent", "path": "Automation Anywhere\\Bots\\Claude\\Agent", "type": "application/vnd.aa.aiagent", "description": "d3"}}
    contents = {"1": {"metadata": {"name": "Brief"}}, "2": {"ref": "repository:///Automation%20Anywhere/Bots/Claude/Brief"},
                "3": {"tool": "Automation Anywhere\\Bots\\Claude\\Tool"}}
    c = FakeClient(infos, contents)
    L = ProjectLayout("agent", "Quakes", "Bots\\Claude")
    new_ids, public = pl.rehome_assets(c, L, [("1", "skill", None), ("2", "tool", None), ("3", "main", None)])
    assert [c.created[i][1] for i in ("101", "102", "103")] == [
        "F:Bots\\Claude\\Quakes\\Tools\\AI Skills", "F:Bots\\Claude\\Quakes\\Tools", "F:Bots\\Claude\\Quakes"]
    assert [c.created[i][2] for i in ("101", "102", "103")] == ["ai_skill", "api_task", "ai_agent"]
    assert saved_skills["101"][0] == "Brief"
    assert c.saved["102"][0]["ref"] == "repository:///Automation%20Anywhere/Bots/Claude/Quakes/Tools/AI%20Skills/Brief"
    assert c.saved["103"][0]["tool"] == "Automation Anywhere\\Bots\\Claude\\Quakes\\Tools\\Tool"
    assert c.calls == [("check_in", ["101", "102", "103"])] and public["103"] == "pub103"


def test_folders_for_a_project_without_ai_skills_leave_the_skills_folders_out():
    from scripts.project_layout import ProjectLayout
    lay = ProjectLayout("process", "Loan", "Bots\\Claude")
    assert lay.all_folders(skills=False) == ["Bots\\Claude\\Loan", "Bots\\Claude\\Loan\\Dependencies"]
    assert lay.folder("skill") in lay.all_folders()                                  # the default is unchanged
    with_agent = lay.all_folders(["Risk"], skills=False)
    assert not any("AI Skills" in f for f in with_agent) and lay.folder("tool", agent="Risk") in with_agent
