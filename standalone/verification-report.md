# Workshop MOTD 3.0.0-rc.2 — verification report

Qualified **2026-12-02 UTC / AEDT** in the isolated execution environment described below. This release covers the requested variable process sections, uncapped sessions, actionable fallback commands and measured performance refinements. Interactive's workshop host was not accessed.

Final runtime SHA-256:

```text
b87765dbc846ed8e38dcf957c247635a889d7e64c787660becb0662fe52cef76
```

## Result

**175 checks passed, 0 failed, and 5 integration checks were blocked by the environment.** Blocked checks are not counted as passes. Runtime and test source hashes remained unchanged throughout the final qualification. The same runtime hash identifies the final benchmark and terminal captures.

| Group | Passed | Blocked | Evidence |
|---|---:|---:|---|
| Runtime contracts | 28 | 0 | [record](evidence/runtime.json) |
| Process collector fixtures | 28 | 0 | [record](evidence/processes.json) |
| V3 collector/session regressions | 20 | 0 | [record](evidence/v3-collectors.json) |
| V3 display/storage/service regressions | 12 | 0 | [record](evidence/v3-display.json) |
| V3 isolated startup/installer regressions | 17 | 0 | [record](evidence/v3-startup.json) |
| Adaptive rows and actionable fallbacks | 17 | 0 | [record](evidence/adaptive.json) |
| System CPU collection regressions | 8 | 0 | [record](evidence/system.json) |
| Real same-user CPU/RAM/I/O workload checks | 8 | 0 | [record](evidence/processes-live.json) |
| Installation and real SSH integration | 37 | 5 | [record](evidence/integration.json) |

There are 130 unit/regression tests, eight live workload checks and 37 installation/SSH integration checks. This is 36 additional regression checks over RC1. Installation subchecks are already included in the integration total. Bash syntax validation also passed. The tests ran as ordinary UID 1000; permission fixtures were not skipped by running as host root. See [qualification.json](evidence/qualification.json) and the matching `final-test-*.log` files for executed commands, versions, boundaries and per-suite results.

## RC2 behaviour and boundary coverage

| Input or condition | Verified result |
|---|---|
| One, two or three observed processes; default maximum three | Exactly that many rows per available metric, without whole placeholder rows |
| More candidates than the configured limit | Independently ranked CPU, RAM and combined I/O leaders; limits 1, 2, 3 and 10 checked |
| Strongest candidate last; equal-score candidates | Late leaders retained; ties have stable lower-PID ordering |
| CPU/RAM sections of different lengths | Paired panel uses only the longer actual row count |
| Missing snapshot, deliberately timed-out snapshot, or successful empty snapshot | Empty tables/headings omitted; concise command hint; no automatic viewer execution |
| Known zero CPU/I/O counters | Zero remains a real row, not unavailable data |
| Unreadable or partial I/O | Valid CPU/RAM retained; readable I/O subset labelled with coverage; inspection hint offered |
| All eight CPU/RAM/I/O enable combinations | Disabled metric rankings and hints skipped |
| Zero, one, two, three or 30 sessions with process limit one | All available session rows retained; empty sources distinguished from unavailable providers |
| Unusual terminal widths and colour capabilities | Width-safe text, shared header/divider geometry, ASCII/plain/NO_COLOR/dumb-terminal fallbacks |
| Huge width integers; decimal leading-zero or reversed thresholds | Validated before arithmetic; rejected CLI values or documented safe configuration defaults |
| Missing CPU model/count files; sparse CPU IDs; empty model fields | First nonempty model and kernel count retained; full cpuinfo fallback remains |
| Hardware section disabled | CPU source files are not opened, verified with blocking FIFO fixtures |
| Missing process status or changed PID birth ticks | Quiet unknown owner or rejected raced record, preserving identity checks and numeric guards |

The process maximum is a display/ranking limit, not permission to inspect only the first few PIDs. CPU/RAM still consider every valid row from the one captured `ps` observation. I/O is ranked over the readable subset reached within its allowance. Sessions are never limited by `TOP_COUNT`.

