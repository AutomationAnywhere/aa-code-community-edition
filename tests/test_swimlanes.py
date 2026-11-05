import copy
import json
from pathlib import Path

import pytest

from scripts import swimlanes as sl

FIXTURE = Path(__file__).parent / "fixtures" / "process" / "process_with_swimlanes.json"
LANES = ["Customer Service Team", "AI Agents", "Automations"]
ASSIGN = {"ProcessRequest": LANES[0], "DocumentExtraction": LANES[1], "AI Agent": LANES[1],
          "Review AI Response": LANES[0], "Send Response": LANES[2]}


def _plain():
    """The editor-saved example with its lanes taken off, as process-builder would hand it over."""
    p = json.loads(FIXTURE.read_text(encoding="utf-8"))
    p.pop("swimlanes")
    p.pop("swimlaneStacking")
    p["packages"] = [x for x in p["packages"] if x["name"] != "Swimlane"]
    for n, _, _ in sl._flow(p):
        n["layout"] = {"x": 0, "y": 0}
    return p


def _by_anchor(p):
    return {(n.get("anchor") or {}).get("string"): n for n, _, _ in sl._flow(p) if n.get("anchor")}


def test_every_node_gets_a_lane_and_the_lanes_stack_without_gaps():
    p = _plain()
    rep = sl.add_swimlanes(p, LANES, ASSIGN)
    assert sl.check_swimlanes(p) == []
    assert [l["attributes"][0]["value"]["string"] for l in p["swimlanes"]] == LANES
    assert p["swimlaneStacking"] == "TOP_TO_BOTTOM" and p["orphans"] == []
    assert any(x["name"] == "Swimlane" for x in p["packages"])
    assert sum(len(v) for v in rep.values()) == len(list(sl._flow(p)))
    ys = [(l["layout"]["y"], l["layout"]["height"]) for l in p["swimlanes"]]
    assert all(ys[i][0] + ys[i][1] == ys[i + 1][0] for i in range(2))
    assert len({l["layout"]["width"] for l in p["swimlanes"]}) == 1


def test_assigned_steps_land_in_their_lane_and_unassigned_nodes_follow_the_node_before_them():
    p = _plain()
    sl.add_swimlanes(p, LANES, ASSIGN)
    assert sl.lane_of(p, "ProcessRequest") == LANES[0] and sl.lane_of(p, "Get Doc Data") == LANES[1]
    assert sl.lane_of(p, "Send Response") == LANES[2] and sl.lane_of(p, "A2A Close Ticket") == LANES[2]
    ends = [n for n, _, _ in sl._flow(p) if n["commandName"] == "End"]
    titles = {l["uid"]: sl._title(l) for l in p["swimlanes"]}
    assert sorted(titles[e["layout"]["swimlaneUid"]] for e in ends) == sorted([LANES[0], LANES[2]])


def test_edge_handles_follow_where_the_next_node_sits():
    p = _plain()
    sl.add_swimlanes(p, LANES, ASSIGN)
    a = _by_anchor(p)
    assert a["ProcessRequest"]["layout"].get("incomingEdgeSelfHandle") is None
    # Send Response is two lanes below the If that precedes it: arrives at the top, leaves from the bottom.
    assert a["Send Response"]["layout"]["incomingEdgeSelfHandle"] == "HANDLETOP"
    assert a["Send Response"]["layout"]["incomingEdgeSourceHandle"] == "HANDLEBOTTOM"
    # The next step in the same lane and row goes left to right.
    assert a["A2A Close Ticket"]["layout"]["incomingEdgeSelfHandle"] == "HANDLELEFT"
    assert a["A2A Close Ticket"]["layout"]["incomingEdgeSourceHandle"] == "HANDLERIGHT"
    # A node in a higher lane than its predecessor is entered from the bottom.
    assert a["Review AI Response"]["layout"]["incomingEdgeSelfHandle"] in ("HANDLEBOTTOM", "HANDLELEFT")


def test_no_two_nodes_share_a_spot_even_when_a_lane_holds_both_paths():
    p = _plain()
    sl.add_swimlanes(p, ["One lane"], {})
    assert sl.check_swimlanes(p) == []


