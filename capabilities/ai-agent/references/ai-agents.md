# AI Agents (`application/vnd.aa.aiagent`): structure, tools, prompt

An AI Agent is an LLM that decides which of its **tools** (API Tasks, TaskBots/UI Agents, a human-in-the-loop
tool) to call and in what order, following a step-by-step system prompt. Not a node graph; `compile_bot` does
not apply. Helpers: `scripts/aa_assets.py` (`make_agent_tool_node`, `upsert_agent_tool`, `remove_agent_tool`,
`agent_tool_names`, `agent_prompt_mentions`, `set_agent_prompt_text`). Real shape pinned by
`tests/fixtures/ai_assets/ExampleAgent.aiagent.json`. `AAClient` target: `"ai_agent"`.

## Shape

```
{properties, variables, prompts, tools, modelConnection, packages}
properties[0]  = USER_GOAL (what the agent is for; shown in the editor)
variables      = the agent's own inputs [{name, description, input:true, inputRequired:true, type}]
prompts        = [ SYSTEM_PROMPT ROLE (one sentence persona),
                   SYSTEM_PROMPT GOAL (what to accomplish),
                   SYSTEM_PROMPT (the long one: "# Assumptions / # Process / # Guidelines") ]
tools          = [ USER_TOOL ... , HITL_TOOL, SYSTEM_TOOL End(SUCCESS), End(ERROR), End(CANCELLED), INIT_TOOL Root ]
modelConnection= {name:"AIAE - Agents", vendor, modelName, ...}   # copy from an existing agent
packages       = [{name:"GenAIPrompt", version:"*"}]
```

Only `CHECKED_OUT` agents are editable through the API (same `CLONED` rule as skills -- see `capabilities/ai-skill/references/ai-skills.md`).

## Creating a new agent

```python
from scripts.aa_assets import pick_model_connection, make_agent_tool_node, new_ai_agent
conn = pick_model_connection(client, "AIAE - Agents")        # a connection THIS user may use (see capabilities/ai-skill/references/ai-skills.md); prefer one named for agents
tool = make_agent_tool_node(client.get_bot_content(tool_id)["variables"], r"Automation Anywhere\Bots\X\TriageRequest",
                            "Triages ONE request ... when to call it, what it returns.", "Triaging a customer request")
agent = new_ai_agent(goal, role, goal_statement, PROCESS_PROMPT, [{"name": "customer_message", "description": "..."}], conn, [tool],
                     outputs=[{"name": "sAssessment", "description": "..."}])   # outputs only when a Process step will read the result
file_id = client.create_bot("RequestTriageAgent", "<what it does, <=255 chars>", folder_id, target="ai_agent")
client.save_bot_content(file_id, agent, target="ai_agent")
```

`new_ai_agent` starts from the structure of a real agent (human-in-the-loop, End and Root system tools included), so only the goal,
prompts, inputs, connection and user tools change. Build and self-test the tools first; the agent is last.

