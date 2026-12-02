# Workshop MOTD 3.0.0-rc.1 — verification report

Qualified **2026-12-02 UTC / AEDT** against the supplied V2 screenshot and terminal notes, in an isolated execution environment. Interactive's workshop host was not accessed.

Final runtime SHA-256:

```text
2b0e0c5722c0ce720ef56e8218d82a5ca158b45f06008d62b96595b95ffc2860
```

## Result

**139 checks passed, no recorded failures, five integration checks blocked by the environment.** Blocked checks are not counted as passes. The source remained unchanged during final integration, benchmarking and captures. Each report identifies the runtime hash or, for the isolated live process check, the exact extracted collector hash.

| Group | Passed | Record |
|---|---:|---|
| Runtime contracts | 26 | [evidence](evidence/runtime.json) |
| Process collector fixtures | 19 | [evidence](evidence/processes.json) |
| V3 collector/session regressions | 20 | [evidence](evidence/v3-collectors.json) |
| V3 display/storage/service regressions | 12 | [evidence](evidence/v3-display.json) |
| V3 isolated startup/installer regressions | 17 | [evidence](evidence/v3-startup.json) |
| Real same-user CPU/RAM/I/O workload checks | 8 | [evidence](evidence/processes-live.json) |
| Installation and real SSH integration | 37 | [evidence](evidence/integration.json) |

The 94 unit/regression tests include 50 new V3 cases. The eight live checks and 37 integration checks are separate groups. Installation subchecks are already included in the integration count, not counted twice.

## Reproduced V2 defects and corrections

**Process starvation:** V2 collected its process snapshot after optional system, session and service probes. The supplied capture explicitly reports that the budget expired first. V3 performs its single `ps` observation first in a 200 ms process allowance within the existing 400 ms overall allowance. `ps` itself remains bounded to at most 150 ms. I/O collection stops at its allowance; CPU/RAM ranking completes from the captured rows. A regression invokes real deliberately slow provider commands and confirms that actual processes were collected before their timeouts. No production sampling sleep, daemon or persistent cache was added.

**Session column shifts and duplicates:** tests reproduce `user sshd pts/1 Dec 2 HH:MM (host)`, ISO dates, absent logind TTY, graphical seat/display records, current SSH fallback and separate shared-account sessions. Records are merged one-to-one using terminal identity or matching login time/source metadata. Explicit different years remain distinct. No-PTY sessions retain their multiplicity. Malformed provider rows are reported as partial, not converted into invented sessions. Addresses in fixtures use documentation ranges; the supplied private terminal log is not included in this repository.

**Mountpoint clutter:** only root filesystem usage is retained. Whole-device capacity comes from kernel sysfs sector counts, with partitions, firmware pseudo-filesystems, loop/RAM/software-mapped devices, empty media and hidden NVMe path devices excluded. Tests cover SATA, NVMe, guest block devices, MMC, a 4K logical sector device, invalid sizes, overflow, missing attributes and unmounted drives. `Root /` usage is independent of whole-disk capacity. Hardware RAID and VM backing drives cannot be resolved from this inventory; names are OS-visible whole devices. This execution environment exposes no live `/sys/class/block` tree, so inventory qualification uses synthetic sysfs fixtures.

**Empty panels:** unavailable optional process, service, update and history observations create no empty headings or dash rows. Known zero CPU/I/O or cached update counts remain valid observations. Required service failures/unknown states remain explicit. Provider reasons move to `--profile`/`--doctor`; hidden means unavailable or absent, not healthy. Service state values are validated before terminal rendering.

**Profile integration and Fastfetch:** the installer recognizes Debian 13's `run-parts` profile dispatch without demanding a trailing slash. It preserves the earlier explicit source line in the notes. Nonstandard profiles get an exact owned fallback. `--doctor` finds references in known startup files without executing or printing their contents. Fastfetch suppression is an explicit install option, with an undo option; normal local calls and noninteractive commands remain unaffected. This mechanism does not intercept absolute paths, `command`/`env` bypasses, aliases/redefinitions, arbitrary indirect scripts, or pre-shell/PAM calls.

## Lifecycle and SSH evidence

All installation writes occurred inside private `bwrap` system directories and a user namespace. Tests cover fresh install, reinstallation, previous runtime/profile backups, exact-byte replacement, ownership/mode, uninstall, preserving unrelated text including a missing final newline, changed/duplicate owned blocks, symlinks, invalid syntax, old package ownership/digests and failed service retirement. A fault injection after runtime publication verifies the explicit partial-change error and recovery backup. File replacement is atomic per path; the multi-file installation is not an atomic transaction. Real-host profile files were not changed.

An ephemeral loopback OpenSSH server verified independent interactive connections, exactly one greeting each, caller shell-state preservation, current-session fallback, quiet local and nested shells, quiet ordinary and forced-TTY commands, `TERM=dumb`, `NO_COLOR`, and byte-exact SFTP and legacy SCP round trips. The server used `UsePAM=no`; actual workshop PAM integration is unverified. Legacy service retirement calls are mocked because this environment is not a systemd PID 1 host.

Five blocked cases: two ControlMaster cases could not create their Unix control socket; `rsync`, `tmux` and `screen` were unavailable. ShellCheck was unavailable. `strace` was installed but `PTRACE_TRACEME` was denied, so no process-spawn or syscall count is claimed.

