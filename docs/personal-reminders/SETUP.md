# Install on a new machine

This reconstructs the current user-selected profile. It does not copy private records
or replace existing Home Assistant automations. Do not run the historical
`scripts/deploy_*reminder*.py` scripts for a fresh clone: those are staged upgrades
for the original Pi installation. A fresh clone already contains the integrated code.

## 1. Prepare the two machines and apps

1. Clone `https://github.com/bishwashere/pi-jarvis.git` on the collector computer and
   the Pi **at the revision containing this feature**. Until this work is merged and
   pushed, the public default branch will not contain this package.
2. Follow the repository README and `Echo Setup/README.md` for the working Pi Jarvis
   runtime and supported Wyoming Echo firmware. This package does not flash Echos.
   Verify ordinary speech first. Copy the example Echo inventory to the ignored
   `echo_devices.json` and fill real addresses. Map Office to `echo-3`; Kitchen is
   `echo-1`, and doorway `echo-2` is excluded from reminder targets.
3. On Linux/Pi, install dependencies using the repository instructions:

   ```sh
   UV_PROJECT_ENVIRONMENT=runtime/venv uv sync --python 3.12 --locked
   ```

   The setup renderer uses Python's standard library. On the collector computer,
   use an isolated Python 3.12 virtual environment if the full audio dependencies
   are not available there; never install them globally.
4. Sign into Codex and Muse on the collector computer and Home Assistant in its
   browser. The Mac must remain available/unlocked for native Muse interaction.
   Verify existing Home Assistant phone tracker entities for Bishwas and Tika.
   This profile has those two owner keys; new owners require a code/schema change.
5. Copy `.env.example` to `.env` on Pi and collector. Configure the normal Jarvis
   settings. Set one unique `JARVIS_COMMAND_SERVER_TOKEN` of at least 24 characters
   on Pi and in the collector's local setup environment. This same token will be
   installed in HA secrets. Do not paste it into a chat or commit it.
6. Configure Pi command-server LAN binding so Home Assistant can reach the Pi;
   `.env.example` intentionally defaults to loopback. Use its trusted LAN interface,
   the configured command-server port (default 8765), and token authentication.
   No internet port forwarding is needed.
7. Configure the collector's SSH access. For a new installation, establish an SSH
   key and a host alias with the normal system SSH tools, verify the host key, then
   set `RASPBERRY_PI_SSH=your-pi-alias` and `JARVIS_PI_SSH_AUTH=key` in its `.env`.
   `bin/pi-ssh` supports this explicitly selected mode without an askpass helper.
   The existing password-based installation remains the default and still uses its
   local `.ssh_askpass`; do not change its authentication mode unintentionally.

   ```sh
   ./bin/pi-ssh 'hostname'
   ```

## 2. Create and identify the chats

In Muse, create a side chat named **Daily Reminders and Schedules**, rename it exactly
and pin it. Record its ID from the visible `muse.ai/thread/<id>` location. Do not use
the main chat. In Codex create and pin a chat with the same name; record its thread
ID and host ID using the app tools. A third, existing or new Codex chat coordinates
collection/publication; record that as `collector_thread_id`. Keeping the worker
separate prevents it from messaging itself recursively.

Copy `collection/installation.example.json` to `collection/installation.local.json`.
Fill every placeholder with your collector checkout path, Pi checkout path, LAN URLs,
actual presence entities, dedicated chat IDs, and collector thread ID. Keep Office
as the scheduled device unless you intentionally choose a different installation map.
These are the only required installation-specific mappings; do not invent them.

## 3. Generate the exact setup bundle

From the collector checkout, with its `.env` populated:

```sh
set -a
. ./.env
set +a
runtime/venv/bin/python scripts/render_reminder_setup.py
```

The renderer rejects example placeholders and incomplete mappings. It creates
`collection/generated/` with owner-only permissions. **This directory contains
credentials**. It does not contact either app, HA, or Pi and does not install anything.

Send the complete generated `chat-bootstrap.txt` into both dedicated chats and wait
for acknowledgment. It contains the topic exclusion and read-only role. To manually
test, render with `--date YYYY-MM-DD` using the current Eastern date, then send
`codex-question.txt` and `muse-question.txt` into the corresponding chat. Inspect the
actual responses, source coverage, and omissions. A future run renders its own date;
never reuse yesterday's rendered question as today's question.

## 4. Optional Home Assistant presence support

For timing-only reminders, set `ha_url` to an empty string (or omit it) in your
installation JSON and omit `phone_entities`. The renderer then generates
`JARVIS_REMINDER_REQUIRE_PRESENCE=false`, no HA configuration, and the same cron
schedule and speaker routing. Skip this section and the presence-only test in
step 5. No weather entities or sensors are required.

