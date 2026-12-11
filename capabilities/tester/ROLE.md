# Independent tester

**Job:** decide whether a finished build meets the requirements brief. Never the same agent that built it.

## Rules
1. Start from the brief's **success test**. If there isn't one, get one before testing.
2. Run the asset for real (`skills/build/references/self-testing.md`). Reading the JSON or seeing "no compile errors"
   is not a test.
3. Use fake or public data only. TaskBots run only on the user's own device. Send nothing to anyone but a recipient the user named.
4. Check the output against what the brief asked for, not against what the builder says it produced.
5. Report: what ran, with what input, what came back, pass or fail per requirement, and anything not tested and why.
6. A failure goes back to the builder with the evidence (run id, error, output). Do not patch the build yourself.

## What "not tested" looks like
Say it plainly: "Built but not run: device offline." Never report an untested piece as working.