def test_running_twice_gives_the_same_result_and_keeps_lane_uids():
    p = _plain()
    sl.add_swimlanes(p, LANES, ASSIGN)
    first = copy.deepcopy(p)
    sl.add_swimlanes(p, LANES, ASSIGN)
    assert p == first


def test_other_content_of_the_process_is_untouched():
    p = _plain()
    before = copy.deepcopy(p)
    sl.add_swimlanes(p, LANES, ASSIGN)
    strip = lambda d: {n["uid"]: {k: v for k, v in n.items() if k not in ("layout", "children", "branches")}
                       for n, _, _ in sl._flow(d)}
    assert strip(p) == strip(before)
    assert p["variables"] == before["variables"] and p["triggers"] == before["triggers"]


def test_unknown_lane_or_step_is_refused():
    with pytest.raises(sl.EditError, match="not one of the lanes"):
        sl.add_swimlanes(_plain(), LANES, {"AI Agent": "Robots"})
    with pytest.raises(sl.EditError, match="No node has the anchor"):
        sl.add_swimlanes(_plain(), LANES, {"No Such Step": LANES[0]})
    with pytest.raises(sl.EditError):
        sl.add_swimlanes(_plain(), ["a", "a"])


def test_the_editor_saved_example_passes_the_checker():
    assert sl.check_swimlanes(json.loads(FIXTURE.read_text(encoding="utf-8"))) == []


def _n(uid, x, y, children=None, cmd="Api"):
    return {"uid": uid, "commandName": cmd, "anchor": {"string": uid}, "layout": {"x": x, "y": y},
            "children": children or []}


def test_check_edge_overlaps_flags_a_node_in_a_connection_path():
    # B sits on the row between A and C, which A's then-path (C, one row below A) would run straight through.
    clear = {"nodes": [_n("A", 0, 0, [_n("C", 0, 400)]), _n("B", 440, 0)]}
    assert sl.check_edge_overlaps(clear) == []
    blocked = {"nodes": [_n("A", 0, 0, [_n("C", 0, 400)]), _n("B", 0, 200)]}
    assert "runs through ['B']" in sl.check_edge_overlaps(blocked)[0]


def test_check_edge_overlaps_flags_shared_line_and_crossing_from_an_editor_layout():
    # Layout of a real Process the editor drew with the then-branch End to the right of the Else (screenshot checked).
    def lay(n, x, y, h=None):
        n["layout"] = {"x": x, "y": y, **({"incomingEdgeSourceHandle": h} if h else {})}
        return n
    end_ok = lay(_n("EndOk", 0, 0, cmd="End"), 882, 830, "HANDLERIGHT")
    end_fail = lay(_n("EndFail", 0, 0, cmd="End"), 640, 940, "HANDLEBOTTOM")
    if_ = lay(_n("If", 0, 0, [end_ok], cmd="if"), 140, 740, "HANDLEBOTTOM")
    if_["branches"] = [lay({"uid": "Else", "commandName": "else", "children": [end_fail]}, 640, 740, "HANDLERIGHT")]
    probs = sl.check_edge_overlaps({"nodes": [lay(_n("Root", 0, 0), 140, 540), if_]})
    assert any("same line" in p for p in probs) and any("cross" in p for p in probs)
    end_ok["layout"].update({"x": 140, "y": 940, "incomingEdgeSourceHandle": "HANDLEBOTTOM"})
    assert sl.check_edge_overlaps({"nodes": [lay(_n("Root", 0, 0), 140, 540), if_]}) == []


def test_route_runs_left_and_draws_an_l_for_mixed_sides():
    src, dst = (500, 0, 635, 100), (100, 0, 235, 100)
    assert sl._route(src, dst, "HANDLELEFT", "HANDLERIGHT")[0][0] == (500, 50)     # leaves the left side
    l = sl._route((0, 300, 135, 400), (300, 0, 435, 100), "HANDLERIGHT", "HANDLEBOTTOM")
    assert l == [((135, 350), (367.5, 350)), ((367.5, 350), (367.5, 100))]           # right, then up into the bottom


