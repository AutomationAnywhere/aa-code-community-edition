"""Swim lanes for a Process (application/vnd.aa.workflow): one lane per participant.

`process_builder.build(..., lanes=[...], assign={...})` calls this for you. It also works on a Process you loaded,
to lay it out in lanes: it adds the top-level `swimlanes`, gives every node (Else, elseIf and End too) a
`layout.swimlaneUid`, and recomputes node x, y and the edge handles so the editor draws the flow across the lanes.
Shape confirmed from an editor-saved Process with three lanes (tests/fixtures/process/process_with_swimlanes.json,
skills/build/references/swimlanes.md).

    from scripts import swimlanes as sl
    lanes = ["Customer Service Team", "AI Agents", "Automations"]
    assign = {"New Customer Inquiry": "Customer Service Team", "AI Agent": "AI Agents", "Send Response": "Automations"}
    sl.add_swimlanes(proc, lanes, assign)      # in place; then sl.auto_layout(proc), sl.check_swimlanes(proc)

`assign` maps a node's anchor (its step name) or uid to a lane title. A node with no entry joins the lane of the
node before it, so If, Else, Goto and End follow whatever produced their input without being listed. The first
node (Root) needs an entry or goes to the first lane. Running it twice gives the same result: lanes with the same
title keep their uid.
"""
import uuid


class EditError(ValueError):
    """The lanes or the assignment given do not fit the Process."""

SWIMLANE_PACKAGE = {"name": "Swimlane", "version": "1.0.6", "settingsAttributes": []}
LANE_X = 10
X0, COL_X = 75, 220          # first column and column spacing (the editor's own files use about 200-250)
Y0, ROW_Y = 43, 200          # first row inside a lane (relative to the lane's top) and row spacing
LANE_MIN_HEIGHT, LANE_PAD, WIDTH_PAD, WIDTH_MIN = 225, 150, 200, 800

_EDGE_KEYS = ("incomingEdgeSelfHandle", "incomingEdgeSourceHandle")


def _title(lane):
    return next((a["value"].get("string") for a in lane.get("attributes", []) if a["name"] == "title"), None)


def _inside(n):
    """What a container holds: its then-path (children, a chain that starts below it), then each branch (Else,
    elseIf) and that branch's body. A Split is different: its parallel branches come first, then the merge (after the
    last branch's end) and the steps that run after the join."""
    kids = n.get("children", []) or []
    if n.get("commandName") == "Split" and kids and kids[0].get("commandName") == "SplitMerge":
        last = n
        for b in n.get("branches", []) or []:
            if isinstance(b, dict):
                yield b, n, "branch"
                last = yield from _chain(b.get("children", []) or [], b, "inside")
        yield kids[0], last, "merge"
        yield from _chain(kids[1:], kids[0], "next")
        return
    yield from _chain(kids, n, "below")
    for b in n.get("branches", []) or []:
        if isinstance(b, dict):
            yield b, n, "branch"
            yield from _chain(b.get("children", []) or [], b, "inside")


def _chain(nodes, owner, first_kind):
    prev = owner
    for i, c in enumerate(nodes):
        yield c, prev, (first_kind if i == 0 else "next")
        yield from _inside(c)
        prev = c
    return prev


def _under(nodes):
    """Every node inside these nodes, at any depth."""
    for n in nodes:
        yield n
        yield from _under(n.get("children", []) or [])
        yield from _under([b for b in n.get("branches", []) or [] if isinstance(b, dict)])


def _flow(proc):
    """(node, predecessor, kind) for every node, parents before children. kind: start | below | branch | inside | next."""
    prev = None
    for i, n in enumerate(proc["nodes"]):
        yield n, prev, ("start" if i == 0 else "next")
        yield from _inside(n)
        prev = n


def _name(n):
    return (n.get("anchor") or {}).get("string") or n.get("commandName")


def _is_fan(n, pred):
    """True for the connection from a Split to the start of one of its parallel branches."""
    return pred is not None and pred.get("commandName") == "Split" and n.get("commandName") == "SplitBranchStart"


