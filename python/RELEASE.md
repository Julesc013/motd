# Interactive Workshop MOTD 4.0.0 — stable Python release

This release applies the requested workshop presentation refinements to V4 RC1. It keeps the single Python runtime, small Bash SSH hook, top-three default, uncapped current sessions and two-second collection allowance.

## Install or upgrade

Download the `workshop-motd.py` asset and run:

```bash
sudo /usr/bin/python3 -I -S ./workshop-motd.py --install
```

The same command upgrades a managed RC1 installation. Exactly two active files are installed. RC1's unchanged factory width of 160 becomes 100; other custom widths and settings are preserved, and new settings receive their defaults.

## Changes

- Leave one empty line between the final MOTD message and the shell prompt.
- Cap the default layout at **100 terminal columns**, including margins.
- Keep the title bold while explicitly restoring the header border to dim accent styling, including its right edge.
- Add `--accent COLOR` / `ACCENT_COLOR` for the main colour independently of semantic status/resource colouring.
- Add `--no-color-coded` / `COLOR_CODED=false` to disable semantic colour coding while retaining the accent. Global colour capability and `--plain` controls still apply.
- Hide routine CPU/I/O coverage text and tool hints by default. Usable partial leaders remain visible; empty process panels collapse. Readable zero values remain valid observations.
- Keep detailed observation quality in `--profile` and `--json`. Set `SHOW_PROCESS_DIAGNOSTICS=true` or `SHOW_PROCESS_HINTS=true` to restore those display annotations.

Supported accent names are `black`, `red`, `green`, `yellow`, `blue`, `magenta`, `cyan`, `white` and `default`. For example:

```bash
python3 -I -S workshop-motd.py --show --accent magenta
python3 -I -S workshop-motd.py --show --accent blue --no-color-coded
```

## Verification and evidence

[Stable changes and qualification](STABLE-4.0.0.md) records the fresh source-bound test matrix, terminal captures, upgrade regressions and short end-to-end performance check. The release workflow runs actual Python versions, reproduces the reviewed ANSI output and PNG pixels, and downloads and verifies its assets before publishing.

The source ZIP retains the RC1 [performance study](BENCHMARKS.md), [verification report](VERIFICATION.md), [postmortem](POSTMORTEM.md) and [conditional C V5 premortem](V5-PREMORTEM.md) as historical material. Their old runtime hashes are not represented as a fresh full stress qualification of 4.0.0. Live storage accounting and the physical workshop's complete SSH/PAM environment retain the previously documented deployment limits.

[Installation and configuration](README.md) contains all settings, migration, diagnostics, preview reproduction and removal instructions.