def test_check_edge_overlaps_matches_editor_screenshots_for_ends_above_left_and_right():
    # Approximate coordinates from two editor screenshots of the same Process with End 5 moved.
    def build(end_xy, src_h, self_h):
        end_ok = {"uid": "EndOk", "commandName": "End", "anchor": {"string": "EndOk"},
                  "layout": {"x": end_xy[0], "y": end_xy[1], "incomingEdgeSourceHandle": src_h,
                             "incomingEdgeSelfHandle": self_h}}
        end_fail = {"uid": "EndFail", "commandName": "End", "layout": {"x": 640, "y": 940,
                    "incomingEdgeSourceHandle": "HANDLEBOTTOM", "incomingEdgeSelfHandle": "HANDLETOP"}}
        else_ = {"uid": "Else", "commandName": "else", "children": [end_fail], "layout": {"x": 640, "y": 740,
                 "incomingEdgeSourceHandle": "HANDLERIGHT", "incomingEdgeSelfHandle": "HANDLELEFT"}}
        if_ = {"uid": "If", "packageName": "If", "commandName": "if", "children": [end_ok], "branches": [else_],
               "layout": {"x": 140, "y": 740, "incomingEdgeSourceHandle": "HANDLEBOTTOM", "incomingEdgeSelfHandle": "HANDLETOP"}}
        return {"nodes": [{"uid": "Root", "commandName": "Api", "layout": {"x": 140, "y": 540}}, if_]}
    # End above and right of the If: out of the If's right side, then up into the End -> shares the If -> Else line.
    assert any("same line" in p for p in sl.check_edge_overlaps(build((393, 408), "HANDLERIGHT", "HANDLEBOTTOM")))
    # End above and left: out of the If's left side, turn halfway, into the End's right side -> clear.
    assert sl.check_edge_overlaps(build((-163, 520), "HANDLELEFT", "HANDLERIGHT")) == []


def _flicker_process():
    """Shape seen flickering in the editor: Form straight above the If, entered at its left handle from the If's top,
    and an End that ends up with its line through the Else."""
    def lay(n, x, y, self_h=None, src_h=None):
        n["layout"] = {"x": x, "y": y, **({"incomingEdgeSelfHandle": self_h, "incomingEdgeSourceHandle": src_h} if self_h else {})}
        return n
    form = lay(_n("FinalNotice", 0, 0, cmd="Form"), 525, -143, "HANDLELEFT", "HANDLETOP")
    end = lay(_n("End1", 0, 0, cmd="End"), 745, 268, "HANDLETOP", "HANDLERIGHT")
    else_ = lay({"uid": "Else", "commandName": "else", "children": []}, 745, 43, "HANDLELEFT", "HANDLERIGHT")
    if_ = lay(_n("If", 0, 0, [form, end], cmd="if"), 525, 43, "HANDLELEFT", "HANDLERIGHT")
    if_["branches"] = [else_]
    return {"nodes": [lay(_n("Root", 0, 0), 305, 43), if_]}


def test_check_layout_splits_errors_from_warnings():
    r = sl.check_layout(_flicker_process())
    assert any("runs through" in e for e in r["errors"])
    assert any("doubles back" in w for w in r["warnings"]) and not any("doubles back" in e for e in r["errors"])


def test_auto_layout_clears_errors_and_doubled_back_lines():
    p = _flicker_process()
    out = sl.auto_layout(p)
    assert out["errors"] == [] and out["warnings"] == [] and out["moved"]
    assert sl.check_edge_overlaps(p) == []


def test_auto_layout_leaves_a_clean_layout_alone_and_stays_in_the_lane():
    p = _flicker_process()
    sl.auto_layout(p)
    before = json.dumps(p, sort_keys=True)
    assert sl.auto_layout(p)["moved"] == [] and json.dumps(p, sort_keys=True) == before
    lane_p = json.loads(FIXTURE.read_text(encoding="utf-8"))
    uids = {n["uid"]: (n["layout"]["swimlaneUid"]) for n, _, _ in sl._flow(lane_p)}
    sl.auto_layout(lane_p)
    assert uids == {n["uid"]: n["layout"]["swimlaneUid"] for n, _, _ in sl._flow(lane_p)}