For the existing presence-aware household profile, keep `ha_url` and actual
phone entity mappings. Generated settings explicitly require fresh presence;
missing Home Assistant responses continue to suppress announcements.


From generated files:

1. Merge `ha-rest-command.yaml` under the existing `rest_command:` configuration
   key. Never add a second top-level key if one exists.
2. Append the list entry from `ha-automation.yaml` to `automations.yaml`, or use the
   automation YAML editor with the equivalent object. Preserve other automations.
3. Merge `ha-secrets.yaml` into HA `secrets.yaml`. The webhook ID is derived as
   SHA256(command token + `:reminder-presence`), exactly matching the Pi helper.
   The webhook is POST-only and local-only. It returns no personal data to its caller;
   HA sends the snapshot to the existing token-authenticated Pi endpoint.
4. If a catch-all notification automation watches `automation_triggered`, add the
   generated `ha-notification-condition.yaml` as another AND condition to it.
   This excludes only `automation.jarvis_personal_reminder_presence` from alerts.
   If HA assigned a different entity ID, use that actual ID in the condition.
5. Run Home Assistant's configuration check (`ha core check` from its Terminal),
   then reload RESTful Command and Automations through Developer Tools → Actions:
   `rest_command.reload`, then `automation.reload`.
6. Verify the presence automation is enabled and has **only the webhook trigger**.
   Do not add minute, phone-change or startup triggers.

## 5. Enable the Pi profile

Securely transfer generated `pi-reminders.env` to Pi and merge its assignments into
Pi `.env` (replace existing values, do not leave conflicting duplicates). Preserve
all other Jarvis settings. Also set `JARVIS_COMMAND_SERVER_HOST` as established in
step 1; the generated file intentionally does not guess the network interface.

Restart with the existing `jarvis restart` command, or the README's launcher for
that installation. Verify all expected Echos connect. Before enabling cron, test
presence only from the Pi checkout; this does not play audio:

```sh
set -a
. ./.env
set +a
runtime/venv/bin/python - <<'PY'
from personal_reminders import service
from reminder_presence import refresh
assert refresh(service()), 'Home Assistant did not return the requested snapshot'
print('On-demand presence passed; no audio played.')
PY
scripts/reminder-client status
```

The Pi OS timezone must be `America/New_York`. Verify with
`timedatectl show --property=Timezone --value`; explicitly configure that timezone
if needed. Cron follows OS time, including daylight-saving changes. The installer
refuses a different timezone instead of silently changing the machine.

From the Pi checkout:

```sh
runtime/venv/bin/python scripts/activate_reminder_cron.py --device echo-3
crontab -l
```

The installer uses the checkout's absolute path, quotes paths with spaces, backs up
crontab, preserves unrelated entries and replaces only lines marked
`jarvis-personal-reminders`. It installs the thirteen daily check times documented
in README, targeting Office every day. Running it twice must not duplicate entries.
Custom installation device IDs can be passed via `--device`.

## 6. Create the Codex automation

In the coordinating Codex chat, use the app's automation tool to create ONE active
heartbeat named **Collect personal reminders morning and evening**, every day at
**08:00 and 18:00 America/New_York**. Use the exact generated `codex-scheduler.txt`
as its prompt. `automation-settings.json` contains the exact schedule fields and
coordinator thread ID. Ask the app tool to target that coordinator explicitly.
Confirm the automation card's times/timezone and active state. If this automation
already exists, update it rather than creating a duplicate. Never install a second
Pi cron job to imitate the Codex collector.

The scheduler asks the dedicated Codex worker through app tools and Muse through
supported computer use. It waits for answers, verifies sources, applies exclusions,
validates records, and publishes through SSH. Pinning chats alone does not schedule
anything. No new live calendar access is implied.

## 7. Acceptance checks

- Rendered prompts contain correct paths and chat IDs, no unresolved placeholders.
- Both dedicated chats answer the test and disclose source coverage.
- Credit-card topics, daily routines and setup conversations are excluded.
- HA presence round trip passes without speaking or generating a phone alert.
- Presence timestamp stays unchanged when no reminder activity occurs.
- Exactly one collector automation and four marked Pi cron entries exist.
- Import validation and delivery records survive a restart and repeated imports.
- An authorized real-item test can use `scripts/reminder-client tick echo-3` without
  waiting for cron. It still enforces actual time, presence and item eligibility.
- The Office Echo plays cue → name → pause → content; acknowledgment and five-more
  replies are tested in the immediate listening window. Do not claim these hardware
  checks from unit tests alone.

Cloning never requires copying the original user's collected reminder data. To
migrate an existing installation without repeating old reminders, follow OPERATIONS.