**A new agent run on its own was not runnable until it was checked in. A private agent used as a step of a private Process did run without a check-in (2026-11-01, `process_builder.agent_step`): publish the Process with `publish_private_process` and run it.** The auto-created process (`processType AGENT`) that
`POST /aari/v2/requests/create` needs exists only for agents in the PUBLIC workspace; a private working copy has none (`Cannot find valid Process from path`).
Checking in publishes the files to the public workspace (visible to everyone who can open that folder), so **ask the user first**. Then, all confirmed live:
1. Check in the tools first, the agent last: `client.check_in([id, ...], "comment")` (the editor's own call, `PUT /v3/repository/checkin`; it waits for the public copies and returns `{private id: public id}`). The private file becomes a read-only `CLONED` copy and the
   public copy gets a NEW file id; to change it later, check it out in the editor.
2. `client.find_process("AgentName")` gives the wrapper id. A request must name a Co-Pilot team the wrapper belongs to (without one: `Team id: does not have a team admin`).
   Use a team the user names, or, with their OK, `client.ensure_team("Claude Test Team", user_id)` (private, the user as only admin) and `client.attach_process_to_team(process_id, team_id)`.
   An agent that is a step inside a **checked-in** Process is a separate wrapper (`processType AGENT`) and needs its own `attach_process_to_team`, or the step fails with `Team id:  does not have a team admin` while the request still ends `SUCCESS`. A **private** agent in a **private** Process needs none of this: name the team in the step (`process_builder.agent_step(..., assign_to={"team": ["Name"]})`) and run it (see `capabilities/process/ROLE.md`).
3. `client.run_process(process_id, {"input_name": {"type": "STRING", "string": "..."}}, team_id=team_id)` starts it, waits, and returns the request with every planner turn and tool call in `steps`.

**An AI Skill cannot be an agent tool directly.** A skill listed as a tool is called like an API Task and returns an empty result (the model then reports "an empty JSON object"). Give the agent an
API Task that calls the skill (`make_skill_call_node`, as in "Calling a skill from an API Task") and make that API Task the tool.

## A tool is a snapshot -- and the snapshot is all the LLM sees

A `USER_TOOL` node (`packageName AgentWorkflow`, `commandName "Api"` for an API Task, `"Bot"` for a
TaskBot/UI Agent) references the bot by `repository:///...` path (no version, so the run uses the current file)
but **stores its own copy of the bot's interface and descriptions**:

```
attributes[automation].automation = {
  variables:        [{name, description, type, input|output, defaultValue}],   # the interface the LLM sees
  inputVariables:   [{key, value:{type:"STRING", string:<input description>}}],
  outputAnnotations:[{key, value:{type:"STRING", string:<output description>}}],  # always typed STRING
  annotation:       {string: <tool description -- what the LLM reads to decide WHEN to call it>},
  file:             {string: "repository:///Automation%20Anywhere/Bots/.../ToolName"} }
+ taskName (short present-tense phrase shown in the run log), hideTask,
+ for a TaskBot: executionMode "REMOTE", queueTimeoutHours "24", queueTimeoutMinutes "0"
```

Consequences, all hit for real:
* **Editing a bot's variables or descriptions does not update the agent.** The agent keeps the old text
  until the tool is re-snapshotted. A stale tool description (it said a bot had "no inputs" long after it
  gained two) misleads the agent. The description is also stored twice per variable (`variables[]` and
  `inputVariables`/`outputAnnotations`) and the copies can drift apart -- regenerate, don't hand-edit one.
* **The bot-level repository description** (`/v2/repository/files/{id}` `description`, <=255 chars) is set with
  `client.update_file_info(id, description=...)`. What the agent reads is the snapshot `annotation`, a separate field
  set through the agent's content: fix `annotation` in the agent JSON for what the agent sees, and the repository
  description for what people see in Control Room.
* The placeholder `taskName` ("State the goal of this tool call...") makes every call log identically; set a
  real one.

### Adding / refreshing a tool

```python
agent = client.get_bot_content(agent_id)                       # must be CHECKED_OUT
bot   = client.get_bot_content(tool_bot_id)                    # fetch the interface fresh
# an agent's tools live in <project>\Tools, and the skills they call in <project>\Tools\AI Skills (see `skills/build/references/project-layout.md`)
node  = make_agent_tool_node(bot["variables"], r"Automation Anywhere\Bots\Claude\Vin Agent\Tools\VinDecoder",
            description="Decodes each Vehicle VIN in a deals JSON array ... Run before DraftAndSendDealEmail.",
            task_name="Decoding the VINs")
upsert_agent_tool(agent, node)                                 # "added" (after the last user tool) or "replaced"
set_agent_prompt_text(agent, NEW_PROMPT)                       # name the tool in the Process; see below
client.save_bot_content(agent_id, agent, target="ai_agent")
```

`make_agent_tool_node` refuses a bot whose input/output variables lack descriptions. Adding the tool is only
half the job -- the **system prompt's Process must name it** (`agent_prompt_mentions(agent)` flags tools the
prompt never references).

## Writing the agent's system prompt

Structure: `# Assumptions`, `# Process` (numbered), `# Guidelines`. Refer to tools as `[ToolName]`.

* **Spell out every data handoff.** "Run [VinDecoder] with sTopDealsJson_output as sDealsJson, unchanged. If
  bSuccess, use sEnrichedDealsJson from here on; otherwise keep sTopDealsJson_output. Pass that to
  [DraftAndSendDealEmail]." A vague "pass the final JSON" is how a step gets skipped.
* **Say what to check after each tool**: `bSuccess` first, then whether `sErrorMessage` is non-empty on success
  (a warning), then counts (`nListingsUpserted` 0 is "worked but found nothing", not failure). Tell the agent
  not to read a failed or empty source as "no results exist".
* **Define fallbacks and stop conditions** (all sources failed -> stop and explain; enrichment failed -> continue
  with the un-enriched data; email failed -> return the shortlist).
