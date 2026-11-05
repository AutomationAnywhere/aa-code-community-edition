# Swim lanes in a Process

Lanes are optional. **Whenever you build a Process, ask the user once whether they want swim lanes** (one lane per
participant: a person or team, an AI Agent, an automation, any other). The one exception is a basic wrapper Process that only
exists to run an AI Agent: don't ask, build it without lanes. If they say yes, confirm the lane list, in order, top to bottom,
before building. There is no "orchestration" lane: the start, each decision and each End belong to a participant, not to the
process itself.

Pass the lanes to `process_builder.build`; the layout, the lane assignment and the check come with it:

```python
from scripts import process_builder as P
lanes  = ["Customer Service Team", "AI Agents", "Automations"]
assign = {"ProcessRequest": lanes[0], "Assess": lanes[1], "SendResponse": lanes[2]}   # step name (anchor) or uid -> lane title
proc = P.build(root, steps, lanes=lanes, assign=assign)
assert P.check(proc) == []        # also checks the lane structure
print(P.warnings(proc))           # layout findings, prefixed "Layout: ": tell the user, ask them to look at the canvas
```

`ProcessRequest` is the start step. List only the steps that change participant: every other node joins the lane of the node
before it, which puts an If with whoever produced the result it reads, a Go to and an End with the step before them, and an Else
with its If, unless the first step of a branch (Else, Elseif, a Split branch) is listed: then the branch start sits
beside that step, in its lane, as the editor's own file does. The start goes to the first lane unless listed. An unknown lane or step name raises `swimlanes.EditError`.

To put lanes on a Process you loaded (for example one you are changing, see `capabilities/process/ROLE.md`):

```python
from scripts import swimlanes as sl
sl.add_swimlanes(proc, lanes, assign)     # in place; re-running replaces the lanes and keeps their uids
sl.auto_layout(proc)                      # clears connections through nodes, see "Layout policy"
assert sl.check_swimlanes(proc) == []
```

Re-running replaces the lanes and keeps their uids, so a layout can be redone after the Process changes. Do the layout
last: rebuilding the Process with `build` without `lanes` loses it.

**A Split** lays its branches out one column right of the Split, each in the lane of its first step and on a row of its own
(below everything already in that lane from that column rightwards), and every branch leaves it sideways (`HANDLERIGHT` -> `HANDLELEFT`), so
the lines turn in the gap between the two columns, where no step sits. Branches fanning out of one Split may share that first
stretch; it is not reported. The join (`SplitMerge`) goes one column right of the widest branch, in the lane and row where the
last branch ends, and the steps after the join follow it. Only the last branch's line into the join is checked; the editor
draws the others.

**Connection overlaps.** `sl.check_edge_overlaps(proc)` (with or without lanes) works out each connection's route from the saved coordinates and the editor's usual elbow routing, and lists any that run through a node other than its two ends, two connections that run along the same stretch of line, and two that cross. The routing was checked against editor screenshots and uses both saved handles: sideways out and in turns at the middle x (in either direction), up or down out and in turns at the middle y, and one of each (right out, bottom in) is a single L-shaped turn. A node is about 135 by 100 canvas units (`NODE_W`, `NODE_H`, measured from the screenshot, so approximate). The common bad case: an If's then-branch placed to the right instead of below, which shares the If -> Else line and crosses the Else's own branch. `process_builder.warnings` reports them (prefixed `Layout: `) for a Process with lanes; `check` does not, because they are worked out from coordinates and must not mark a runnable Process as having errors. To fix a hit, move the node in the way, or the branch it sits in, to a clear row or column (for example an Else and its End into the Else If's row), save and check again. Tell the user it was worked out from coordinates and ask them to look at the canvas.

**Layout policy.** Aim for no crossings, but accept them when they cannot be avoided (swim lanes often force a few). `sl.check_layout(proc)` returns `{"errors", "warnings"}`. Errors: a connection runs through a node, or two connections run along the same line; fix these when you can. Warnings: connections cross, or a connection doubles back through one of its own nodes (out of the top handle into the left handle of a node straight above; the editor was seen redrawing such a line back and forth); these are reported and allowed. `sl.auto_layout(proc)` (`build` runs it when you pass `lanes`) moves nodes by whole columns and rows, inside their own lane and clear of other nodes, to clear errors and reduce warnings, and recomputes the handles of the moved node and the nodes after it. It never changes a node's lane and keeps nodes inside their lane's height and width. Tell the user which errors and warnings remain and ask them to look at the canvas.

## JSON shape (read from an editor-saved Process with three lanes)

* Top level: `swimlanes: [{uid, commandName: "Swimlane", packageName: "Swimlane", layout: {x: 10, y, height, width}, attributes: [{name: "title", value: {type: "STRING", string}}]}]`,
  `swimlaneStacking: "TOP_TO_BOTTOM"`, `orphans: []`, and `{name: "Swimlane", version: "1.0.6", settingsAttributes: []}` in `packages`.
* Lanes are contiguous: each lane's `y` is the previous lane's `y` plus its `height`. All lanes share one `x` and `width`
  (wider than the rightmost node). The first `y` is a free origin (the editor's file had -214).
* Every node, including Else, elseIf and End, carries `layout.swimlaneUid`. The Else and the If it belongs to may sit in
  different lanes (the editor's file puts an Else beside its first child).
* Node `x` is the horizontal position; node `y` is **relative to its lane's top**. Two nodes in a lane at the same x need
  different `y`. Rows were 200 apart, the first at 43.
* Edge handles come from where the next node sits, not just its lane. Same lane and same row: incoming `HANDLELEFT`,
  source `HANDLERIGHT`. Node below its predecessor (a lower lane, or lower in the same lane): incoming `HANDLETOP`,
  source `HANDLEBOTTOM`. Above it: incoming `HANDLEBOTTOM`, source `HANDLETOP`. A node's own `outgoingEdgeSelfHandle`
  (present on some) names the edge to the node after it.

What `swimlanes.py` does: an If's then-path starts one row below the If, an Else or elseIf sits one column to the right
on the If's row, and a node in a different lane than its predecessor starts at that lane's first free row. Lane height
and width grow to fit.

## Status

The JSON shape is confirmed from an editor-saved Process with three lanes (`tests/fixtures/process/process_with_swimlanes.json`),
and the helper's layout is tested offline against that file and against the builder's own Processes (If/Else, Split, Go to,
Forms, agent steps). A two-lane Process was laid out, saved, published and started on a Control Room, and opened in the
editor, which drew it correctly. A four-lane Process with an If and a four-branch Split (two branches in the Split's lane, one
in each of two other lanes, a join and a step after it, forms only) was built with `build(..., lanes=, assign=)`, saved, published
and run to SUCCESS on a Control Room (every branch ran), and the editor drew it as laid out: the fan-out turning in the gap
between columns, each branch start in its step's lane, the join after the widest branch, no red markers. Lanes do not change how
a Process runs. Not yet looked at: many parallel paths in one lane, and Splits nested in Splits. Tell the user the layout was
worked out from coordinates and ask them to look at the canvas.
