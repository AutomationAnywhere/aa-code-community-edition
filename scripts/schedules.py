"""Schedules for TaskBots, API Tasks, Processes and Agents (Control Room's Automation Scheduler API, /v2/schedule/automations).

A Control Room schedule is one pattern at one time. An odd request -- weekdays at 08:00 and 16:00, the first and third Monday, the 1st and 15th
of two months -- is therefore several schedules; `plan_schedules` turns one plain description into all of them, and `build_schedule_request`
pairs each with the deployment (which bot, run as whom, on which device).

    spec = {"timezone": "America/Chicago", "start_date": "2026-11-02",
            "weekly": {"days": ["MON", "WED"], "times": ["08:00", "16:00"]}}
"""
from __future__ import annotations
import re

DAYS = ("SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT")
MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
WEEKS = ("FIRST", "SECOND", "THIRD", "FOURTH", "LAST")
_KINDS = ("at", "daily", "weekly", "monthly_dates", "monthly_weekdays")
_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _times(block: dict, kind: str) -> list:
    times = block.get("times") or []
    if not times:
        raise ValueError(f"{kind}: give at least one time, as HH:MM (24 hour)")
    for t in times:
        if not _TIME.match(str(t)):
            raise ValueError(f"{kind}: time {t!r} must be HH:MM (24 hour), e.g. 08:00 or 16:30")
    return list(times)


def _pick(values, allowed, what):
    values = list(values or [])
    bad = [v for v in values if v not in allowed]
    if bad or not values:
        raise ValueError(f"unknown {what} {bad or values!r}; use {', '.join(allowed)}")
    return values


def plan_schedules(spec: dict) -> list:
    """One description -> the list of Control Room `schedule` blocks it needs (one per time / week / date). Raises ValueError, saying why, when
    the description is unclear. Exactly one of: at, daily, weekly, monthly_dates, monthly_weekdays. Optional: start_date, end_date, repeat."""
    tz = spec.get("timezone")
    if not tz:
        raise ValueError("timezone is required (e.g. America/Chicago): a schedule means nothing without one")
    kinds = [k for k in _KINDS if spec.get(k)]
    if not kinds:
        raise ValueError("say when: one of " + ", ".join(_KINDS))
    if len(kinds) > 1:
        raise ValueError(f"give only one of {', '.join(_KINDS)} (got {', '.join(kinds)}); make a second plan for the second pattern")
    kind = kinds[0]
    base = {"timeZone": tz, "repeatEnabled": False}
    for key, field in (("start_date", "startDate"), ("end_date", "endDate")):
        if spec.get(key):
            if not _DATE.match(spec[key]):
                raise ValueError(f"{key} must be YYYY-MM-DD")
            base[field] = spec[key]
    if spec.get("repeat"):
        r = spec["repeat"]
        if r.get("unit") not in ("MINUTES", "HOURS") or not r.get("every"):
            raise ValueError("repeat needs every (a number) and unit MINUTES or HOURS")
        base["repeatEnabled"] = True
        base["repeatOccurrence"] = {"runEvery": int(r["every"]), "timeUnit": r["unit"], **({"endTime": r["until"]} if r.get("until") else {})}
    out = []
    if kind == "at":
        m = re.match(r"^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2})$", str(spec["at"]))
        if not m or not _TIME.match(m.group(2)):
            raise ValueError("at must look like '2026-11-01 13:20' (date, then 24 hour time)")
        return [{"scheduleType": "NONE", **{**base, "startDate": m.group(1)}, "startTime": m.group(2),
                 "description": f"once on {m.group(1)} at {m.group(2)}"}]
    block = spec[kind]
    for t in _times(block, kind):
        if kind == "daily":
            out.append({"scheduleType": "DAILY", **base, "startTime": t, "dailyRecurrence": {"interval": int(block.get("every", 1))}})
        elif kind == "weekly":
            days = _pick(block.get("days"), DAYS, "day")
            out.append({"scheduleType": "WEEKLY", **base, "startTime": t, "weeklyRecurrence": {"interval": int(block.get("every", 1)), "daysOfWeek": days}})
        elif kind == "monthly_dates":
            months = _pick(block.get("months") or MONTHS, MONTHS, "month")
            for d in block.get("dates") or []:
                if not 1 <= int(d) <= 31:
                    raise ValueError(f"date of month {d!r} must be 1-31")
                out.append({"scheduleType": "MONTHLY", **base, "startTime": t, "monthlyDateRecurrence": {"monthsOfYear": months, "dateOfMonth": int(d)}})
        else:
            months = _pick(block.get("months") or MONTHS, MONTHS, "month")
            day = _pick([block.get("day")], DAYS, "day")[0]
            for w in _pick(block.get("weeks"), WEEKS, "week of month"):
                out.append({"scheduleType": "MONTHLY", **base, "startTime": t,
                            "monthlyWeekDayRecurrence": {"monthsOfYear": months, "weekOfMonth": w, "dayOfWeek": day}})
    for s in out:
        s["description"] = describe(s)
    return out


