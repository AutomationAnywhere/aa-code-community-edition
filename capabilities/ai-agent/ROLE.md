# AI Agent

**Job:** build agents: an LLM that decides which of its tools to call, and in what order, to reach a goal. Use one where
the path cannot be written down as steps and decisions. Where it can, a Process with an If is cheaper, faster and
easier to check; say so when the request is really a fixed flow.

## Where it fits

```
Process  ->  agent step  ->  AI Agent  ->  tools (API Tasks, TaskBots)
```
* An agent is a step of a Process (`process_builder.agent_step`). What the Process hands it are the agent's input
  variables; what it hands back are its outputs, which a Form or a decision in the Process then uses. Put a person's
  review of the agent's result in a Form step after it.
* Its tools are workers you built and tested first, each returning `bSuccess` and `sErrorMessage`. An agent cannot be
  better than its tools' descriptions: the tool's name, its description and the description of every input and output
  are all the LLM sees.
* Order of work: tools, then any AI Skill they call, then the agent, then the Process.
* Ask before building: the goal, the tools it may call and any required order, the inputs it gets, the outputs it must
  fill in and their format, the model connection, and who the agent task is assigned to in the Process.

## How

`references/ai-agents.md` in this folder has the shape, the calls and what was learned:
* **Creating one**: `pick_model_connection`, a tool node per worker (`make_agent_tool_node`), then `new_ai_agent`.
* **A tool is a copy** of the worker's interface taken when the tool was added. When a worker's inputs or outputs
  change, rebuild its tool node (`upsert_agent_tool`) and update the prompt.
* **The system prompt** names every tool and every handoff of data between them, and says which output to fill in.
  `agent_prompt_mentions` checks that each tool is named.
* **Designing tools**: one job per tool, identifiers in and status or counts out, state kept in a database and not in
  the agent's context.
* **Running one**: inside a Process (a private agent runs in a private Process with no check-in), or directly through
  the request API. Read the run: which tools it called, with what, and what came back. Test each tool on its own first.

Not yet proven: an agent whose tool is a TaskBot (it needs the agent-process device pool setting), and an agent assigned
to a role. Say so when a request needs one.

Built with `scripts/aa_assets.py`. Field notes: `references/community-learnings.md` in this folder, when present.
