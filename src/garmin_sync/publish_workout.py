"""Opt-in structured run publisher; independent of the official read-only sync."""
import argparse
import getpass
import json
import logging
import math
import os
import re
from datetime import date
from pathlib import Path

METERS_PER_MILE = 1609.344
KINDS = {"warmup": 1, "cooldown": 2, "interval": 3, "recovery": 4}
SPORT = {"sportTypeId": 1, "sportTypeKey": "running", "displayOrder": 1}


def pace_seconds(value):
    if not isinstance(value, str) or not re.fullmatch(r"[1-9][0-9]?:[0-5][0-9]", value):
        raise ValueError("Pace must be M:SS per mile")
    minutes, seconds = map(int, value.split(":"))
    return minutes * 60 + seconds


def build(plan):
    if not isinstance(plan, dict) or set(plan) != {"name", "date", "steps"}:
        raise ValueError("Expected name, date and steps")
    name = plan["name"]
    if not isinstance(name, str) or not name.strip() or len(name) > 50:
        raise ValueError("Name must be 1–50 characters")
    day = date.fromisoformat(plan["date"]).isoformat()
    if day != plan["date"]:
        raise ValueError("Date must be YYYY-MM-DD")
    if not isinstance(plan["steps"], list) or not 1 <= len(plan["steps"]) <= 50:
        raise ValueError("Expected 1–50 steps")
    seconds = 0
    steps = []
    for index, step in enumerate(plan["steps"], 1):
        if not isinstance(step, dict) or set(step) != {"kind", "miles", "fast", "slow"}:
            raise ValueError("Each step needs kind, miles, fast and slow")
        kind = step["kind"]
        miles = step["miles"]
        if kind not in KINDS or isinstance(miles, bool) or not isinstance(miles, (int, float)) or not math.isfinite(miles) or miles <= 0:
            raise ValueError("Unknown kind or invalid distance")
        fast, slow = pace_seconds(step["fast"]), pace_seconds(step["slow"])
        if fast > slow:
            raise ValueError("Fast pace must be no slower than slow pace")
        seconds += miles * (fast + slow) / 2
        steps.append({
            "type": "ExecutableStepDTO", "stepOrder": index,
            "stepType": {"stepTypeId": KINDS[kind], "stepTypeKey": kind, "displayOrder": KINDS[kind]},
            "endCondition": {"conditionTypeId": 3, "conditionTypeKey": "distance", "displayOrder": 3, "displayable": True},
            "endConditionValue": miles * METERS_PER_MILE,
            "targetType": {"workoutTargetTypeId": 6, "workoutTargetTypeKey": "pace.zone", "displayOrder": 1},
            "targetValueOne": METERS_PER_MILE / slow,
            "targetValueTwo": METERS_PER_MILE / fast,
        })
    return {"workoutName": name, "sportType": SPORT, "estimatedDurationInSecs": round(seconds),
            "workoutSegments": [{"segmentOrder": 1, "sportType": SPORT, "workoutSteps": steps}]}, day


def verify(actual, expected):
    if actual.get("workoutName") != expected["workoutName"] or actual.get("sportType", {}).get("sportTypeKey") != "running":
        raise ValueError("Stored name or sport differs")
    segments = actual.get("workoutSegments", [])
    wanted = expected["workoutSegments"][0]["workoutSteps"]
    if len(segments) != 1 or len(segments[0].get("workoutSteps", [])) != len(wanted):
        raise ValueError("Stored step count differs")
    for got, want in zip(segments[0]["workoutSteps"], wanted):
        for obj, key in (("stepType", "stepTypeKey"), ("endCondition", "conditionTypeKey"), ("targetType", "workoutTargetTypeKey")):
            if got.get(obj, {}).get(key) != want[obj][key]:
                raise ValueError("Stored step type or target differs")
        for key in ("endConditionValue", "targetValueOne", "targetValueTwo"):
            if not math.isclose(float(got[key]), want[key], rel_tol=0.001, abs_tol=0.01):
                raise ValueError("Stored distance or pace differs")


def scheduled(api, workout_id, day):
    entries = api.get_scheduled_workouts_by_period(day, day)
    if not isinstance(entries, list) or any(not isinstance(e, dict) or "workoutId" not in e for e in entries):
        raise ValueError("Unrecognized calendar response; inspect Garmin Connect before retrying")
    return any(str(e["workoutId"]) == str(workout_id) for e in entries)


def publish(api, payload, day):
    matches = []
    for start in range(0, 10000, 100):
        page = api.get_workouts(start=start, limit=100)
        if not isinstance(page, list):
            raise ValueError("Unexpected workout list")
        matches.extend(w for w in page if w.get("workoutName") == payload["workoutName"])
        if len(page) < 100:
            break
    else:
        raise ValueError("Workout list exceeded safety limit")
    if len(matches) > 1:
        raise ValueError("Multiple workouts have this name; resolve manually")
    if matches:
        workout_id = matches[0]["workoutId"]
    else:
        # Do not retry a write after a timeout; rerun only after inspecting Garmin.
        workout_id = api.upload_workout(payload)["workoutId"]
    verify(api.get_workout_by_id(workout_id), payload)
    if not scheduled(api, workout_id, day):
        api.schedule_workout(workout_id, day)
    if not scheduled(api, workout_id, day):
        raise ValueError("Calendar write could not be verified; inspect Garmin Connect")
    return workout_id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", nargs="?", type=Path, help="Private JSON workout plan")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--login", action="store_true", help="Interactive one-time sign-in")
    parser.add_argument("--token-dir", type=Path, default=Path.home() / ".garminconnect-workouts")
    args = parser.parse_args()
    os.umask(0o077)
    logging.disable(logging.CRITICAL)
    try:
        if not args.login:
            if not args.plan:
                parser.error("a plan is required")
            payload, day = build(json.loads(args.plan.read_text(encoding="utf-8")))
            if not args.apply:
                print(json.dumps({"date": day, "payload": payload}, indent=2))
                return 0
        # Optional dependency is deliberately isolated from the existing sync.
        from garminconnect import Garmin
        token_dir = args.token_dir.expanduser()
        token_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        token_dir.chmod(0o700)
        if args.login:
            if not os.isatty(0):
                raise ValueError("Sign in only in an interactive private terminal")
            api = Garmin(email=input("Garmin email: ").strip(),
                         password=getpass.getpass("Garmin password: "),
                         prompt_mfa=lambda: getpass.getpass("Garmin MFA code: "))
            api.login(str(token_dir))
            print("Garmin login completed; credentials remain in private token directory.")
            return 0
        api = Garmin()
        api.login(str(token_dir))
        workout_id = publish(api, payload, day)
        print(f"Verified workout {workout_id} scheduled for {day}. Sync your device.")
        return 0
    except Exception as exc:
        # Never print third-party exception bodies, account details, or tokens.
        print(f"Stopped ({type(exc).__name__}). Check your plan, sign-in and Garmin Connect before retrying.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