def test_auto_layout_snaps_a_near_miss_onto_the_row_of_the_node_before_it():
    p = _flicker_process()
    sl.auto_layout(p)
    ends = [n for n, _, _ in sl._flow(p) if n["uid"] == "End1"]
    form = next(n for n, _, _ in sl._flow(p) if n["uid"] == "FinalNotice")
    ends[0]["layout"]["y"] = form["layout"]["y"] - 50          # a little off the Form's row
    sl.auto_layout(p)
    assert ends[0]["layout"]["y"] == form["layout"]["y"]
    assert sl.check_edge_overlaps(p) == []


def test_auto_layout_spaces_a_moved_node_one_row_step_from_the_node_before_it():
    p = _flicker_process()
    sl.auto_layout(p)
    pos = {n["uid"]: n["layout"] for n, _, _ in sl._flow(p)}
    assert pos["FinalNotice"]["y"] - pos["If"]["y"] == sl.ROW_Y
    assert pos["End1"]["x"] - pos["FinalNotice"]["x"] == sl.COL_X and pos["End1"]["y"] == pos["FinalNotice"]["y"]


# ---- through the Process builder, and on the Processes the editor saved for the other tests

PROCESS_FIXTURES = Path(__file__).parent / "fixtures" / "process"


def _builder_process(lanes=None, assign=None):
    from scripts import forms as F, process_builder as P
    base = "Automation Anywhere/Bots/Claude/Lanes"
    io = [{"name": "sResult", "type": "STRING", "defaultValue": {"type": "STRING", "string": ""}, "output": True}]
    review = P.form_step("Review", f"{base}/Review", F.new_form("Review", [F.textbox("T1", "Note")]), ["Approve", "Reject"])
    steps = [P.api("Check", f"{base}/Check", io),
             P.if_(P.ref("Check", "sResult"), "EQ", "REVIEW", [review, P.end()],
                   [P.split({"Money": [P.api("Pay", f"{base}/Pay", io)], "Message": [P.bot("Notify", f"{base}/Notify", io)]}), P.end()])]
    root = P.root("Lanes", f"{base}/Start", F.new_form("Start", [F.textbox("TextBox0", "Item")]))
    return P, P.build(root, steps, lanes=lanes, assign=assign)


def test_build_without_lanes_is_unchanged():
    P, proc = _builder_process()
    assert proc["swimlanes"] == [] and P.check(proc) == []
    assert not any(p["name"] == "Swimlane" for p in proc["packages"])


def test_build_with_lanes_puts_every_step_in_a_lane_and_passes_check():
    lanes = ["Requester", "Automations", "Manager"]
    P, proc = _builder_process(lanes, {"ProcessRequest": lanes[0], "Check": lanes[1], "Review": lanes[2]})
    assert P.check(proc) == [] and sl.check_swimlanes(proc) == []
    assert sl.check_layout(proc)["errors"] == []
    assert sl.lane_of(proc, "Check") == lanes[1] and sl.lane_of(proc, "Review") == lanes[2]
    assert sl.lane_of(proc, "ProcessRequest") == lanes[0]


def test_a_split_lays_its_branches_out_before_the_join():
    lanes = ["Automations", "People"]
    P, proc = _builder_process(lanes, {"ProcessRequest": lanes[0], "Review": lanes[1]})
    pos = {(n.get("anchor") or {}).get("string") or n["commandName"]: n["layout"] for n, _, _ in sl._flow(proc)}
    merge = next(n["layout"] for n, _, _ in sl._flow(proc) if n["commandName"] == "SplitMerge")
    branch_x = [n["layout"]["x"] for n, _, _ in sl._flow(proc) if n["commandName"] in ("SplitBranchStart", "SplitBranchEnd")]
    assert merge["x"] > max(branch_x)
    assert sl.check_layout(proc)["errors"] == []


def test_build_refuses_an_unknown_lane():
    with pytest.raises(sl.EditError, match="not one of the lanes"):
        _builder_process(["One"], {"Check": "Two"})


@pytest.mark.parametrize("name", sorted(p.name for p in PROCESS_FIXTURES.glob("*.json") if p.name != "start_form_one_textbox.json"
                                         and p.name != "process_with_swimlanes.json"))
def test_every_saved_process_can_be_laid_out_in_lanes(name):
    proc = json.loads((PROCESS_FIXTURES / name).read_text(encoding="utf-8"))
    sl.add_swimlanes(proc, ["First", "Second"], {})
    assert sl.check_swimlanes(proc) == []
    out = sl.auto_layout(proc)
    assert sl.check_swimlanes(proc) == []
    assert out["errors"] == [] and sl.check_layout(proc)["errors"] == []


