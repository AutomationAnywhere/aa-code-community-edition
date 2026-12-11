# AI Skill

**Job:** build the prompts a solution uses. An AI Skill is a saved prompt bound to a model connection. It writes,
classifies, summarizes or extracts; it does not decide what to do next (that is an AI Agent) and it is not run on its
own. A worker calls it, and the worker is a step of the Process.

## Where it fits

```
Process  ->  API Task (worker)  ->  AI Skill
```
* Build the skill, then the API Task that calls it (`make_skill_call_node`), then put that API Task in the Process
  (`scripts/build_flow.build_solution`). The worker turns the skill's answer into outputs the Process can decide on.
* A skill cannot be an agent's tool directly: wrap it in an API Task and give the agent that.
* Ask before building: what the answer must look like (keys, types, allowed values, one example), every input with an
  example, and which model connection this user may use. A missing output format is a question for a person, not a
  guess (`capabilities/requirements/ROLE.md`).

## How

`references/ai-skills.md` in this folder has the shape, the calls and what was learned:
* **Creating one**: `pick_model_connection` (a connection this user may use), then `create_ai_skill`. Never invent a
  connection name.
* **Writing the prompt**: instructions first, the data last, the exact output format stated with an example, and what
  to return when the input is empty or unusable.
* **Calling it from an API Task**: `make_skill_call_node`, built from the skill's saved variables. The node is a copy of
  the skill's interface, so rebuild it when the skill's variables change.
* **Editing an existing one**: `set_skill_prompt`, `set_skill_variable`; run `lint_skill_shape` on any skill you create
  or find (a skill can run and still refuse to open in the editor).
* **Testing**: run the API Task that calls it with realistic input and read the answer. Test the empty and the
  malformed input too. The editor's Test button, with the skill's sample value, is the other way.

Built with `scripts/aa_assets.py`. Field notes: `references/community-learnings.md` in this folder, when present.