def describe(s: dict) -> str:
    """A schedule block in plain words."""
    at = f"at {s.get('startTime')} ({s.get('timeZone')})"
    frm = f", from {s['startDate']}" if s.get("startDate") else ""
    typ = s.get("scheduleType")
    if typ == "NONE":
        return f"once on {s.get('startDate')} at {s.get('startTime')}"
    if typ == "DAILY":
        n = (s.get("dailyRecurrence") or {}).get("interval", 1)
        what = "every day" if n == 1 else f"every {n} days"
    elif typ == "WEEKLY":
        w = s.get("weeklyRecurrence") or {}
        what = ("every week" if w.get("interval", 1) == 1 else f"every {w['interval']} weeks") + " on " + ", ".join(w.get("daysOfWeek", []))
    elif s.get("monthlyDateRecurrence"):
        m = s["monthlyDateRecurrence"]
        what = f"on day {m['dateOfMonth']} of " + ("every month" if len(m["monthsOfYear"]) == 12 else ", ".join(m["monthsOfYear"]))
    else:
        m = s.get("monthlyWeekDayRecurrence") or {}
        what = f"on the {m.get('weekOfMonth', '').lower()} {m.get('dayOfWeek')} of " + ("every month" if len(m.get("monthsOfYear", [])) == 12 else ", ".join(m.get("monthsOfYear", [])))
    rep = s.get("repeatOccurrence")
    tail = f", repeating every {rep['runEvery']} {rep['timeUnit'].lower()}" + (f" until {rep['endTime']}" if rep.get("endTime") else "") if s.get("repeatEnabled") and rep else ""
    return f"{what} {at}{frm}{tail}"


def build_schedule_request(bot_id, schedule: dict, run_as_user_ids: list, name: str | None = None, bot_input: dict | None = None,
                           device_usage_type: str = "RUN_ONLY_ON_DEFAULT_DEVICE", pool_ids: list | None = None, status: str = "ACTIVE") -> dict:
    """The body for `POST /v2/schedule/automations`: the schedule block plus the deployment. By default the bot runs on each run-as user's DEFAULT
    device (the device is chosen through the user); pass pool_ids with RUN_ON_POOL_DEVICES / PREFER_DEFAULT_DEVICE to use a device pool instead."""
    if device_usage_type != "RUN_ONLY_ON_DEFAULT_DEVICE" and not pool_ids:
        raise ValueError(f"{device_usage_type} needs pool_ids")
    unattended = {"runAsUserIds": [int(u) for u in run_as_user_ids], "numOfRunAsUsersToUse": 1, "deviceUsageType": device_usage_type}
    if pool_ids:
        unattended["poolIds"] = [int(p) for p in pool_ids]
    deployment = {"botId": int(bot_id), "unattendedRequest": unattended}
    if name:
        deployment["automationName"] = name
    if bot_input:
        deployment["botInput"] = bot_input
    return {"schedule": {**schedule, "status": status}, "deployment": deployment}
