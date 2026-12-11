"""Where the assets of one project live in Control Room.

One folder per project. The main executable thing sits in its root (a process, an automation or an agent). What it needs sits below it:

    <parent>\\<Project>\\<main>                           the process / automation / agent
    <parent>\\<Project>\\Tools\\...                       an agent's TaskBots and API Tasks
    <parent>\\<Project>\\Tools\\AI Skills\\...            skills those tools call
    <parent>\\<Project>\\Dependencies\\...                a process's or automation's TaskBots and API Tasks
    <parent>\\<Project>\\Dependencies\\AI Skills\\...      skills those call
    <parent>\\<Project>\\Dependencies\\<Agent>\\          an agent a process uses, with its own Tools and Tools\\AI Skills

Where <parent> is comes from the user's preferences (profile.json: `project_path_pattern` or `default_folder_path`) and is asked about
when a new project starts, because organisations file things as e.g. HR > Project or US > HR > Project.
"""
from __future__ import annotations
import re

KINDS = ("process", "automation", "agent")
DEFAULT_PARENT = "Bots\\Claude"
TOOLS, DEPENDENCIES, SKILLS = "Tools", "Dependencies", "AI Skills"


class ProjectLayout:
    def __init__(self, kind: str, project: str, parent: str = DEFAULT_PARENT):
        if kind not in KINDS:
            raise ValueError(f"project kind must be one of {KINDS}, not {kind!r}")
        self.kind, self.project = kind, project
        self.root = "\\".join(p for p in (parent.replace("/", "\\").strip("\\"), project) if p)

    def folder(self, role: str, agent: str | None = None) -> str:
        """The folder an asset of this role belongs in. Roles: main, dependency (a process's or automation's helper), tool (an agent's
        helper), skill, agent (an agent used by a process). `agent=` names which agent a tool/skill belongs to when the project is a
        process or automation."""
        if role == "main":
            return self.root
        if self.kind == "agent":
            if agent or role == "agent":
                raise ValueError("an agent project is itself the agent: its helpers are tools, in Tools")
            if role == "dependency":
                raise ValueError("an agent's helpers are tools (Tools), not dependencies")
            helpers = f"{self.root}\\{TOOLS}"
            return {"tool": helpers, "skill": f"{helpers}\\{SKILLS}"}[self._known(role)]
        deps = f"{self.root}\\{DEPENDENCIES}"
        if role == "agent":
            if not agent:
                raise ValueError("name the agent: folder('agent', agent='Name')")
            return f"{deps}\\{agent}"
        if agent:                                    # an agent's own helpers
            if role == "dependency":
                raise ValueError("an agent's helpers are tools")
            tools = f"{deps}\\{agent}\\{TOOLS}"
            return {"tool": tools, "skill": f"{tools}\\{SKILLS}"}[self._known(role)]
        if role == "tool":
            raise ValueError("a process's or automation's helpers are dependencies; an agent's tools need agent='Name'")
        return {"dependency": deps, "skill": f"{deps}\\{SKILLS}"}[self._known(role)]

    @staticmethod
    def _known(role: str) -> str:
        if role not in ("dependency", "tool", "skill"):
            raise ValueError(f"unknown role {role!r}")
        return role

    def all_folders(self, agents: list | None = None, skills: bool = True) -> list:
        """Every folder to create for this project, parents before children. `skills=False` leaves out the (otherwise empty) AI Skills folders."""
        if self.kind == "agent":
            return [self.root, self.folder("tool")] + ([self.folder("skill")] if skills else [])
        out = [self.root, self.folder("dependency")] + ([self.folder("skill")] if skills else [])
        for name in agents or []:
            out += [self.folder("agent", agent=name), self.folder("tool", agent=name)] + ([self.folder("skill", agent=name)] if skills else [])
        return out

    def ensure(self, client, agents: list | None = None, skills: bool = True) -> dict:
        """Create the folders in Control Room's private workspace; returns {folder path: folder id}. Pass `skills=False` when the project has no AI Skills."""
        return {path: client.ensure_folder(path) for path in self.all_folders(agents, skills)}


def _repo_path(path: str) -> str:
    path = path.replace("/", "\\").strip("\\")
    return path[len("Automation Anywhere\\"):] if path.lower().startswith("automation anywhere\\") else path


