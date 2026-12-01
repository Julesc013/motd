# Workshop MOTD 2.0.0 — verification report

Qualified on **2026-12-01 UTC / 2026-12-02 AEDT**, in the preparation environment. Interactive's actual workshop host was not accessed.

Final runtime SHA-256:

```text
9f0ff94ca6942a8ced9860c537c7544f2b792197a17ef5c756cfc8a4542527c9
```

## Result

**89 automated checks passed, with no recorded failures. Five integration checks were explicitly blocked.** The preview matrix, bounded live capture and timing distributions were also completed. Blocked and unavailable checks are not counted as passes.

| Group | Passed | Evidence |
|---|---:|---|
| Complete runtime contracts | 26 | `evidence/runtime.json`; `tests/test-runtime.py` |
| Process collector fixtures | 18 | `evidence/processes.json`; `tests/test-processes.py` |
| Actual same-user CPU/RAM/I/O workload checks | 8 | `evidence/processes-live.json` |
| Installation, migration, shell and real SSH integration | 37 | `evidence/integration.json`; `tests/test-integration.py` |

The installer/integration group includes **20 lifecycle checks**. The process fixture tests extract the collector functions from the delivered single file; they exercise deterministic data and explicit failure conditions with small test helpers. The live checks independently read real kernel counters. Complete-runtime tests and actual SSH runs cover the surrounding production integration.

The runtime, integration, process summary, benchmark and capture reports name the exact final source hash. The live collector evidence additionally identifies its extracted source hash. The source stayed unchanged during final qualification.

## What was checked

### Layout, data and failure handling

The runtime suite covers shared header/divider geometry, multiple widths, ASCII/plain/dumb terminals, all 30 fixture sessions without truncating the list, shared-account deduplication, graphical logind sessions, absent backends, missing memory, missing MemAvailable, unknown versus zero update counts, root tmpfs visibility, missing filesystem data, full long mount paths, systemd aliases, failed versus inactive services, very large RSS values, hostile terminal-control characters and literal printf metacharacters, missing process data, separate timing output, invalid CLI arguments, a real bounded timeout, and decimal configuration with leading zeroes.

Process tests cover independently known CPU/RAM/I/O leaders and units, real zero counters, unreadable counters, malformed or overflowing data, fractional young-process age, near-limit integer arithmetic, alternate clock-tick rates, fresh time near each I/O read, PID reuse before/during collection, disappeared helpers, numeric UID fallback, unusual process names, partial I/O coverage, and disabling I/O without leaving counter/getconf work active.

The actual workload check uses a CPU loop with a 16 MiB resident allocation and a separate process that writes one **16 MiB regular scratch file** and remains alive briefly. It confirms visibility, plausible CPU, RSS allocation, nonzero kernel write accounting, the exact combined-rate sum and a write rate bounded by independently observed process age. It does not write to a device. The initial tmpfs location correctly produced zero block-storage accounting, so the test was moved to a disk-backed workspace file. That correction is recorded in the evidence.

### Real SSH and shell behaviour

An ephemeral loopback OpenSSH server runs in private bwrap system directories. No host SSH configuration or service is changed. The suite verifies two independent interactive SSH logins, exactly one greeting each, the current-session fallback on hosts without utmp/logind records, preservation of the caller's shell settings, suppression in local terminals and nested shells, suppression for ordinary and forced-TTY remote commands, and colour-free output with `TERM=dumb` or `NO_COLOR`.

Actual SFTP and legacy SCP transfer binary test data in both directions and compare the bytes. A non-Bash dash source safely returns. Temporary private SSH keys, directories and children are removed after the test.

### Installation and migration

Tests cover fresh installation, exact installed bytes, root ownership/mode 0644 inside the namespace, repeat installation, repeat removal, preserving pre-existing notices and SSH settings, refusing foreign targets and symlinks, digest/ownership checks for the earlier packages, backup contents, known timer-retirement requests, and installation/removal following migration.

Two significant regressions were found and fixed: a failed syntax check and a failed legacy-service stop could otherwise be followed by publication because Bash's surrounding conditional suppresses implicit `errexit`. Required operations now explicitly stop on failure. Both regressions are exercised in the final suite. Legacy systemctl operations are mocked in this lifecycle test; the environment does not run a real systemd PID 1.

## Actual previews

The program was executed in real pseudo-terminals. Original stdout/stderr bytes are retained as `.ansi`; the included renderer converts those terminal cells into PNGs with a fixed DejaVu Sans Mono font and ANSI palette. These are program-output renderings, not artistic mockups.

