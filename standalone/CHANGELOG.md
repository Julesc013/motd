# Changelog

## 3.0.0-rc.1 — 2026-12-02 UTC

Prerelease tag: `workshop-v3.0.0-rc.1`, source branch: `new`. This version applies to the `standalone/` Bash component, independently of the repository's configurator.

- Keep synthetic fixture processes even when their PIDs happen to match the preview shell, making fixture comparisons independent of the test host's PID allocation.

### Workshop corrections

- Moved the single `ps` snapshot ahead of optional probes. The process collector receives a 200 ms allowance within the existing 400 ms cooperative collection budget; slow optional providers can no longer consume the budget before the snapshot. No measurement sleep was added.
- Replaced mountpoint listings with one root-filesystem usage bar and whole-disk device/capacity rows from sysfs. Removed partition, firmware-variable and additional mountpoint rows without assigning filesystem usage to an assumed physical parent.
- Accepted ISO and month/day dates and systemd-backed `who` service prefixes such as `sshd pts/1`. Reconciled logind rows using terminal, seat/display or additional host/time/service evidence; retained separate no-PTY sessions and avoided collapsing concurrent logins merely because they share an account/address.
- Hid empty process tables, unreadable memory/storage fields, unknown optional service states, absent update caches and empty recent history. Known zero measurements, observed service failures and explicit required-service `missing`/`unknown` states remain visible.
- Preserved the existing colours, headings, resource bars, shared terminal geometry and all collected session rows. Kept concise I/O coverage information when that table has data.
- Added diagnostic comments after `--profile` timings for missing commands, timeouts, nonzero exits, budget exhaustion and provider status.

### Installation and inspection

- Added read-only `--doctor` startup inspection with Fastfetch reference paths/line numbers and live collection diagnostics. Startup files are not executed or printed; the scan uses the invoking account's `HOME`.
- Added explicit `--install --suppress-fastfetch-ssh` and `--install --keep-fastfetch-ssh` options. Plain installation leaves Fastfetch alone unless a prior explicit suppression choice exists. Local terminals and noninteractive commands retain their behaviour; `command fastfetch` is the manual bypass in a suppressed login shell.
- Recognised Debian 13's `/etc/profile.d` dispatch without requiring a trailing slash, and preserved the previous explicit source line. Added a guarded owned fallback when no known dispatch is found.
- Backed up changed installed runtimes and profile files; validated owned profile blocks exactly and refused drift or duplicates. Uninstall removes exact owned blocks. Each file is staged before replacement; the multi-file operation is not atomic, and a profile-publication failure after runtime replacement is reported explicitly.
- Added regression tests for the supplied session shapes, physical-device filtering, optional-data presentation, slow providers, startup inspection, SSH suppression, profile preservation and installation failure/backup paths.
- Replaced the old package-only `history.bundle` description with tracked GitHub history and release-tag provenance.

### Scope

CPU and I/O remain single-observation lifetime averages; the collection allowances are not hard end-to-end deadlines. Cross-user I/O depends on host permissions. Debian 13's replacement history provider, `wtmpdb`, is not implemented: a missing `last` provider produces no recent-login section. Updates read an existing local cache without a package refresh. The supplied workshop evidence was reproduced with redacted fixtures; this release work did not access the production host.

Final qualification counts, platform details, hashes, timings and blocked checks are recorded in [verification-report.md](verification-report.md), [benchmark-results.md](benchmark-results.md) and `evidence/`.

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