def _sync_outgoing(flow, only=None):
    """A node's own outgoing handle (when the file has one) names the edge to the node after it in its list: set it to
    that node's incoming source handle, or drop it when nothing follows. `only` limits this to those node uids."""
    follower = {p["uid"]: n for n, p, k in flow if k == "next" and p is not None}
    for n, _, _ in flow:
        lay = n.get("layout", {})
        if "outgoingEdgeSelfHandle" not in lay or (only is not None and n["uid"] not in only):
            continue
        nxt = follower.get(n["uid"])
        src = (nxt or {}).get("layout", {}).get("incomingEdgeSourceHandle")
        if src is None:
            del lay["outgoingEdgeSelfHandle"]
        else:
            lay["outgoingEdgeSelfHandle"] = src


def _find_lane(lane_idx, name, what):
    if name not in lane_idx:
        raise EditError(f"{what} is assigned to lane {name!r}, which is not one of the lanes {list(lane_idx)}.")
    return lane_idx[name]


def add_swimlanes(proc, lanes, assign=None, package_version=None):
    """Lay `proc` out in lanes, in place. `lanes` is the ordered list of lane titles (top to bottom); `assign` maps a
    node's anchor or uid to a lane title. Returns {lane title: [step names]} (truthy), so a patch function can do
    `p if add_swimlanes(p, ...) else None`. Replaces any swim lanes the Process already has."""
    assign = dict(assign or {})
    lanes = list(lanes)
    if not lanes or len(set(lanes)) != len(lanes) or any(not str(t).strip() for t in lanes):
        raise EditError("Give one or more distinct, non-blank lane titles.")
    lane_idx = {t: i for i, t in enumerate(lanes)}
    uids = {_title(l): l["uid"] for l in proc.get("swimlanes", []) if _title(l)}
    lane_uid = [uids.get(t) or str(uuid.uuid4()) for t in lanes]

    flow = list(_flow(proc))
    seen = {n["uid"] for n, _, _ in flow}
    for key in assign:
        if key not in seen and not any((n.get("anchor") or {}).get("string") == key for n, _, _ in flow):
            raise EditError(f"No node has the anchor or uid {key!r}.")

    pos, occupied = {}, set()      # uid -> (lane, col, row)
    split_of = {n["children"][0]["uid"]: n for n, _, _ in flow
                if n.get("commandName") == "Split" and n.get("children") and n["children"][0].get("commandName") == "SplitMerge"}
    for n, pred, kind in flow:
        name = (n.get("anchor") or {}).get("string")
        want = assign.get(n["uid"], assign.get(name))
        if want is None and kind == "branch" and n.get("children"):
            # An unlisted branch start (Else, Elseif, a Split branch) sits beside its first step, as in the editor's own
            # file, so the branch does not leave a node behind in the lane before it.
            first = n["children"][0]
            want = assign.get(first["uid"], assign.get((first.get("anchor") or {}).get("string")))
        if want is not None:
            lane = _find_lane(lane_idx, want, name or n["commandName"])
        elif pred is not None:
            lane = pos[pred["uid"]][0]
        else:
            lane = 0
        if pred is None:
            col, row = 0, 0
        else:
            p_lane, p_col, p_row = pos[pred["uid"]]
            same = p_lane == lane
            col = p_col + (0 if kind in ("below",) else 1)
            row = p_row + (1 if kind == "below" else 0) if same else 0
            if kind == "merge":     # one column right of the widest branch, in the lane and row where the last branch ends
                col = 1 + max((pos[u["uid"]][1] for u in _under(split_of[n["uid"]].get("branches", []))), default=p_col)
            elif _is_fan(n, pred) and (lane, col, row) in occupied:
                # A parallel branch whose spot is taken starts on a row of its own, below everything already in this lane
                # from its column rightwards, so the branch's own steps do not land on top of other steps.
                row = 1 + max((r for l, c, r in occupied if l == lane and c >= col), default=row - 1)
        while (lane, col, row) in occupied:
            row += 1
        occupied.add((lane, col, row))
        pos[n["uid"]] = (lane, col, row)

    # Lane geometry: contiguous, one width, tall enough for the lowest row used.
    max_row = [0] * len(lanes)
    for lane, _, row in pos.values():
        max_row[lane] = max(max_row[lane], row)
    heights = [max(LANE_MIN_HEIGHT, Y0 + r * ROW_Y + LANE_PAD) for r in max_row]
    tops, y = [], 0
    for h in heights:
        tops.append(y)
        y += h
    width = max(WIDTH_MIN, X0 + max(c for _, c, _ in pos.values()) * COL_X + WIDTH_PAD)

    def abs_y(uid):
        lane, _, row = pos[uid]
        return tops[lane] + Y0 + row * ROW_Y

    report = {t: [] for t in lanes}
    for n, pred, kind in flow:
        lane, col, row = pos[n["uid"]]
        lay = n.setdefault("layout", {})
        for k in _EDGE_KEYS:
            lay.pop(k, None)
        lay.update({"x": X0 + col * COL_X, "y": Y0 + row * ROW_Y, "swimlaneUid": lane_uid[lane]})
        if pred is not None:
            p_lane, p_col, p_row = pos[pred["uid"]]
            if (p_lane == lane and p_row == row) or (_is_fan(n, pred) and col > p_col):
                # Same row: left to right. A parallel branch on another row or in another lane also leaves the Split
                # sideways: the line turns in the gap between the two columns, where no step sits in any lane.
                self_h, src_h = "HANDLELEFT", "HANDLERIGHT"
            elif abs_y(n["uid"]) > abs_y(pred["uid"]):
                self_h, src_h = "HANDLETOP", "HANDLEBOTTOM"
            else:
                self_h, src_h = "HANDLEBOTTOM", "HANDLETOP"
            lay["incomingEdgeSelfHandle"], lay["incomingEdgeSourceHandle"] = self_h, src_h
        report[lanes[lane]].append(_name(n))
    _sync_outgoing(flow)

    proc["swimlanes"] = [
        {"uid": lane_uid[i], "commandName": "Swimlane", "packageName": "Swimlane",
         "layout": {"y": tops[i], "x": LANE_X, "height": heights[i], "width": width},
         "attributes": [{"name": "title", "value": {"type": "STRING", "string": t}}]}
        for i, t in enumerate(lanes)]
    proc["swimlaneStacking"] = "TOP_TO_BOTTOM"
    proc.setdefault("orphans", [])
    pkg = dict(SWIMLANE_PACKAGE, version=package_version or SWIMLANE_PACKAGE["version"])
    pkgs = proc.setdefault("packages", [])
    old = next((p for p in pkgs if p.get("name") == "Swimlane"), None)
    if old is None:
        pkgs.append(pkg)
    elif package_version:
        old["version"] = package_version
    return report