def lint_placement(layout: ProjectLayout, assets: list) -> list:
    """assets = [(role, agent or None, full repository path of the file)]. Returns one sentence per asset that is not in the folder
    its role belongs in."""
    problems = []
    for role, agent, path in assets:
        want = layout.folder(role, agent=agent).lower()
        have = _repo_path(path).rsplit("\\", 1)[0].lower()
        if have != want:
            name = path.rsplit("\\", 1)[-1]
            problems.append(f"{name} is a {role} and belongs in {layout.folder(role, agent=agent)}, but it is in {_repo_path(path).rsplit(chr(92), 1)[0]}")
    return problems


def resolve_project_parent(profile: dict, answers: dict | None = None, explicit: str | None = None) -> str:
    """The folder a new project's folder goes in. What the user says for this project wins; else the saved pattern
    (`project_path_pattern`, e.g. "Bots\\{Region}\\{Department}" -- raises KeyError naming the placeholders still to ask); else
    `default_folder_path`; else Bots\\Claude."""
    if explicit:
        return explicit.replace("/", "\\").strip("\\")
    pattern = profile.get("project_path_pattern")
    if pattern:
        answers = answers or {}
        missing = [k for k in re.findall(r"\{(\w+)\}", pattern) if k not in answers]
        if missing:
            raise KeyError(f"ask the user for: {', '.join(missing)}")
        return pattern.format(**answers).strip("\\")
    return (profile.get("default_folder_path") or DEFAULT_PARENT).strip("\\")


def repoint_references(content, moves: dict):
    """After files move, whatever points at them BY PATH must follow: an agent's tool nodes, a task's skill reference, a process step.
    `moves` = {old full path: new full path} (backslashes, "Automation Anywhere\\..."). Both spellings the Control Room stores are
    rewritten -- `Automation Anywhere\\Bots\\X\\Name` and `repository:///Automation%20Anywhere/Bots/X/Name` -- and a longer name that merely
    starts with the old one (WowPWJudgeSkill vs WowPWJudge) is left alone. Returns (new content, number of strings changed)."""
    from urllib.parse import quote
    rules = []
    for old, new in moves.items():
        rules.append((re.compile(re.escape(old) + r"(?![\w%])"), new))
        rules.append((re.compile(re.escape(quote(old.replace("\\", "/"), safe="/")) + r"(?![\w%])"), quote(new.replace("\\", "/"), safe="/")))
    changed = 0

    def walk(o):
        nonlocal changed
        if isinstance(o, dict):
            return {k: walk(v) for k, v in o.items()}
        if isinstance(o, list):
            return [walk(v) for v in o]
        if isinstance(o, str):
            s = o
            for rx, repl in rules:
                s = rx.sub(lambda _m, r=repl: r, s)
            if s != o:
                changed += 1
            return s
        return o
    return walk(content), changed


_TARGET_BY_TYPE = {"headlessbot": "api_task", "prompt": "ai_skill", "aiagent": "ai_agent"}


def rehome_assets(client, layout: ProjectLayout, items: list, agents: list | None = None, check_in: bool = True):
    """Put existing assets into a project's folders. A checked-in file can be neither moved nor copied, so each one is re-created in the
    new folder from its old content, every reference BY PATH between the moved files is re-pointed, and (optionally) the new files are checked in
    -- callees first, so list `items` skills, then tools/dependencies, then the main thing.
    items = [(old file id, role, agent or None)]. Returns ({old id: new private id}, {new private id: new public id}). The old files are left in place; retire
    them yourself once the new ones are verified (checked-in files have dependants that still point at them)."""
    from scripts.aa_assets import save_ai_skill
    folders = layout.ensure(client, agents)
    infos = {old: client.get_file_info(old) for old, _, _ in items}
    moves = {infos[old]["path"]: "Automation Anywhere\\" + layout.folder(role, agent=agent) + "\\" + infos[old]["name"]
             for old, role, agent in items}
    new_ids = {}
    for old, role, agent in items:
        info, kind = infos[old], infos[old]["type"].split(".")[-1]
        if kind == "taskbot":
            target = "taskbot_macos" if client.intended_target(info) != "WINDOWS" else "taskbot_windows"
        else:
            target = _TARGET_BY_TYPE[kind]
        new = client.create_bot(info["name"], info.get("description") or "", folders[layout.folder(role, agent=agent)], target)
        content, _ = repoint_references(client.get_bot_content(old), moves)
        if kind == "prompt":
            save_ai_skill(client, new, info["name"], content)
        else:
            client.save_bot_content(new, content, target)
        new_ids[old] = new
    public = client.check_in(list(new_ids.values()), f"Re-home into the {layout.project} project layout") if check_in else {}
    return new_ids, public
