# Packaging verification — 2026-11-29

Validated in the collector checkout, without contacting Pi/Home Assistant or playing audio:

- Full Python suite: **476 passed, 5 skipped**.
- Packaging/public-path tests: **35 passed** after final documentation/helper edits.
- Renderer runs from a separate temporary checkout and unrelated working directory.
- Generated prompts resolve placeholders, preserve exclusions and date, and generate
  Office-only cron plus on-demand webhook configuration.
- Generated files are owner-readable/writable only; output directory is owner-only.
- Public-file path guard, shell syntax check and `git diff --check` pass.

Not completed in this environment:

- `self_test.py`: stops at missing optional/local `vosk` installation.
- `uv lock --check`: `uv` executable unavailable. No dependency files changed.
- Fresh Pi/HA/Muse/Codex account provisioning and physical Echo playback were not
  performed as part of packaging. Follow SETUP acceptance checks on the new hardware.

This report verifies packaging and mocked software behavior, not a new live deployment.
The live automation prompt, Pi cron, HA configuration and delivery history were not
changed by this packaging work. Applying the portable prompt to an existing scheduler
is an explicit migration step after rendering its installation mappings.
