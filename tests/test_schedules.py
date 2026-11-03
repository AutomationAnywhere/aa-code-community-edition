"""Schedules: an odd pattern (several times a day, the first and third Monday, every 90 minutes until 6pm) is a few Control Room schedules,
and the plugin writes them all."""
import pytest

from scripts.schedules import build_schedule_request, describe, plan_schedules

TZ = "America/Chicago"


def test_a_one_time_run_is_a_schedule_with_no_recurrence():
    out = plan_schedules({"timezone": TZ, "at": "2026-11-01 13:20"})
    assert out == [{"scheduleType": "NONE", "timeZone": TZ, "startDate": "2026-11-01", "startTime": "13:20", "repeatEnabled": False,
                    "description": "once on 2026-11-01 at 13:20"}]


def test_several_times_a_day_become_one_schedule_per_time():
    out = plan_schedules({"timezone": TZ, "daily": {"times": ["09:00", "14:30"]}, "start_date": "2026-11-02"})
    assert [(s["scheduleType"], s["startTime"], s["dailyRecurrence"]) for s in out] == [
        ("DAILY", "09:00", {"interval": 1}), ("DAILY", "14:30", {"interval": 1})]
    assert all(s["startDate"] == "2026-11-02" and s["timeZone"] == TZ for s in out)


def test_weekdays_at_two_times_are_two_weekly_schedules():
    out = plan_schedules({"timezone": TZ, "weekly": {"days": ["MON", "TUE", "WED", "THU", "FRI"], "times": ["08:00", "16:00"]}, "start_date": "2026-11-02"})
    assert len(out) == 2 and out[0]["scheduleType"] == "WEEKLY"
    assert out[0]["weeklyRecurrence"] == {"interval": 1, "daysOfWeek": ["MON", "TUE", "WED", "THU", "FRI"]}


def test_the_first_and_third_monday_are_two_monthly_schedules():
    out = plan_schedules({"timezone": TZ, "monthly_weekdays": {"weeks": ["FIRST", "THIRD"], "day": "MON", "times": ["07:30"]}, "start_date": "2026-11-02"})
    assert [(s["scheduleType"], s["monthlyWeekDayRecurrence"]["weekOfMonth"], s["monthlyWeekDayRecurrence"]["dayOfWeek"]) for s in out] == [
        ("MONTHLY", "FIRST", "MON"), ("MONTHLY", "THIRD", "MON")]
    assert out[0]["monthlyWeekDayRecurrence"]["monthsOfYear"] == ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


def test_the_1st_and_15th_of_chosen_months_are_two_monthly_date_schedules():
    out = plan_schedules({"timezone": TZ, "monthly_dates": {"dates": [1, 15], "months": ["JAN", "JUL"], "times": ["06:00"]}, "start_date": "2026-11-02"})
    assert [s["monthlyDateRecurrence"] for s in out] == [{"monthsOfYear": ["JAN", "JUL"], "dateOfMonth": 1}, {"monthsOfYear": ["JAN", "JUL"], "dateOfMonth": 15}]


def test_a_repeat_every_90_minutes_until_six_is_added_to_each_schedule():
    out = plan_schedules({"timezone": TZ, "weekly": {"days": ["MON"], "times": ["08:00"]}, "start_date": "2026-11-02",
                          "repeat": {"every": 90, "unit": "MINUTES", "until": "18:00"}})
    assert out[0]["repeatEnabled"] is True and out[0]["repeatOccurrence"] == {"runEvery": 90, "timeUnit": "MINUTES", "endTime": "18:00"}


@pytest.mark.parametrize("spec,why", [
    ({"timezone": TZ}, "when"),
    ({"daily": {"times": ["09:00"]}}, "timezone"),
    ({"timezone": TZ, "daily": {"times": ["9am"]}}, "HH:MM"),
    ({"timezone": TZ, "weekly": {"days": ["FUNDAY"], "times": ["09:00"]}}, "day"),
    ({"timezone": TZ, "daily": {"times": ["09:00"]}, "weekly": {"days": ["MON"], "times": ["09:00"]}}, "one"),
    ({"timezone": TZ, "at": "tomorrow"}, "at"),
])
def test_a_spec_that_is_unclear_is_refused_with_the_reason(spec, why):
    with pytest.raises(ValueError) as e:
        plan_schedules(spec)
    assert why in str(e.value)


def test_the_request_pairs_a_schedule_with_a_deployment_on_the_run_as_users_default_device():
    sched = plan_schedules({"timezone": TZ, "at": "2026-11-01 13:20"})[0]
    req = build_schedule_request(101, sched, run_as_user_ids=[55], name="Probe at 13:20", bot_input={"sIn": {"type": "STRING", "string": "x"}})
    assert req["schedule"]["status"] == "ACTIVE" and req["schedule"]["startTime"] == "13:20"
    d = req["deployment"]
    assert d["botId"] == 101 and d["automationName"] == "Probe at 13:20" and d["botInput"] == {"sIn": {"type": "STRING", "string": "x"}}
    assert d["unattendedRequest"] == {"runAsUserIds": [55], "numOfRunAsUsersToUse": 1, "deviceUsageType": "RUN_ONLY_ON_DEFAULT_DEVICE"}


def test_a_device_pool_needs_a_pool_id_and_a_default_device_rule_does_not():
    sched = plan_schedules({"timezone": TZ, "at": "2026-11-01 13:20"})[0]
    with pytest.raises(ValueError):
        build_schedule_request(1, sched, [5], device_usage_type="RUN_ON_POOL_DEVICES")
    req = build_schedule_request(1, sched, [5], device_usage_type="RUN_ON_POOL_DEVICES", pool_ids=[9])
    assert req["deployment"]["unattendedRequest"]["poolIds"] == [9]


def test_describe_says_when_in_plain_words():
    assert describe(plan_schedules({"timezone": TZ, "weekly": {"days": ["MON", "WED"], "times": ["09:00"]}, "start_date": "2026-11-02"})[0]) == \
        "every week on MON, WED at 09:00 (America/Chicago), from 2026-11-02"
    assert "first MON" in describe(plan_schedules({"timezone": TZ, "monthly_weekdays": {"weeks": ["FIRST"], "day": "MON", "times": ["07:30"]}, "start_date": "2026-11-02"})[0])
