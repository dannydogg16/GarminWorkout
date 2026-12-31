# Private workout queue and GitHub scheduling

This extends the current sync workflow with a separate, opt-in workout publishing job. The activity import continues on its existing schedule. The publishing job reads only the Workout Queue tab, using the existing Google identity and spreadsheet ID. No plans or tokens should be committed. The new job is experimental; real Garmin account authentication, upload, calendar readback and watch sync must be tested before enabling unattended scheduling.

## One-time setup (owner, private computer)

1. Review this code and the locked client dependencies. In GitHub, create a repository environment named **garmin-workouts** under Settings → Environments; restrict deployment branches to main. Do not expose the environment to unreviewed branches or PR code. The token grants Garmin Connect account access (not a scoped workout-only API key); do not proceed if that risk is unacceptable.
2. On your private computer with Python 3.12+, clone this repository and switch to the reviewed main branch. Create a fresh local virtual environment. The Linux x86_64 Actions lock is platform-specific; a local Windows/Mac installation uses the pinned client version from the local instructions in WORKOUT_PUBLISHING.md.
3. Run the local interactive login command in WORKOUT_PUBLISHING.md (password/MFA hidden). Stop if Garmin rejects the login or requires unsupported security verification. Never send credentials or the resulting token file in chat.
4. Store the resulting token file as a GitHub **environment secret** (not a repository file). If GitHub CLI is installed and authenticated to your repository, use Bash or Zsh:

   ```bash
   gh secret set GARMIN_CONNECT_TOKEN_JSON --repo dannydogg16/GarminWorkout --env garmin-workouts < "$HOME/.garminconnect-workouts/garmin_tokens.json"
   ```

   Alternatively, use GitHub Settings → Environments → garmin-workouts → Add environment secret, name GARMIN_CONNECT_TOKEN_JSON, and paste the JSON file contents directly there. Do not print the file or paste it anywhere else.
5. In Actions → Garmin sync → Run workflow on main, choose dry-run-workout-queue. This validates the Google queue without contacting Garmin or changing any cells.
6. Choose publish-workout-queue for the first live test. Read the private queue's result; SCHEDULED means library and calendar readback succeeded, not that the watch has synced. In Garmin Connect mobile, sync the wearable and check Training → Workouts/Training Calendar before running.
7. Only after live success, add repository variable ENABLE_WORKOUT_PUBLISH=true. The job checks the queue three times per hour, subject to GitHub Actions scheduling delays. Manual dispatch is still available. Disable/remove that variable to pause automatic publishing. The existing ENABLE_DAILY_SYNC setting is independent.

The runner recreates its token directory from the environment secret on each invocation and deletes it afterward. If Garmin rotates its refresh token or the session expires, the next run may need a fresh local login and replacement secret. The workflow does not persist rotated tokens, passwords, or authentication artifacts. Never try to bypass site authentication/verification controls. Revoke a compromised Garmin session and remove the secret immediately.

## Queue contract

The tracker tab Workout Queue has A:G headers:
Request ID | Scheduled date | Workout name | Steps (JSON) | Status | Garmin workout ID | Last result

One row per workout, unique ID/name, ISO date (text), JSON array of distance steps as described in WORKOUT_PUBLISHING.md. Only PENDING rows dated today through seven days ahead (America/New_York) are eligible; old pending requests are intentionally skipped. Do not change or sort a row while processing. No other tab is modified. Successful publish sets SCHEDULED, the returned Garmin ID, and a verification note. Uncertain results set REVIEW (or remain PROCESSING if interrupted); inspect Garmin's calendar/library before manually setting PENDING again. If the Garmin login fails before processing, pending rows are left intact. No personal details, payloads or Garmin IDs are printed in public Actions logs.

The existing Run Log importer remains unchanged. It will import completed Garmin runs normally; automatic prescription matching is not enabled by this change.

## Limitations

No direct workflow_dispatch endpoint is exposed by the current ChatGPT GitHub connector; the queue is delivered by the gated schedule or manual run. Offline tests simulate response shape; live Garmin calendar responses and device sync may differ. The existing official read-only API credentials cannot authenticate this separate unofficial write path.