def test_parallel_branches_fan_out_sideways_on_rows_of_their_own():
    proc = json.loads((PROCESS_FIXTURES / "process_form_split_join_bots.json").read_text(encoding="utf-8"))
    sl.add_swimlanes(proc, ["Only"], {})
    starts = [n["layout"] for n, _, _ in sl._flow(proc) if n["commandName"] == "SplitBranchStart"]
    assert len({s["y"] for s in starts}) == len(starts) and len({s["x"] for s in starts}) == 1
    assert all(s["incomingEdgeSourceHandle"] == "HANDLERIGHT" and s["incomingEdgeSelfHandle"] == "HANDLELEFT" for s in starts)
    assert sl.check_layout(proc)["errors"] == []


def test_a_split_branch_sits_in_the_lane_of_its_first_step_and_is_clear():
    from scripts import forms as F, process_builder as P
    base = "Automation Anywhere/Bots/Claude/Lanes"
    fs = {n: F.new_form(n, [F.textbox("TextBox0", n)]) for n in ("Pay", "Sign", "Setup", "Tell")}
    step = lambda n: P.form_step(n, f"{base}/{n}", fs[n], ["Done"])
    steps = [P.split({"PayBranch": [step("Pay")], "SignBranch": [step("Sign")], "SetupBranch": [step("Setup")],
                      "TellBranch": [step("Tell")]}), P.end()]
    lanes = ["Coordinator", "Finance", "Legal"]
    proc = P.build(P.root("Lanes", f"{base}/Start", F.new_form("Start", [F.textbox("TextBox0", "Item")])), steps,
                   lanes=lanes, assign={"Pay": "Finance", "Sign": "Legal"})
    assert sl.lane_of(proc, "PayBranch") == "Finance" and sl.lane_of(proc, "SignBranch") == "Legal"
    assert sl.lane_of(proc, "SetupBranch") == "Coordinator"
    starts = [n["layout"] for n, _, _ in sl._flow(proc) if n["commandName"] == "SplitBranchStart"]
    assert all(s["incomingEdgeSourceHandle"] == "HANDLERIGHT" for s in starts)
    assert sl.check_layout(proc) == {"errors": [], "warnings": []} and P.warnings(proc) == []


def test_layout_findings_are_warnings_not_check_problems():
    from scripts import process_builder as P
    p = _plain()
    sl.add_swimlanes(p, LANES, ASSIGN)
    a = _by_anchor(p)
    a["Get Doc Data"]["layout"].update(x=a["DocumentExtraction"]["layout"]["x"],
                                       y=a["DocumentExtraction"]["layout"]["y"] + 2 * sl.ROW_Y)   # a line now runs through it
    assert sl.check_layout(p)["errors"]
    assert not any("connection" in m for m in P.check(p))
    assert any(m.startswith("Layout: ") for m in P.warnings(p))


def test_auto_layout_keeps_moved_nodes_inside_the_lane_width():
    p = _plain()
    sl.add_swimlanes(p, LANES, ASSIGN)
    sl.auto_layout(p)
    lanes = {l["uid"]: l["layout"] for l in p["swimlanes"]}
    for n, _, _ in sl._flow(p):
        lane = lanes[n["layout"]["swimlaneUid"]]
        assert n["layout"]["x"] + sl.NODE_W <= lane["x"] + lane["width"]


def test_incremental_score_matches_a_full_recount_after_moves():
    p = _flicker_process()
    lo = sl._Layout(p)
    for uid, dx, dy in (("End1", sl.COL_X, 0), ("FinalNotice", 0, sl.ROW_Y), ("End1", -sl.COL_X, sl.ROW_Y)):
        lay = lo.node[uid]["layout"]
        lo.place(uid, lay["x"] + dx, lay["y"] + dy)
        assert lo.total == sl._Layout(p).total
    before = json.dumps(p, sort_keys=True)
    lo.undo(lo.place("End1", 0, 0))
    assert lo.total == sl._Layout(p).total and json.dumps(p, sort_keys=True) == before
