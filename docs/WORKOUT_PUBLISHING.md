# Structured run publishing (experimental, opt-in)

The official Personal API used for activity import does not document workout creation or calendar writes. Garmin's official Training API is a separate developer-program product. This optional publisher uses the unofficial Python Garmin Connect client, version 0.3.23, and may stop working if Garmin changes its service. It does not change the existing sync, Google permissions, workflow, or Personal API key.

Use a private local environment, not the public GitHub Actions workflow. Do not commit plans, account details, tokens or passwords. The public repository contains generic code only. Review the third-party library before installing; the existing locked dependencies are unchanged.

```bash
python -m venv ~/.venvs/garmin-workouts
source ~/.venvs/garmin-workouts/bin/activate
python -m pip install 'garminconnect==0.3.23'
PYTHONPATH=src python -m garmin_sync.publish_workout --login
```

Sign in only in your private terminal. The password and MFA code are entered silently; token files are saved in a restricted directory outside the repository. Do not share token files with ChatGPT or place them in this public repository.

Create a private JSON file outside the repo:
```json
{"name":"Example 3-mile easy run","date":"2030-01-01","steps":[
  {"kind":"warmup","miles":0.5,"fast":"10:00","slow":"11:00"},
  {"kind":"interval","miles":2,"fast":"9:30","slow":"10:30"},
  {"kind":"cooldown","miles":0.5,"fast":"10:00","slow":"11:00"}
]}
```

Use a unique name per prescription. Supported step kinds: warmup, interval, recovery, cooldown. Distance is miles and fast/slow are minutes:seconds per mile. Targets convert to meters per second (slow speed first). All steps automatically advance by distance. First preview (no authentication or network); then explicitly apply:

```bash
PYTHONPATH=src python -m garmin_sync.publish_workout ~/private-run.json
PYTHONPATH=src python -m garmin_sync.publish_workout ~/private-run.json --apply
```

Existing same-name workouts are reused only if the stored details match. The calendar is checked before scheduling and afterward. If a write or verification fails, inspect the Garmin Connect library/calendar before retrying. No automatic deletion, overwriting, or scheduled publishing. Sync the watch from Garmin Connect after scheduling.

Offline unit tests model the service response; live compatibility (including exact calendar schema and pace rounding) requires a real account test. This is not yet a direct ChatGPT-to-Garmin connection. A future deployment should use a private job runner with secure token storage and an authenticated request queue, not public workflow inputs or logs.

References: [Personal API Swagger](https://developer.garmin.com/gc-developer-program/personal/swagger-docs/), [Training API](https://developer.garmin.com/gc-developer-program/enterprise/training-api/), [unofficial client release](https://github.com/cyberjunky/python-garminconnect/releases/tag/0.3.23).