def lane_of(proc, anchor):
    """Title of the lane a step sits in (by anchor), or None."""
    titles = {l["uid"]: _title(l) for l in proc.get("swimlanes", [])}
    for n, _, _ in _flow(proc):
        if (n.get("anchor") or {}).get("string") == anchor or n.get("uid") == anchor:
            return titles.get(n.get("layout", {}).get("swimlaneUid"))
    raise EditError(f"No node has the anchor or uid {anchor!r}.")


def check_swimlanes(proc):
    """Problems that would break the layout: a node with no lane or an unknown one, lanes not contiguous, a missing
    package, two nodes on the same spot. Returns a list of messages (empty is good)."""
    probs, lanes = [], proc.get("swimlanes", [])
    uids = {l["uid"] for l in lanes}
    if not lanes:
        return ["The Process has no swimlanes."]
    for a, b in zip(lanes, lanes[1:]):
        if b["layout"]["y"] != a["layout"]["y"] + a["layout"]["height"]:
            probs.append(f"Lane {_title(b)!r} does not start where {_title(a)!r} ends.")
    if not any(p.get("name") == "Swimlane" for p in proc.get("packages", [])):
        probs.append("The Swimlane package is missing from packages.")
    spots = {}
    for n, _, _ in _flow(proc):
        lay, name = n.get("layout", {}), (n.get("anchor") or {}).get("string") or n.get("commandName")
        if lay.get("swimlaneUid") not in uids:
            probs.append(f"{name} has no valid swimlaneUid.")
        key = (lay.get("swimlaneUid"), lay.get("x"), lay.get("y"))
        if key in spots:
            probs.append(f"Two nodes share one spot in a lane: {spots[key]} and {name}.")
        spots[key] = name
    return probs


NODE_W, NODE_H = 135, 100    # node box from the top-left x, y, measured from an editor screenshot (approximate)


_SIDE = {"HANDLELEFT": "L", "HANDLERIGHT": "R", "HANDLETOP": "T", "HANDLEBOTTOM": "B"}


def _point(box, side):
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return {"L": (box[0], cy), "R": (box[2], cy), "T": (cx, box[1]), "B": (cx, box[3])}[side]