* **Do not promise what the tools cannot deliver.** Real mismatches found: a "200 mile radius" no source honored;
  "drafted" when the tool sends; steps that ask the agent to write offer ranges although the email tool only
  takes a deals array. Every instruction in the prompt must map to a tool input or the agent's final reply.
* **End with a run summary** step: what succeeded/failed, counts, top picks, whether the email was sent.
* No dollar signs in the prompt text.

## Designing tools for an agent

* **Pass identifiers, not payloads.** An agent that has to carry 150+ listing objects from a fetch tool into a
  save tool chokes. Make the fetch tool save its own results (call the upsert as a sub-task) and return counts;
  downstream tools read from the database by key (the user's email). See `solution-design.md`.
* **Expose standardized values as outputs** rather than expecting the agent to invent them (a `sSource` output
  that maps straight to the next tool's `sSource` input).
* **Drop inputs the agent cannot know** (a search-radius parameter nothing used) and hard-set parameters that
  never vary (eBay `nMaxPages` = 5) -- every parameter is a chance for the agent to guess wrong.
* **Every tool returns `bSuccess` and `sErrorMessage`** (plus counts). A tool with no outputs can't tell the
  agent whether it worked.
* Describe each tool by WHEN to use it and how it connects to the others ("Run before DraftAndSendDealEmail",
  "Pass THIS to ... as sDealsJson").
* TaskBots/UI Agents run on a device (`executionMode REMOTE`) and cannot be called from an API Task or run
  headlessly; an API Task cannot call a TaskBot either. Keep their interface identical to the API tools so the
  agent treats them the same.


## An agent and a Rich text editor field

An agent cannot set a Rich text editor field on a Form tool, so an agent that writes an HTML screen cannot hand it to a person through its own Form tool. Two routes:
* **A later Form step in a Process (works natively here):** make the HTML an agent output variable (`sHtml`) and map it to the Form's rich text element in the Process (`ref("Agent", "sHtml")` into `form_step` inputs). Put the clean-up in the output's description: "HTML fragment for the results form. HTML only: strip any leading text before the HTML code, such as ```html, and any trailing ```. Inline styles, no scripts."
* **A Form that is one of the agent's tools:** a hidden TextArea that the agent fills, plus a form rule that copies it into the rich text field (`IS_NOT_EMPTY` on the TextArea, then `SET_VALUE` on the rich text field), confirmed in a run by the hybrid plugin with the rich text field's `readOnly` false. CE does not build form rules yet (`forms.py` writes none), so this route needs the Form designer. A read-only field is what the tabs, sections and decision handlers need, so check which one you want before choosing.
* A Form tool's snapshot keeps each field's label and does not refresh when the form changes (a relabelled rich text field still read "Rich Text Editor" in the agent): rebuild the tool from the current form after editing it.

## Invoking and observing an agent from outside (confirmed live)

An agent is **not** deployable through `/v4/automations/deploy` (fails on `agent_activity_uuid`). Start it with the
AARI Process API instead -- `POST /aari/v2/requests/create` against the agent's auto-created process, with
`inputs` keyed by the agent's input variable names and an optional `callbackInfo` -- and read the full tool-call
trace plus the agent's final summary with `GET /aari/v2/requests/ref/{ref}`. Full details, the HITL behavior
(a request waits at `OPENED` for a person), and the input-validation advice are in
`control-room-api.md` -> "Running an AI Agent from outside Control Room".

**Large tool outputs do not pass between tools.** An agent could not relay a ~50,000-character tool output into another tool's
arguments ("Failed to process tool arguments"; 520 characters worked; GPT-4.1, verified 2026-11-04). The agent step ended `ERROR` while
the Process request still ended `SUCCESS`, so read the agent step's `executionStatus`. Design the consuming tool to fetch the data itself
(by id, path or query) instead of receiving it.

**Agent and tool variables may share names.** An agent input `sText` and output `sReply`, the same names as its API Task tool's, worked
(three variants, GPT-4.1, 2026-11-05), so no renaming is needed. A tool run inside an agent carries the agent's own request ref, not the
Process request's, so `client.step_outputs(process_ref, tool_id)` does not find it; list the tool's runs with `POST /v3/activity/list`
filtered on its `fileId`.

Design consequences: (1) validate/normalize every input *before* creating the request, because an agent with HITL
enabled turns missing data into an open human task that nothing can cancel by API; (2) the agent's tool snapshots
(the `tools[].node...automation` entries) are what the model reads, so after changing a tool's interface re-patch
them in the agent file; (3) tools are referenced by repository path, so file-id changes on check-in/out don't
break the agent.
