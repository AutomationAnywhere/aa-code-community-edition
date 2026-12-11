# Scheduling

Run a checked-in bot on a schedule, on a machine the user picks. Built on Control Room's published Automation Scheduler
API (`/v2/schedule/automations`). One Control Room schedule is one pattern at one time, so `scripts/schedules.py` turns a plain
description into every schedule it needs (`plan_schedules`), says each in words (`describe`) and builds the request
(`build_schedule_request`). Proven live: a one-time schedule fired on its minute on a Windows runner and completed.

## The guided flow

1. **Which bot?** The user names it. It must be CHECKED IN (a private copy cannot be scheduled). Never pick one for them.
2. **Where should it run?** A run needs an account AND a device. First `client.can_create_schedules()`: if False, say the user's role does not
   allow creating schedules and stop; None means it could not be read (carry on, the server decides). Then show `client.schedulable_targets()`:
   - **Eligible** means the account is enabled, holds a bot runner (`RUNTIME`) licence and has a default device. List those: user, machine,
     nickname, connected or not. Let the user choose; never choose for them, and never list the tenant-wide `/v2/devices/list` (every device in a
     shared tenant, most of them other people's).
   - **Not eligible** rows carry the reason in `note`. An account with no default device ("picked at run time") may still work through a device pool
     or a multi-user machine, but the device list does not show who else may use a machine, so say it is not confirmed and do not guess a machine.
   - A disconnected machine can still be scheduled, but the run fails if it is off at the time: say so.
   - `licenses` is None when the user list is hidden from this account; then the licence is unchecked, not assumed, and the note says so.
   - The user's own API user may not appear (a developer licence is not a bot runner licence); their machines are `client.my_devices(connected_only=False)`.
     Scheduling against them is not proven, so prove it with a one-time run first.
   - If `create_schedule` is refused, report the server's reason.
3. **When?** Take the description as the user says it, settle the time zone (ask, or offer the machine's) and call `plan_schedules`.
   It refuses an unclear description with the reason (missing time zone, bad time, two patterns at once).
4. **Say what will happen before creating anything recurring**: the bot, the machine, the run-as user and each schedule in words
   (`describe`). Wait for a yes.
5. **Create, then show the next run time** from `client.list_schedules()` (`zonedNextRunDateTime`).
6. **Prove a new kind of schedule** with a one-time run a few minutes ahead and watch the activity list before relying on a recurring one.

Pause with `client.set_schedules_active([...], False)`, remove with `delete_schedule`, change with `update_schedule`.
Not yet proven: schedules with bot inputs, device pools, and processes or agents.