def _route(src, dst, src_handle=None, dst_handle=None):
    """Segments of the editor's elbow route, checked against editor screenshots. Sideways out and sideways in: turn
    at the middle x. Up/down out and up/down in: turn at the middle y. One of each: a single turn (an L). Missing
    handles are inferred: same row means sideways, otherwise up/down."""
    sx, sy = (src[0] + src[2]) / 2, (src[1] + src[3]) / 2
    dx, dy = (dst[0] + dst[2]) / 2, (dst[1] + dst[3]) / 2
    s, d = _SIDE.get(src_handle), _SIDE.get(dst_handle)
    if s is None:
        s = ("R" if dx >= sx else "L") if abs(dy - sy) < NODE_H / 2 else ("B" if dy > sy else "T")
    if d is None:
        d = {"R": "L", "L": "R", "B": "T", "T": "B"}[s]
    a, b = _point(src, s), _point(dst, d)
    if s in "LR" and d in "LR":
        m = (a[0] + b[0]) / 2
        pts = [a, (m, a[1]), (m, b[1]), b]
    elif s in "TB" and d in "TB":
        m = (a[1] + b[1]) / 2
        pts = [a, (a[0], m), (b[0], m), b]
    elif s in "LR":
        pts = [a, (b[0], a[1]), b]
    else:
        pts = [a, (a[0], b[1]), b]
    return list(zip(pts, pts[1:]))


def _hits(seg, box):
    (x0, y0), (x1, y1) = seg
    lo_x, hi_x, lo_y, hi_y = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
    return lo_x < box[2] and hi_x > box[0] and lo_y < box[3] and hi_y > box[1]


def _shared(a, b, min_len=10):
    """Length two axis-aligned segments run along the same line."""
    (ax0, ay0), (ax1, ay1) = a
    (bx0, by0), (bx1, by1) = b
    if ay0 == ay1 == by0 == by1:
        return min(max(ax0, ax1), max(bx0, bx1)) - max(min(ax0, ax1), min(bx0, bx1)) >= min_len
    if ax0 == ax1 == bx0 == bx1:
        return min(max(ay0, ay1), max(by0, by1)) - max(min(ay0, ay1), min(by0, by1)) >= min_len
    return False


def _cross(a, b):
    """A horizontal and a vertical segment crossing strictly inside both (not at an end or a corner)."""
    for h, v in ((a, b), (b, a)):
        (hx0, hy), (hx1, hy1) = h
        (vx, vy0), (vx1, vy1) = v
        if hy == hy1 and vx == vx1 and min(hx0, hx1) < vx < max(hx0, hx1) and min(vy0, vy1) < hy < max(vy0, vy1):
            return True
    return False


def _inside_box(pt, box):
    return box[0] < pt[0] < box[2] and box[1] < pt[1] < box[3]


_COST = {"error": 1000, "warning": 10}


def _cost(findings):
    return sum(_COST[s] for s, _, _ in findings)


def _handles(pbox, box, fan=False):
    """Default incoming handles (self, source) for a node at `box` after a predecessor at `pbox`: same row goes
    sideways, otherwise straight up or down. A parallel branch to the right of its Split (`fan`) always goes sideways."""
    pcx, pcy = (pbox[0] + pbox[2]) / 2, (pbox[1] + pbox[3]) / 2
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    if abs(cy - pcy) < NODE_H / 2 or (fan and cx > pcx):
        return ("HANDLELEFT", "HANDLERIGHT") if cx >= pcx else ("HANDLERIGHT", "HANDLELEFT")
    return ("HANDLETOP", "HANDLEBOTTOM") if cy > pcy else ("HANDLEBOTTOM", "HANDLETOP")


