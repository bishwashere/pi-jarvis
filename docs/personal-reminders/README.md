# Jarvis Personal Reminder System

This is a feature of Pi Jarvis, not a second assistant. A clone contains the runtime,
exact prompts, configuration templates and installation procedure. Accounts, chat
objects, Echo firmware and network credentials are external prerequisites; cloning
alone cannot create them. Follow [SETUP.md](SETUP.md) without relying on the original
conversation. No website or dashboard is required.

```mermaid
flowchart LR
  C[Codex collector: 08:00 and 18:00 Eastern] --> D[Dedicated Codex chat]
  C --> M[Muse side chat]
  D --> C
  M --> C
  C --> V[Validate and publish through SSH]
  V --> P[Pi lists and delivery database]
  T[Pi schedule] --> P
  P -. Optional .-> H[Ask Home Assistant who is home]
  H --> P
  P --> E[Office Echo: chime, name, pause, reminder]
  E --> R[Local reply handling and delivery records]
```

## Optional presence

Home Assistant, weather integrations, and smart-home sensors are not prerequisites.
With `JARVIS_REMINDER_HA_URL` unset/empty, reminders use timing, source freshness,
quiet hours, delivery history, and configured speaker availability without phone
presence. Setting an HA URL preserves the household profile's presence requirement.
`JARVIS_REMINDER_REQUIRE_PRESENCE=true` or `false` explicitly overrides that default.
When presence is required, unavailable/stale/away observations still block delivery;
there is no automatic fallback that silently bypasses this configured requirement.
Room-level tracking and person-to-room routing are not implemented.

The schedule checks eligible items; it is not an exact-time alarm scheduler.

## Versioned household profile (with optional Home Assistant)

- Collection: **08:00 and 18:00 America/New_York every day**.
- Pi checks: **08:00; 10:00, 10:30, 11:00, 11:30, 12:00, 12:30, 13:00, 13:30,
  14:00; 16:00, 18:00, 20:00**. Thirteen checks, not thirteen guaranteed announcements.
- Office (`echo-3`) on weekdays AND weekends. Unavailable Office means skip,
  not Kitchen fallback. Untargeted manual checks retain Kitchen/Office rotation.
- Home Assistant reads existing phone trackers only when Pi requests a snapshot.
  No periodic presence automation; exclude this housekeeping automation from any
  catch-all mobile notification automation.
- Direct testing profile: soft three-note cue, four rotating owner-named intros,
  three-second pause, actual reminder, then follow-up listening. Initial silence
  timeout is seven seconds. Direct mode also speaks explicitly private items under
  the original user's testing preference. This is stated configuration, not an
  inferred privacy policy. Consent mode is retained and can be restored.
- Shared topic exclusion: **credit card**, including card payments, balances,
  payoff plans, interest and spending updates. Other financial topics are not
  categorically excluded. Daily routines and reminder-setup conversations are excluded.
- One item per automatic check. Confirmed = real scheduled event/deadline, due today,
  tomorrow or within a sourced warning window. Unsure = tentative/undated; wait six
  hours, maximum age fourteen days. Source freshness maximum 36 hours; presence
  maximum three minutes. All speech is restricted to 08:00–21:00 Eastern.
- Successful playback suppresses repeat even without acknowledgment. “Got it” and
  “I missed it” are separate receipts, not task completion. Silence is not acknowledgment.
  A playback failure after reservation remains uncertain and is not automatically replayed.
- “Give me five more reminders” works in the immediate reminder reply window, for
  that item's owner. It reads up to five eligible unread items without per-item
  cue/intro or confirmation. A fresh wake conversation lacks this owner context.

[defaults.json](../../collection/defaults.json) drives generated schedules/profile.
Eligibility constants are currently implemented in `personal_reminders.py`; changing
those documented values alone does not reconfigure the engine.

## Repository layout

This folder is the feature’s documentation entry point. `prompts/` contains the
exact app questions and scheduler instructions. Collector settings live in
`collection/`, Home Assistant configuration in `home_assistant/`, and installation
tools in `scripts/`. Runtime modules stay beside the existing Jarvis voice runtime
so imports and deployed entry points remain compatible. No separate repository or
standalone service is needed.

## Components and source of truth

| Component | Repository source | Installed location |
|---|---|---|
| Collector workflow | `collection/PROCEDURE.txt` | Collector checkout |
| Exact prompts | `docs/personal-reminders/prompts/` | Copied into apps through setup |
| Schedule/profile | `collection/defaults.json` | Codex automation and Pi cron |
| Excluded topics | `collection/excluded-topics.json` | Included in every question |
| Installation mappings | `collection/installation.example.json` | Ignored `installation.local.json` |
| HA presence | `home_assistant/personal_reminder_presence.yaml` | HA configuration and automation |
| Runtime | `personal_reminders.py`, `reminder_*.py`, voice hooks | Pi Jarvis checkout |
| Published lists/state | Generated by imports | `runtime/cache/reminders/` on Pi |

The canonical portable scheduler prompt is `prompts/codex-scheduler.txt`.
`prompts/deployed-scheduler-2026-11-29.txt` preserves the exact previously installed
wording with only installation paths and chat IDs replaced by named placeholders.
The portable prompt delegates collection wording to the versioned question files.
The existing app automation is NOT silently rewritten by the renderer.

## Current limits

No live calendar integration, Bluetooth room tracking, LLM reply classifier, voice
identity authentication, automatic snoozing, or automatic task completion is implemented.
The collector requires accessible signed-in apps and an unlocked computer for Muse.
Source coverage is bounded and recorded per run. An old list is never a fresh source.
See [EXCLUSIONS.md](EXCLUSIONS.md) for every file category intentionally left local.
