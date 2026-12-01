# Changelog

## 2.0.0 — 2026-12-01 UTC

- Created a single-file Bash derivative of pinned EXT-IT MOTD source with inline company defaults and the complete Apache-2.0 licence.
- Restricted automatic output to an interactive Bash SSH login; suppressed nested repeats and preserved the caller's shell state.
- Unified header, divider, resource and process layout around one terminal-cell width calculation, with narrow, ASCII, plain and light-theme preview coverage.
- Added current-session rows across accounts and top-three CPU, RAM and combined read/write process tables without an observation sleep.
- Labelled CPU and storage rates as lifetime averages and made unreadable, unavailable, real-zero and partial observations distinct.
- Added bounded probes, a cooperative collection budget, per-stage profiling and explicit on-demand security detail.
- Added an owned-file installer/uninstaller and digest-checked migration from the earlier packages.
- Added deterministic fixtures, bounded live workloads, real SSH/protocol/lifecycle tests, raw ANSI captures, PNG previews and reproducible benchmarks.

### Corrections made during qualification

- Replaced separate width calculations with shared geometry and preserved the header's vertical separator.
- Kept large RSS values in the declared MiB unit; handled fractional process ages and refreshed time near each I/O read.
- Checked process identity around I/O reads, rejected vanished helper rows and skipped all I/O work when disabled.
- Preserved root filesystems even when their type is tmpfs/overlay, and retained full long mount labels so different workshop disks remain distinguishable.
- Distinguished absent memory/update data from genuine zero, and mapped systemd aliases to their canonical state.
- Added the observable current SSH session when minimal hosts have neither utmp nor logind registration.
- Made critical installer failures explicit because a surrounding Bash conditional can suppress implicit `errexit` handling.
- Normalised validated configuration numbers to decimal, including leading-zero forms.

The evidence records the final runtime hash, not a preliminary build.