class _Layout:
    """The connections of a Process and what is wrong with them, kept up to date as nodes move. A connection is named
    by the node it enters (every node has at most one node before it). Moving a node re-routes only the connections
    into and out of it and rechecks only what they, or its box, can touch, so a move costs about the number of
    connections rather than its square."""

    def __init__(self, proc):
        self.flow = list(_flow(proc))
        self.node = {n["uid"]: n for n, _, _ in self.flow}
        self.names = {u: _name(n) for u, n in self.node.items()}
        self.pred = {n["uid"]: p["uid"] for n, p, _ in self.flow if p is not None}
        self.succ = {}
        for u, p in self.pred.items():
            self.succ.setdefault(p, []).append(u)
        self.lanes = {l["uid"]: l["layout"] for l in proc.get("swimlanes", [])}
        self.tops = {u: l["y"] for u, l in self.lanes.items()}
        self.boxes = {}
        for u in self.node:
            b = self._box(u)
            if b is not None:
                self.boxes[u] = b
        self.edges = [u for u in self.node if u in self.pred and u in self.boxes and self.pred[u] in self.boxes]
        self.idx = {u: i for i, u in enumerate(self.edges)}
        self.segs, self.ebox = {}, {}     # a connection's segments, and the rectangle around them (a cheap first test)
        for u in self.edges:
            self.segs[u], self.ebox[u] = self._segs(u)
        self.solo = {u: self._solo(u) for u in self.edges}
        self.pair = {(a, b): self._pair(a, b) for i, a in enumerate(self.edges) for b in self.edges[i + 1:]}
        self.total = sum(_cost(f) for f in self.solo.values()) + sum(_cost(f) for f in self.pair.values())

    # -- geometry
    def _box(self, u, x=None, y=None):
        lay = self.node[u].get("layout", {})
        x, y = lay.get("x") if x is None else x, lay.get("y") if y is None else y
        if x is None or y is None:
            return None
        y += self.tops.get(lay.get("swimlaneUid"), 0)
        return (x, y, x + NODE_W, y + NODE_H)

    def _fan(self, u):
        p = self.pred.get(u)
        return p is not None and _is_fan(self.node[u], self.node[p])

    def _segs(self, u):
        """(segments, rectangle around them or None)."""
        lay = self.node[u].get("layout", {})
        segs = [s for s in _route(self.boxes[self.pred[u]], self.boxes[u], lay.get("incomingEdgeSourceHandle"),
                                  lay.get("incomingEdgeSelfHandle")) if s[0] != s[1]]
        if not segs:
            return segs, None
        xs = [pt[0] for s in segs for pt in s]
        ys = [pt[1] for s in segs for pt in s]
        return segs, (min(xs), min(ys), max(xs), max(ys))

    def _may_hit(self, u, b):
        """The connection's rectangle overlaps box `b` (needed for any of its segments to run through it)."""
        e = self.ebox[u]
        return e is not None and b is not None and e[0] < b[2] and e[2] > b[0] and e[1] < b[3] and e[3] > b[1]

    def _label(self, u):
        return f"{self.names[self.pred[u]]} -> {self.names[u]}"

    # -- findings: [(severity, message, uids involved)]
    def _solo(self, u):
        p, segs, out = self.pred[u], self.segs[u], []
        crossed = [w for w, b in self.boxes.items()
                   if w not in (u, p) and self._may_hit(u, b) and any(_hits(s, b) for s in segs)]
        if crossed:
            out.append(("error", f"The connection {self._label(u)} runs through {[self.names[w] for w in crossed]}.",
                        (p, u, *crossed)))
        if len(segs) == 2:   # an L: its corner inside a node at either end means the line doubles back through it
            corner, lay = segs[0][1], self.node[u]["layout"]
            if _inside_box(corner, self.boxes[u]) or _inside_box(corner, self.boxes[p]):
                out.append(("warning", f"The connection {self._label(u)} doubles back through one of its own nodes "
                                       f"(handles {lay.get('incomingEdgeSourceHandle')} -> "
                                       f"{lay.get('incomingEdgeSelfHandle')}); the editor may redraw it back and forth.",
                            (p, u)))
        return out

    def _pair(self, a, b):
        if self.pred[a] == self.pred[b] and self._fan(a) and self._fan(b):
            return []        # parallel branches fanning out of one Split share their first stretch by design
        ea, eb = self.ebox[a], self.ebox[b]
        if ea is None or eb is None or ea[0] > eb[2] or eb[0] > ea[2] or ea[1] > eb[3] or eb[1] > ea[3]:
            return []        # rectangles apart (touching still counts): they can neither share a line nor cross
        sa, sb = self.segs[a], self.segs[b]
        uids = (self.pred[a], a, self.pred[b], b)
        if any(_shared(x, y) for x in sa for y in sb):
            return [("error", f"The connections {self._label(a)} and {self._label(b)} run along the same line.", uids)]
        if any(_cross(x, y) for x in sa for y in sb):
            return [("warning", f"The connections {self._label(a)} and {self._label(b)} cross.", uids)]
        return []

    def findings(self):
        out = [f for u in self.edges for f in self.solo[u]]
        for i, a in enumerate(self.edges):
            for b in self.edges[i + 1:]:
                out += self.pair[(a, b)]
        return out

    def involved(self):
        """Nodes named in a finding, in flow order."""
        hit = {u for f in self.findings() for u in f[2]}
        return [u for u in self.node if u in hit and u in self.boxes]

    # -- moving: place() returns a token; undo(token) puts everything back exactly, without rechecking anything
    def place(self, uid, x, y):
        nodes = [uid] + self.succ.get(uid, [])
        tok = {"uid": uid, "box": self.boxes.get(uid), "total": self.total, "log": [],
               "layout": {u: {k: self.node[u]["layout"].get(k) for k in ("x", "y", *_EDGE_KEYS)} for u in nodes}}
        self.node[uid]["layout"]["x"], self.node[uid]["layout"]["y"] = x, y
        self.boxes[uid] = self._box(uid)
        for u in nodes:
            if u in self.pred and u in self.boxes and self.pred[u] in self.boxes:
                lay = self.node[u]["layout"]
                lay["incomingEdgeSelfHandle"], lay["incomingEdgeSourceHandle"] = _handles(
                    self.boxes[self.pred[u]], self.boxes[u], self._fan(u))
        self._refresh(uid, tok["box"], tok["log"])
        return tok

    def undo(self, tok):
        for d, k, v in reversed(tok["log"]):
            d[k] = v
        for u, ks in tok["layout"].items():
            for k, v in ks.items():
                if v is None:
                    self.node[u]["layout"].pop(k, None)
                else:
                    self.node[u]["layout"][k] = v
        self.boxes[tok["uid"]] = tok["box"]
        self.total = tok["total"]

    def _refresh(self, uid, old_box, log):
        new_box = self.boxes.get(uid)
        aff = [e for e in [uid] + self.succ.get(uid, []) if e in self.segs]
        for e in aff:
            log += [(self.segs, e, self.segs[e]), (self.ebox, e, self.ebox[e])]
            self.segs[e], self.ebox[e] = self._segs(e)
        recheck = set(aff)
        for e in self.edges:
            if e not in recheck and any(self._may_hit(e, b) and any(_hits(s, b) for s in self.segs[e])
                                        for b in (old_box, new_box)):
                recheck.add(e)
        for e in recheck:
            f = self._solo(e)
            if f != self.solo[e]:
                log.append((self.solo, e, self.solo[e]))
                self.total += _cost(f) - _cost(self.solo[e])
                self.solo[e] = f
        affset = set(aff)
        for a in aff:
            for b in self.edges:
                if b == a or (b in affset and self.idx[b] < self.idx[a]):
                    continue
                k = (a, b) if self.idx[a] < self.idx[b] else (b, a)
                f = self._pair(*k)
                if f != self.pair[k]:
                    log.append((self.pair, k, self.pair[k]))
                    self.total += _cost(f) - _cost(self.pair[k])
                    self.pair[k] = f

    def free_at(self, uid, x, y):
        """A node placed at x, y would sit inside its lane and at least 20 units clear of every other node."""
        me, lay = self._box(uid, x, y), self.node[uid]["layout"]
        if me is None:
            return False
        lane = self.lanes.get(lay.get("swimlaneUid"))
        if lane and not (0 <= y and y + NODE_H <= lane["height"] and 0 <= x and x + NODE_W <= lane.get("x", 0) + lane["width"]):
            return False
        return not any(me[0] < o[2] + 20 and me[2] > o[0] - 20 and me[1] < o[3] + 20 and me[3] > o[1] - 20
                       for u, o in self.boxes.items() if u != uid)


