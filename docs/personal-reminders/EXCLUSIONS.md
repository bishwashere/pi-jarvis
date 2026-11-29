# What is included and what stays local

Nothing is deleted by these exclusions. The repository carries reusable settings;
the ignored files remain on the original machine and can be backed up privately.

## Included in Git

- Exact portable prompts and a parameterized snapshot of the deployed scheduler prompt.
- Exact default schedules, Eastern timezone, Office targeting and direct testing profile.
- The shared **credit card** topic exclusion and matching guidance.
- HA presence/notification templates, owner keys, example tracker names/device IDs.
- Code, tests, renderer, install/verification/restore instructions.

## Excluded paths

| Path/category | Reason and replacement |
|---|---|
| `.env`, `.ssh_askpass*`, private keys, HA secrets | Credentials; `.env.example` and generated HA secret fields document requirements |
| `collection/current.json` | Actual personal reminder text; collector creates it from source reviews |
| `collection/runs/` | Source excerpts, Muse transcripts, snapshots and run manifests; schema/workflow documented |
| `collection/installation.local.json` | Actual chat IDs, LAN addresses and installation paths; use `installation.example.json` |
| `collection/dedicated-chats.json` | Original live chat IDs and test records; new chats create new IDs |
| `collection/implementation-status.json` | Original installation history; use local acceptance record |
| `collection/generated/` | Rendered setup includes shared token and derived webhook secret |
| `collection/pending-*.json`, `collection/pending-*.txt` | Original work-in-progress personal payloads and undeployed classifier draft |
| `runtime/cache/`, `logs/`, `backups/` | Delivery state, audio/cache, live logs and configuration backups |
| `echo_devices.json`, `speaker_profiles.json` | Actual hardware identities; use repository examples |
| Virtual environments, bytecode, generated audio | Rebuildable dependencies/artifacts; locked dependency definitions remain included |

Installation IDs and addresses are not automatically personal secrets, but they are
not defaults for a new clone. Clearly labeled examples preserve the setup structure
without pretending the original objects exist on a fresh machine.

Run `runtime/venv/bin/python scripts/check_public_files.py --worktree` before staging
and `--ref HEAD` after committing. This is a path guard, not a complete content-secret
scanner; review the diff as well. Never stage ignored artifacts with `git add -f`.
