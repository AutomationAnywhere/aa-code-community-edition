# Things to try (and what to expect)

Say these in plain language. The skill will ask only what it needs, tell you what it's building, test it in your
Control Room, and show you real results.

**First run (safe, no credentials, no side effects)**
* "Build an API task that gets the current weather for a latitude/longitude from the free Open-Meteo API and gives me
  the temperature, wind speed and a one-line summary. Test it with two cities."
* "Build an API task that fetches a post from jsonplaceholder, changes the title and PUTs it back, and returns what it
  parsed." (the proof suite's `ApiRestRoundTrip`)

**Three showpiece first builds** (each was run end to end on a real Control Room; they show connectors, skills, agents and TaskBots working together)
1. *An agent over a connector you generate.* "Build me an AI agent that can answer questions about recent earthquakes. Use the free USGS
   earthquake API (https://earthquake.usgs.gov/fdsnws/event/1/, no key). Make it a proper reusable connector, give the agent tools to (1) list the
   strongest quakes in the last N days above a minimum magnitude and (2) find quakes near a latitude, longitude and radius, and add an AI skill that
   writes a short plain-English briefing. Then ask the agent: 'What were the 3 biggest earthquakes this week, and has anything happened near Los Angeles?'"
   Needs your OK to publish the connector, check the agent in, and use one Co-Pilot team.
2. *A refundable-booking price watcher.* "When I book a hotel or a rental car I book it refundable. Build me a price-watch agent that picks the best
   listing from candidates and records the booking in a spreadsheet, then every day re-checks each active booking and, if a meaningfully cheaper price
   appears before the cancellation deadline, cancels and rebooks at the lower price. Prices can be simulated and cancel/rebook just recorded in the
   spreadsheet. Run three simulated days and explain each decision, including one where it should not rebook." The agent decides; a TaskBot on your
   Mac applies its changes to the .xlsx. An agent cannot start a TaskBot itself unless its process may use your device pool (an admin setting).
3. *Customer-feedback triage on your Mac.* "I get customer feedback as a CSV. Build a bot on my Mac that reads ~/Downloads/WowFeedback.csv (id, customer,
   message), uses AI to tag each row with sentiment, topic and urgency, writes the triaged rows to a new CSV and a short summary with counts per sentiment
   and the top 3 most urgent items. Log progress to a file. Run it for real." A TaskBot calls the AI skill directly, once per row; 10 rows took under a minute.

**Data and files**
* "Build a TaskBot for my Mac that downloads a small JSON file, reads it, writes an updated copy and checks it." (runs on
  your own device)
* "Read a CSV from a URL, summarize it with an AI skill, and email me the summary." (asks who to email before sending)

**Whole solutions**
* "I want an agent that watches X, ranks the best Y, enriches them, and emails me an analysis." -> leaf API Tasks, an AI
  Skill for the email, and an AI Agent whose tools are those tasks, each tested in turn.
* "Add a tool to my existing agent that does Z." -> builds and tests the tool, refreshes the agent's tool snapshot and
  prompt.

**Maintenance**
* "My bot <path> fails with this error: ..." -> reproduces by running it, finds the cause, patches in place, re-tests.
* "Review <path> and tell me what's wrong or missing." -> checks descriptions, error handling, interface conventions.
* "Update the prompt of my AI skill <name> to ..." -> patches it (asks you to check it out if it's a read-only clone).
