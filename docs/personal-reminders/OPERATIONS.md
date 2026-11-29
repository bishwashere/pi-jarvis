# Operations and restore

## Collection and publication

Follow `collection/PROCEDURE.txt`. Read local installation mappings and shared
exclusions at the start of each run. Render the question with the current Eastern
date. Ask only the designated chats, save the observed responses, verify cited
messages, and record complete/partial/blocked coverage in a timestamped run manifest.
No source response or failed source means no freshness extension for its old records.
Preserve source cancellations, completion, stable IDs and revisions.

Validate a batch locally without touching Pi delivery state:

```sh
runtime/venv/bin/python - <<'PY'
import json, tempfile
from personal_reminders import Reminders
with tempfile.TemporaryDirectory() as root:
    print(Reminders(root).ingest(json.load(open('collection/current.json'))['items']))
PY
```

Publish using `bin/pi-ssh` to the configured `pi_repo`, invoking
`scripts/reminder-client import` with the JSON batch on stdin. Read both resulting
`runtime/cache/reminders/{confirmed,unsure}/items.json` exports and compare their
records with the batch. Import does not reset delivery history at the same revision.
Do not increment revisions just to make something speak again.

## Behavior and troubleshooting

| Symptom | Check |
|---|---|
| No reminder | Owner home, source freshness, due/unsure eligibility, Office connected, item unread |
| `presence_refresh_failed` | HA URL, command-server binding/token, webhook secret derivation, enabled HA automation |
| Phone alerts on every check | Catch-all notifier must exclude the actual presence automation entity |
| No source update | Mac availability, correct side chat, unsent draft, send failure; preserve old freshness |
| Spoken item not marked heard | Playback is separate; reply may be absent/unrecognized; seven-second initial silence window |
| “Five more” reads fewer | Only currently eligible unread items for the same owner qualify |
| “Five more” outside reply window | Not supported as a reminder-local command in a fresh wake conversation |
| Missed item doesn't repeat | Current implementation records missed acknowledgment but does not requeue |

`reminder_receipts` stores recognized acknowledgments. `offers` stores delivery
attempts. `items.delivered` is either a completed timestamp, an uncertain reservation,
or null. A spoken acknowledgment does not mean the underlying task is done.
The local phrase parser is active; the proposed LLM classifier is not enabled.
Bluetooth room routing is not installed. Do not promise either feature from these docs.

## Stop or restore

Remove only cron lines carrying `# jarvis-personal-reminders` to stop automatic
checks. Pause the Codex collector separately if collection should also stop. Setting
`JARVIS_REMINDERS_ENABLED=false` and restarting disables reminder API commands.
Setting `JARVIS_REMINDER_DIRECT=false` restores the retained consent/redaction flow.
Do not disable unrelated HA arrival/greeting automations.

Before restoring on another Pi, stop the old reminder scheduler/runtime, back up
`runtime/cache/reminders/state.sqlite3` with SQLite's backup facility, and save local
configuration and both exports securely. Restore the authoritative database on the
new Pi before enabling scheduled checks. Keep the original inactive to prevent two
machines speaking. Do not copy a live SQLite file without a consistent backup, and
never initialize a blank delivery database over an existing one. The export JSON
alone does not preserve delivery history.

Regenerate the setup bundle when addresses, tokens, chat IDs or mappings change.
Update HA and Pi together if rotating their shared command token (the webhook ID
also changes). Version prompt changes in Git and apply the new rendered scheduler
prompt through the app tool. Record the applied version in a local installation log.