| Capture | Total rows including final cursor | Rows scrolled | Largest logical line |
|---|---:|---:|---:|
| 40×25 fixture | 61 | 36 | 39 cells |
| 80×25 fixture | 44 | 19 | 78 cells |
| 80×50 fixture | 44 | 0 | 78 cells |
| 120×50 fixture | 44 | 0 | 118 cells |
| 160×50 fixture | 44 | 0 | 158 cells |
| 80×50 ASCII fixture | 44 | 0 | 78 cells |
| 80×50 plain fixture | 44 | 0 | 78 cells |
| 80×50 live bounded workload | 47 | 0 | 78 cells |

The main, live and light-palette 80×50 images were visually inspected. Header and full divider boundaries align at the two-cell margin and 76-cell content width. CPU/RAM panels and numeric columns align. There are no unsupported glyphs or non-SGR terminal control sequences in the captures. Narrow screenshots are the actual final viewport; preceding rows remain in the accompanying full text and ANSI scrollback.

The workshop fixture is visibly labelled **SIMULATED** and uses deterministic raw command/proc data, not measurements from the company machine. The live capture contains actual preparation-container data and the bounded workloads. Its displayed workload values were 98.5% CPU, 22.7 MiB RSS and 25.0 MiB/s lifetime write average. The writer has one write followed by an idle hold, so this is not a continuous disk-speed measurement. The final live capture took 69.713 ms; a single capture is not a timing distribution. Its children and scratch file were confirmed removed.

Raw captures, source/fixture/PNG hashes and geometry are in `examples/capture-report.json`, `examples/live/capture-report.json`, and `evidence/visual-review.json`.

## Performance

All following numbers are observations on the preparation machine. Its visible CPU was an AMD EPYC 9V45, x86_64, with nine logical CPUs visible and a very small live process namespace. No target-host performance claim is made.

| Measurement | Observed result |
|---|---:|
| First recorded standalone invocation | 54.691 ms |
| 100 ordinary-user PTY runs, median | 46.810 ms |
| Same runs, P95 / P99 | 54.946 / 83.023 ms |
| Same runs, minimum / maximum | 41.721 / 83.837 ms |
| Process-collection stage, median of 20 profiles | 7.896 ms |
| Render stage, median of 20 profiles | 2.765 ms |
| New runtime with bwrap, 20-run comparison median | 54.071 ms |
| Unmodified upstream with identical bwrap setup, median | 93.336 ms |
| 1,000-process fixture, five-run median | 436.549 ms |
| 4,096-process fixture, five-run median | 791.791 ms |

The native upstream comparison has fewer features. Public-IP lookup is disabled; private hosts/nsswitch data prevents DNS lookups. Both compared commands have the same bwrap overhead. First invocation does not mean cold cache: system caches were not dropped. PNG rendering is excluded from runtime timing. The RSS observation includes the Python fork/launch floor and is explicitly qualified using an empty-Bash control; it is not presented as isolated Bash memory use.

The 400 ms cooperative collection budget is **not** a hard total-runtime limit. Large captured process lists continue to incur CPU/RAM ranking and output work after I/O collection stops. The scale fixtures explicitly show partial I/O coverage. One additional coverage capture observed 907/1000 and 1045/4096; coverage varies with scheduling and is not a timing percentile.

### Real SSH overhead

Ten paired, alternating fresh TCP SSH connections were measured from client launch through authentication, the first prompt and immediate exit:

| Variant | Median |
|---|---:|
| MOTD enabled | 129.699 ms |
| MOTD disabled | 81.750 ms |
| Paired added time | 49.677 ms |

These loopback tests used a small isolated PID namespace and `UsePAM=no`. The median paired difference is computed from each pair, not by subtracting the two independent medians. Raw samples and methods are preserved in `evidence/integration.json`. Complete per-stage and benchmark distributions are in `benchmark-results.md` and `evidence/benchmark.json`.

## Explicit limits

- **Two ControlMaster tests blocked:** the environment denied OpenSSH's Unix control socket before a multiplexed remote session could start.
- **Three applications unavailable:** real rsync, tmux and screen integration was not exercised.
- **ShellCheck unavailable:** Bash syntax validation and the described execution tests passed; a ShellCheck pass is not claimed.
- **Tracing denied:** strace could not use `PTRACE_TRACEME`. No exact fork/syscall count is claimed.
- **One executed platform:** Debian 13, Bash 5.2, x86_64, OpenSSH 10.0p2. Other Linux distributions, architectures and Bash releases remain unverified here.
- **No actual host PAM/systemd qualification:** real SSH used `UsePAM=no`; old service retirement was mocked in isolated installation tests. Fixtures exercise logind/systemd parsing and failure states.
- **No cross-UID privilege guarantee:** actual loads were owned by the same ordinary user. A restricted account can have incomplete process/I/O visibility. The runtime reports coverage and does not elevate itself.
- **No target-machine access:** actual machine configuration, service inventory, `/etc/profile` policy and local workload timings need local verification with the delivered commands.

These boundaries do not prevent installation on the intended conventional Bash/Linux setup. They identify what this evidence does and does not establish.