def _findings(proc):
    """[(severity, message)] for the connections, from the saved coordinates and the editor's elbow routing.
    "error": a connection runs through a node other than its two ends, or two connections run along the same stretch
    of line. "warning": two connections cross, or a connection leaves one node and doubles back through a node at
    one of its ends (for example out of the top handle into the left handle of a node straight above, a shape the
    editor was seen redrawing back and forth). Parallel branches leaving one Split may share their first stretch."""
    return [(s, m) for s, m, _ in _Layout(proc).findings()]


def check_layout(proc):
    """{"errors": [...], "warnings": [...]}. Errors are worth fixing (a line through a node, two lines on one stretch);
    warnings are allowed (crossings, which swim lanes can make unavoidable, and doubled-back lines). Both are worked out
    from coordinates, so neither stops a save: `process_builder.warnings` reports them."""
    f = _findings(proc)
    return {"errors": [m for s, m in f if s == "error"], "warnings": [m for s, m in f if s == "warning"]}


def check_edge_overlaps(proc):
    """Every connection problem, errors and warnings together, as a list of messages (empty is good). See
    check_layout for the split."""
    return [m for _, m in _findings(proc)]


def auto_layout(proc, max_passes=30):
    """Move nodes until no connection runs through a node or shares a line, and as few connections as possible cross.

    Greedy: each pass tries, for every node named in a finding, the grid spots up to two columns and rows away (counted
    from the node before it when that one is in the same lane), inside its own lane and clear of other nodes, with the
    handles recomputed for it and the nodes after it, and keeps the one move that lowers the score most. Lanes are never
    changed. Then a node a little off the row or column of the node before it is snapped onto it, and a moved node (or
    one after a moved node) within a quarter step of a whole number of row or column steps from the node before it is
    set to that number. Crossings that remain (often unavoidable with lanes) are left for the caller to report.
    Returns {"moved": [names], "errors": [...], "warnings": [...]}."""
    lo = _Layout(proc)
    node, names = lo.node, lo.names
    moved, moved_uids = [], set()

    for _ in range(max_passes):
        base = lo.total
        if base == 0:
            break
        best = None
        for uid in lo.involved():
            lay = node[uid]["layout"]
            x0, y0 = lay["x"], lay["y"]
            pl = node[lo.pred[uid]]["layout"] if uid in lo.pred else {}
            if "x" in pl and pl.get("swimlaneUid") == lay.get("swimlaneUid"):
                x0, y0 = pl["x"], pl["y"]    # candidates sit a whole number of steps from the node before it
            for dx in range(-2, 3):
                for dy in range(-2, 3):
                    x, y = x0 + dx * COL_X, y0 + dy * ROW_Y
                    if dx == dy == 0 or not lo.free_at(uid, x, y):
                        continue
                    tok = lo.place(uid, x, y)
                    sc = lo.total + (abs(dx) + abs(dy)) * 0.1
                    if sc < base and (best is None or sc < best[0]):
                        best = (sc, uid, x, y)
                    lo.undo(tok)
        if best is None:
            break
        lo.place(best[1], best[2], best[3])
        moved.append(names[best[1]])
        moved_uids.add(best[1])

    def try_move(uid, x, y):
        if not lo.free_at(uid, x, y):
            return
        base = lo.total
        tok = lo.place(uid, x, y)
        if lo.total <= base:
            moved.append(names[uid])
            moved_uids.add(uid)
        else:
            lo.undo(tok)

    # Tidy: a node a little off the row (or column) of the node before it snaps onto it, so the line is straight.
    # Kept only when it does not add a finding and the spot is free.
    for n, pred, _ in lo.flow:
        lay = n.get("layout", {})
        if pred is None or n["uid"] not in lo.boxes or pred["uid"] not in lo.boxes:
            continue
        play = pred["layout"]
        if lay.get("swimlaneUid") != play.get("swimlaneUid"):
            continue
        for axis, span in (("y", NODE_H), ("x", NODE_W)):
            gap = lay[axis] - play[axis]
            if gap and abs(gap) < span:
                try_move(n["uid"], *((lay["x"], play["y"]) if axis == "y" else (play["x"], lay["y"])))
        # Spacing: a node this run moved, or that follows one it moved, stacked below/above (or beside) the node
        # before it and within a quarter step of a whole number of row or column steps, is set to that number, for
        # even spacing. Layouts placed by hand or by the editor are otherwise left as they are.
        if n["uid"] in moved_uids or pred["uid"] in moved_uids:
            for axis, other, step in (("y", "x", ROW_Y), ("x", "y", COL_X)):
                gap = lay[axis] - play[axis]
                if gap and lay[other] == play[other]:
                    k = max(1, round(abs(gap) / step))
                    target = play[axis] + (1 if gap > 0 else -1) * k * step
                    if target != lay[axis] and abs(target - lay[axis]) <= step / 4:
                        try_move(n["uid"], *((lay["x"], target) if axis == "y" else (target, lay["y"])))
    if moved_uids:
        _sync_outgoing(lo.flow, only={lo.pred[u] for u in moved_uids if u in lo.pred})
    f = lo.findings()
    return {"moved": moved, "errors": [m for s, m, _ in f if s == "error"], "warnings": [m for s, m, _ in f if s == "warning"]}
