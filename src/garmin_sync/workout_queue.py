"""Consume explicit running prescriptions from the existing private tracker."""
import argparse
import json
import logging
import os
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

from .publish_workout import build, publish

HEADERS = ["Request ID", "Scheduled date", "Workout name", "Steps (JSON)",
           "Status", "Garmin workout ID", "Last result"]
TAB = "'Workout Queue'"
RANGE = TAB + "!A1:G500"


def read_queue(sheets):
    result = sheets.request("GET", "/values/" + quote(RANGE, safe="") + "?valueRenderOption=FORMULA")
    rows = result.get("values")
    if not isinstance(rows, list) or not rows or rows[0] != HEADERS:
        raise ValueError("Queue headers differ; no writes")
    return [list(r) + [""] * (7-len(r)) for r in rows]


def pending(rows, today):
    seen = set()
    choices = []
    for index, row in enumerate(rows[1:], 2):
        if not any(row):
            continue
        identifier, day, name, steps, status, remote_id, _ = row
        if not isinstance(identifier, str) or not identifier or identifier in seen:
            raise ValueError("Duplicate/missing request ID")
        seen.add(identifier)
        if status != "PENDING":
            continue
        if remote_id:
            raise ValueError("Pending row has an existing Garmin ID")
        payload, scheduled_day = build({"name": name, "date": day, "steps": json.loads(steps)})
        if not today.isoformat() <= scheduled_day <= (today + timedelta(days=7)).isoformat():
            continue  # Never schedule an expired request or a distant plan.
        choices.append((index, row, payload, scheduled_day))
    return choices


def set_state(sheets, index, previous, status, workout_id, message):
    rows = read_queue(sheets)
    if len(rows) < index or rows[index-1] != previous:
        raise ValueError("Queue row changed; inspect before any retry")
    values = [status, str(workout_id) if workout_id else "", message]
    sheets.request("POST", "/values:batchUpdate", {"valueInputOption": "RAW",
                   "data": [{"range": f"{TAB}!E{index}:G{index}", "values": [values]}]})
    result = previous[:4] + values
    if read_queue(sheets)[index-1] != result:
        raise ValueError("Queue status readback failed; inspect before retry")
    return result


def process(sheets, api_factory, today, *, apply=False):
    choices = pending(read_queue(sheets), today)
    if not choices:
        print("No eligible workout requests.")
        return 0
    if not apply:
        print(f"Validated {len(choices)} eligible workout request(s); no uploads or writes.")
        return 0
    # Authenticate before setting PROCESSING; a login failure leaves rows pending.
    api = api_factory()
    for index, row, payload, day in choices:
        locked = set_state(sheets, index, row, "PROCESSING", "", "Checking Garmin; do not edit this row")
        try:
            workout_id = publish(api, payload, day)
        except Exception:
            set_state(sheets, index, locked, "REVIEW", "", "Garmin write or verification uncertain; inspect Garmin before retry")
            raise
        set_state(sheets, index, locked, "SCHEDULED", workout_id, "Garmin library and calendar verified")
    print("Garmin workout request(s) verified; sync the watch.")
    return len(choices)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--token-dir", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    logging.disable(logging.CRITICAL)
    try:
        from .http import JsonHttp
        from .sheets import Sheets
        def factory():
            from garminconnect import Garmin
            if not args.token_dir or not (args.token_dir / "garmin_tokens.json").is_file():
                raise ValueError("Missing Garmin Connect token file")
            api = Garmin()
            api.login(str(args.token_dir))
            return api
        process(Sheets(JsonHttp(), write=args.apply), factory,
                datetime.now(ZoneInfo("America/New_York")).date(), apply=args.apply)
        return 0
    except Exception as exc:
        print(f"Workout queue stopped ({type(exc).__name__}); check queue and Garmin before retrying.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