## Actual terminal previews

The shipped Bash file was executed in real pseudo-terminals; original ANSI bytes are retained. The PNG renderer uses those terminal cells, a bundled font and fixed dark/light ANSI palettes. The main fixture and light preview, plus the live workload preview, were visually inspected. Header and full-width dividers align to the same two-cell margin and 76-cell content width at 80 columns. There are no unsupported glyphs, non-SGR control sequences or lines wider than the terminal.

| Capture | Rows including final cursor | Scrolled rows | Largest line, cells |
|---|---:|---:|---:|
| workshop-40x25 | 62 | 37 | 39 |
| workshop-80x25 | 45 | 20 | 78 |
| workshop-80x50 | 45 | 0 | 78 |
| workshop-120x50 | 45 | 0 | 118 |
| workshop-160x50 | 45 | 0 | 158 |
| workshop-80x50-ascii | 45 | 0 | 78 |
| workshop-80x50-plain | 45 | 0 | 78 |
| live-80x50 | 33 | 0 | 78 |

The 80×50 fixture fits with five rows remaining; no prompt was added by the capture harness. Narrow 25-row previews are the actual final viewport with natural scrolling, and full transcripts preserve earlier rows. A real server with more sessions or devices can require more than 50 rows; observations are not silently discarded to fit a screenshot.

Fixture output is visibly labelled **SIMULATED**, and can be reproduced byte-for-byte. The live capture is from this execution environment, not Interactive. Its real workload used a CPU loop with 16 MiB resident allocation and one 16 MiB regular-file write followed by an idle hold. It confirms real counters, not sustained device bandwidth. Scratch file and child cleanup both passed. The live capture took 118.438 ms in that individual run.

## End-to-end timing and stages

Environment: Debian 13, Linux 6.18.64, Bash 5.2.37, Python 3.12.16 for development tools, x86_64, Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz, 9 visible logical CPUs, ordinary UID 1000. The benchmark started with 3 visible processes. This is a small process namespace, not a workshop-host performance prediction. It differs from the V2 qualification environment, so their historical timings are not an A/B comparison.

| Measurement | Observed milliseconds |
|---|---:|
| First recorded PTY invocation | 103.342 |
| 100 ordinary-user PTY runs, median | 115.380 |
| Same runs, P95 / P99 | 144.244 / 162.130 |
| Same runs, minimum / maximum | 90.596 / 180.349 |
| 10 paired SSH connections, with MOTD median | 203.620 |
| 10 paired SSH connections, without MOTD median | 114.991 |
| Median paired added SSH time | 91.817 |

Twenty separate profiled invocations measured the stages below. These are not the same sample as the 100-run end-to-end distribution, and medians need not add to the median total.

| Stage | Median ms | P95 ms |
|---|---:|---:|
| processes | 20.567 | 27.180 |
| capabilities | 4.566 | 7.015 |
| system | 30.187 | 42.551 |
| network | 5.338 | 8.868 |
| filesystems | 5.170 | 7.314 |
| sessions | 16.815 | 21.722 |
| services | 11.479 | 23.633 |
| history_updates | 0.264 | 0.853 |
| render | 4.758 | 9.563 |

The PTY measurement includes launch, execution, exit and output drain; it excludes network authentication and client drawing. The SSH comparison includes a fresh local authenticated connection to the first prompt and exit. No caches were dropped. PNG rendering is excluded from runtime timing. Memory measurements retain the harness launch floor and are not labelled pure Bash memory use.

The 1,000-process fixture's five-run median was **424.368 ms**; 4,096 processes took **1131.792 ms**. Separate coverage observations were `I/O coverage 210/1000; collection budget reached` and `I/O coverage 208/4096; collection budget reached`. Coverage varies with scheduling. These cases demonstrate that the cooperative 400 ms collection allowance is **not a hard total-runtime limit**: ranking already-captured CPU/RAM rows and rendering continue after optional I/O stops. Kernel/filesystem stalls can also exceed shell timeouts.

See [benchmark-results.md](benchmark-results.md) and `evidence/benchmark.json` for distributions, paired native-upstream comparison, raw samples and limitations. The native EXT-IT baseline has fewer features and is compared with the same isolation wrapper; it is not presented as a like-for-like product benchmark.

## Scope and release integrity

Designed for Linux with Bash 4+, GNU utilities and procps; executed here on Bash 5.2/Debian 13 only. Other platforms remain unverified. Optional systemd, logind and update-notifier providers can be absent. Debian 13's missing traditional `last` provider and an absent update cache are hidden by default and explained by diagnostics; this release does not add a `wtmpdb` provider or run package refreshes.

I/O visibility remains constrained by Linux permissions and PID namespaces. The automatic hook never elevates privileges. The real workload check is same-UID; cross-UID privileged collection is not established. CPU and storage rates are labelled lifetime averages, not recent sampling-window values.

Release assets are built from the committed `standalone/` tree, with deterministic ZIP metadata and an internal SHA-256 manifest. The publisher rechecks the runtime hash and regression tests, reproduces the 80×50 ANSI bytes and decoded PNG pixels, creates an explicit commit-bound tag, uploads a draft prerelease, downloads and verifies every asset, checks the tag again, then publishes. It refuses to overwrite an existing release. Publication results are available in the repository's Actions run and release metadata.