RC1's session-format, conservative deduplication, whole-disk inventory, required-service state, startup inspection, profile ownership and migration regressions were rerun. Root filesystem usage remains independent from whole-disk capacity. Systemd state describes a unit, not a network connection or drive-health test. Optional unknown providers do not become healthy or zero.

## Lifecycle and SSH scope

Installer writes ran inside private `bwrap` system directories and a user namespace, with the host root read-only. Tests cover fresh/repeated installation, exact runtime bytes and root:root/0644 mode, prior-file backups, uninstall, unrelated profile text, missing final newlines, edited/duplicate owned blocks, symlinks, invalid syntax, earlier-package digests and service-retirement failure. A fault injection verifies the explicit partial-change report after runtime publication. Each file replacement is staged; the combined runtime/profile update is not an atomic multi-file transaction.

An ephemeral loopback OpenSSH server verified independent interactive logins, one greeting each, caller shell-state preservation, quiet local/nested shells, quiet ordinary and forced-TTY remote commands, current-session fallback, dumb terminals, `NO_COLOR`, and byte-exact SFTP and legacy SCP transfers. It used `UsePAM=no`: actual workshop PAM integration remains unverified. Legacy installer service-retirement calls are mocked; the real SSH protocol is exercised.

Five checks remain blocked: two ControlMaster cases could not create their Unix control socket, and rsync/tmux/screen were unavailable. ShellCheck was also unavailable. `strace` was denied `PTRACE_TRACEME`, so no fork/syscall count is claimed. The same-user live CPU/RAM/I/O children and 16 MiB scratch file were bounded and cleaned up; this does not establish cross-UID visibility or sustained device bandwidth.

## Actual terminal previews

The delivered Bash file ran in real pseudo-terminals. Original ANSI bytes, full text, final screen text and fixed-palette PNG rasterizations are retained. Main dark/light, one-row, two-row, missing-snapshot and bounded-live images were visually reviewed; [visual-review.json](evidence/visual-review.json) binds observations to image hashes. At 80 columns, the main header and full dividers share a two-cell left margin and 76-cell content width. The renderer rejects unsupported glyphs and unsupported terminal controls rather than silently correcting them.

| Capture | Rows including final cursor | Scrolled rows | Largest line, cells |
|---|---:|---:|---:|
| workshop-40x25 | 62 | 37 | 39 |
| workshop-80x25 | 45 | 20 | 78 |
| workshop-80x50 | 45 | 0 | 78 |
| workshop-120x50 | 45 | 0 | 118 |
| workshop-160x50 | 45 | 0 | 158 |
| workshop-80x50-ascii | 45 | 0 | 78 |
| workshop-80x50-plain | 45 | 0 | 78 |
| live-80x50 | 30 | 0 | 78 |
| rows-0-80x50 | 28 | 0 | 78 |
| rows-1-80x50 | 39 | 0 | 78 |
| rows-2-80x50 | 42 | 0 | 78 |
| rows-3-80x50 | 45 | 0 | 78 |

The main 80×50 fixture uses 45 rows including the final cursor and does not scroll. No prompt is added by the harness. The cardinality variants retain default `TOP_COUNT=3` while changing actual observations. Variant zero deliberately removes the process snapshot and has known zero sessions; independent tests separately cover a successful empty process snapshot. Fixture digests and their runtime hash are in each variant report. All simulated previews visibly say **SIMULATED**.

The live image is from the execution environment, not Interactive. It uses a CPU loop with a 16 MiB resident allocation and one 16 MiB regular-file write followed by an idle hold; its values are real lifetime accounting. Its individual capture took 104.421 ms. Small viewports can scroll naturally, and large session/device counts can exceed 50 rows. Full transcripts retain earlier output; no session is discarded to make a screenshot fit. Terminal palettes/fonts can change exact colours and glyph shapes.

## End-to-end performance

Environment: Debian GNU/Linux 13 (trixie), Linux 6.18.64, Bash 5.2.37, x86_64, Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz, 9 visible logical CPUs; ordinary UID 1000. Python 3.12.16 is development tooling only. The final benchmark began with 2 visible processes. This small process namespace is not a performance prediction for the workshop EPYC host.

| Measurement | Observed milliseconds |
|---|---:|
| First recorded PTY invocation | 94.901 |
| 100 ordinary-user PTY runs, median | 77.739 |
| Same runs, P95 / P99 | 90.566 / 131.918 |
| Same runs, minimum / maximum | 66.659 / 140.399 |
| Ten paired SSH connections, with MOTD median | 166.163 |
| Ten paired SSH connections, without MOTD median | 94.028 |
| Median paired added SSH time | 71.933 |

Twenty separate profiled invocations measured these stages. Stage medians do not add to a separately measured wall-time median.

| Stage | Median ms | P95 ms |
|---|---:|---:|
| processes | 14.074 | 16.182 |
| capabilities | 3.756 | 4.388 |
| system | 9.911 | 12.506 |
| network | 4.239 | 4.819 |
| filesystems | 4.018 | 5.110 |
| sessions | 11.372 | 14.997 |
| services | 9.234 | 12.397 |
| history_updates | 0.220 | 0.390 |
| render | 3.575 | 4.517 |

The PTY timing includes launch, runtime execution, exit and output drain; it excludes network authentication, client drawing and PNG rendering. The SSH measurement includes a fresh local authenticated connection to the first prompt and exit. Caches were not dropped. Memory values retain the measurement harness launch floor and are not labelled pure Bash memory use.

The final 1,000-process fixture's five-run median was 382.384 ms; the 4,096-process fixture was 985.390 ms. Separate observations were `I/O coverage 217/1000; collection budget reached` and `I/O coverage 223/4096; collection budget reached`. Counts vary with scheduling. The default 400 ms collection budget and 200 ms process allowance are **cooperative, not hard end-to-end deadlines**. Captured CPU/RAM rows still need ranking and output needs rendering after optional I/O stops. Kernel/filesystem stalls also prevent an unconditional shell-level runtime ceiling.

[RC2 paired comparisons](evidence/rc2-comparison.md) distinguish a whole-script RC1/RC2 comparison from collector-only and CPU-parser experiments. They include the first inconclusive optimization attempt, raw observations, exact source hashes and reproducible tools. The live 1/2/3 maximum comparison does not establish a speed advantage for choosing one. Large synthetic lists benefit more from reduced ranking work; their intentionally ascending RSS order is a stated boundary, not a claim about typical workshop processes. The native EXT-IT baseline in [benchmark-results.md](benchmark-results.md) has fewer features and is not a like-for-like product benchmark.

## Code size and maintainability

| Source measure | RC1 | RC2 |
|---|---:|---:|
| Complete runtime, bytes | 82,169 | 84,426 |
| Complete runtime, lines | 1,511 | 1,553 |
| Before embedded licence, bytes | 70,426 | 72,683 |
| Embedded Apache licence, bytes | 11,743 | 11,743 |

The complete script grew by 2,257 bytes and 42 lines. Unused state and duplicated rendering logic were removed, but validation, hints and explicit ranking cutoffs outweighed those deletions. The unchanged licence, terminal sanitisation, process-identity checks and ownership/backup logic remain. The installed artifact is still one Bash file with inline defaults; it uses ordinary utilities and a protective subshell, so one file does not mean one operating-system process. Test and preview tooling is not installed or executed at login.

## Release integrity and limits

Designed for Linux/Bash 4+ with GNU utilities and procps; actually exercised here on Debian 13/Bash 5.2 and the recorded OpenSSH version. Other distributions, Bash versions, architectures, workshop PAM setup and privileged cross-UID collection remain unverified. CPU/I/O remain lifetime averages; RAM is current RSS. Optional systemd/logind/update-notifier providers can be absent. Traditional `last` is optional and no wtmpdb provider was added. Update counts come only from an existing local cache.

Release assets are built from committed `standalone/` source with fixed ZIP metadata and an internal SHA-256 manifest. Automation rechecks the runtime and portable regression suites, reproduces canonical 80×50 ANSI bytes and decoded PNG pixels, binds the tag to the verified commit, uploads a draft prerelease, downloads/checks every asset, verifies the tag again and publishes. It refuses to overwrite an existing release. Publication evidence is the repository Actions run and release metadata. The runtime and complete source package retain EXT-IT provenance and Apache-2.0 attribution.
