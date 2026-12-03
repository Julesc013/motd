# V4 verification record

> **Historical RC1 record.** This document describes `workshop-v4.0.0-rc.1` and the source hashes recorded below. For the requested stable presentation changes and fresh qualification, see [STABLE-4.0.0.md](STABLE-4.0.0.md). The historical measurements are retained unchanged.

Qualification date: **3 December 2026 AEDT / 2 December 2026 UTC**.

The qualified Python runtime is [workshop-motd.py](workshop-motd.py), SHA-256:

```text
a9a56c9461607c8c578c829e07555e766f2de611c6ab5b26144bf8a71e1bc1cd
```

**Result:** all 116 unittest methods passed under each of three actual Python
interpreters; the separate real OpenSSH harness passed 18 checks and recorded
five blocked checks. The main workshop fixture preserves the released V3 RC2
terminal output byte for byte. These results qualify the stated source and test
environment; they do not establish performance or integration on Interactive's
physical workshop machine, which was not accessible during this work.

## 1. Evidence and count accounting

| Evidence | Observed result | Primary record |
| --- | --- | --- |
| Python 3.8.20 | 116 methods passed; exit 0 | [Full log](evidence/tests-python-3.8.20.txt) |
| Python 3.12.16 | 116 methods passed; exit 0 | [Full log](evidence/tests-python-3.12.16.txt) |
| Python 3.13.5 | 116 methods passed; exit 0 | [Full log](evidence/tests-python-3.13.5.txt) |
| Interpreter matrix | Same frozen runtime; no source changes during execution | [Matrix metadata](evidence/tests-matrix.json) |
| Real OpenSSH | 18 passed; five blocked | [Checks, versions and raw timings](evidence/integration-ssh.json) |
| Installed-file inventory | Two new active files; byte-identical reinstall; zero active files after uninstall | [Before/after file comparison](evidence/installation-file-count.json) |
| Reproducible terminal gallery | 13 PTY captures, producing 20 PNGs | [Gallery index](examples/gallery-report.json) |
| Process-load qualification | Separate full-runtime workload and timing evidence | [Benchmark report](BENCHMARKS.md) |

There are **116 distinct unittest methods**, executed three times: 348 method
executions. This is not 348 independent scenarios. The golden-output method has
30 terminal subcases, and several other methods have multiple inputs; those
assertions are already included in the 116-method count. The gallery and SSH
checks are reported separately rather than added to an inflated unit-test total.

The methods are distributed as follows:

| Suite | Methods | Main scope |
| --- | ---: | --- |
| [test_core.py](tests/test_core.py) | 27 | System data, resources, services, provider deadlines and configuration validation |
| [test_processes.py](tests/test_processes.py) | 26 | Ranking, process races, ownership, numeric limits and missing observations |
| [test_presentation.py](tests/test_presentation.py) | 23 | Session reconciliation, adaptive rows, terminal capabilities and exact RC2 output |
| [test_management.py](tests/test_management.py) | 40 | Install/migration/uninstall, ownership, rollback and actual interactive Bash gates |

The matrix ran on Linux 6.18.64, x86-64, glibc 2.41. It used actual CPython
3.8.20, 3.12.16 and 3.13.5 executables, not grammar-only compatibility checks.
Functional support for the oldest interpreter is a compatibility result, not a
recommendation to replace a maintained distribution Python with an older build.

The six private interactive-Bash cases within the management suite install a
private copy of the environment's system Python. Consequently, each matrix run
tests management logic in that run's interpreter, while those isolated login
subprocesses run the system Python. The independent real SSH evidence identifies
that installed interpreter as Python 3.13.5; it does not claim SSH deployment
coverage under every interpreter in the matrix.

## 2. Presentation compatibility and previews

The reference is V3 RC2 commit
`66fd1b86cf2bc0bda28cdae70966322ef9058cd9`, whose Bash runtime SHA-256 is
`b87765dbc846ed8e38dcf957c247635a889d7e64c787660becb0662fe52cef76`.
The [golden manifest](tests/golden/manifest.json) identifies the reference and
the hashes of all 30 captured ANSI transcripts.

The production Python executable is launched in a real pseudo-terminal at
widths **10, 20, 40, 60, 79, 80, 81, 120, 160 and 500**, in colour/Unicode,
plain/Unicode and colour/ASCII modes. Each captured byte sequence is compared
with its RC2 reference. This includes whitespace, margins, line breaks, colour
escapes, clipping and divider placement. Width 500 still respects the default
maximum dashboard width; it is not a request to stretch every row to 500 cells.
These 30 comparisons passed within each of the three matrix runs.

The [preview README](examples/README.md) and capture reports distinguish
simulated workshop observations from live observations. PNGs are deterministic
renderings of captured terminal cells using the bundled font and ANSI palette;
they are not fabricated screenshots of Interactive's server. A different
terminal theme can map the same ANSI colour codes to different RGB colours.

| 80×50 fixture | Rows including final cursor | Interpretation |
| --- | ---: | --- |
| [Canonical workshop](examples/workshop-80x50.png) | 45 | Default three leaders per metric; fits without scrolling |
| [Zero items](examples/zero-items/zero-items-80x50.png) | 28 | No dummy process/session rows; actionable process hint |
| [One item](examples/one-item/one-item-80x50.png) | 39 | One observed process and one session |
| [Two items](examples/two-items/two-items-80x50.png) | 42 | Two observed processes and two sessions |
| [Three items](examples/three-items/three-items-80x50.png) | 45 | Three observed processes and three sessions |
| [150 sessions](examples/many-sessions/many-sessions-80x50.png) | 192 | All sessions emitted; 142 rows scroll out of the viewport |

The many-session PNG shows the final 50-row viewport. Its complete
[text](examples/many-sessions/many-sessions-80x50.full.txt) and
[ANSI transcript](examples/many-sessions/many-sessions-80x50.ansi) retain all
150 records. This intentional scroll verifies that the process maximum does not
truncate current sessions. Similarly, the verbose default needs 62 rows at
40×25 and 45 rows at 80×25, so those short screens scroll. Logical line width is
checked independently of viewport height.

The main gallery contains seven canonical captures, four adaptive-count
captures, one many-session capture and one live capture: 13 captures in total.
Light-theme variants reuse the corresponding captured bytes, bringing the PNG
count to 20. Benchmark-specific loaded captures have their own reports and are
not included in this gallery count.

## 3. Collector and failure behavior

The tests exercise the production collector functions against explicit fixture
trees and deliberately faulty providers. Covered boundaries include:

- CPU, RAM and read/write-sum ranking; top-one agreement with top-three; stable
  ascending-PID tie breaking; zero readable I/O retained as a valid observation.
- CPU values above 100% for processes using more than one logical CPU; integer
  arithmetic with unsigned 64-bit I/O values and subsecond ages; negative,
  malformed and oversized input rejected instead of becoming healthy zeros.
- Process disappearance, unreadable `stat`/`io`, invalid I/O fields, unavailable
  procfs, PID identity changes, missing passwd entries and malformed UID records.
  Owner reads are limited to distinct retained winners, and a changed process
  identity cannot acquire the replacement process's owner name.
- Control characters, Unicode and unusual process names, including characters
  that could otherwise confuse `stat` parsing or terminal geometry.
- Pre-expired budgets, expiry during owner lookup, distinct process/overall
  allowances, disabled timeouts and disabled collectors. Disabling a collector
  prevents its corresponding provider work.
- Probes longer than the former 150 ms allowance, probes capped by remaining
  time, commands skipped after budget exhaustion, and timed-out descendants
  that otherwise keep an output pipe open.
- Strict numeric/boolean configuration validation, unknown or missing setting
  keys, schema enforcement after inline edits, and refusal to silently combine
  display options with management actions.
- Separate filesystem consumption and whole-disk capacity, partition/virtual
  device filtering, unavailable network observations, one batched service query,
  alias deduplication and explicit missing required services.

The default overall allowance is 2000 ms; the default process allowance inherits
it. The 400 ms and lower latency goals are performance targets, not a hidden
cutoff. Deadline checks are cooperative for local reads and bounded for child
commands; they do not guarantee that every kernel operation or storage stall
can be interrupted exactly at two seconds.

The retained metric definitions are deliberate. CPU and I/O rates are lifetime
averages; RAM is the reported resident set at observation time. They are not an
interval-sampled activity meter. Linux documents `utime`, `stime`, start time
and RSS in process `stat`; its `read_bytes` and `write_bytes` account storage
activity with specific writeback/cancellation caveats. Therefore the tests do
not equate a process's reported rate with physical disk throughput at one exact
instant. See the kernel's [process fields and I/O accounting documentation](https://docs.kernel.org/filesystems/proc.html).

Fixture correctness is distinct from a globally atomic live snapshot. Processes
continue running while the directory is scanned, and visibility depends on the
logged-in account and procfs policy. Coverage/partial-state labels and numeric
owner fallback are tested; neither fixture success nor a fast scan proves that
an unprivileged account can see every other account's I/O.

## 4. Sessions and actual SSH behavior

Session tests cover traditional and systemd-style `who` formats; missing logind
TTYs; graphical seats; repeated users and hosts; minute/year mismatches;
one-to-one reconciliation; no-PTY multiplicity; malformed rows; closing/greeter
sessions; XDG linking; and the current SSH fallback when providers are absent.
An unavailable provider is distinguished from a successful empty result.
All reported current sessions are retained independently of `TOP_COUNT`.
This is not a claim that unavailable or permission-restricted providers can
reveal sessions they do not report.

The real OpenSSH harness used ephemeral keys and a loopback server inside
private user/PID/UTS namespaces. System configuration changes were confined to
private mounts, and test directories and private keys were removed afterward.
The recorded server/client environment was OpenSSH 10.0p2 Debian-7+deb13u4 and
OpenSSL 3.5.9. The SSH server used **`UsePAM=no`**.

Passing checks establish that ordinary remote commands, forced-TTY remote
commands, local terminals and non-Bash sourcing do not receive the greeting;
interactive SSH logins receive it once; nested shells do not repeat it;
caller shell state is preserved; current-session fallback appears; `TERM=dumb`
and `NO_COLOR` work; and SFTP plus legacy SCP round trips preserve binary bytes.
Separate private interactive-Bash tests verify optional Fastfetch suppression
and the `command fastfetch` bypass.

| Blocked check | Reason | Status |
| --- | --- | --- |
| Two ControlMaster login cases | Environment denied Unix control-socket creation before the remote session began | Not qualified |
| rsync integration | Program unavailable | Not qualified |
| tmux integration | Program unavailable | Not qualified |
| screen integration | Program unavailable | Not qualified |

These five cases are explicitly recorded as blocked, never counted as passes.

## 5. Installation, ownership and recovery

The [file-count evidence](evidence/installation-file-count.json) compares every
regular file in the private test root before and after a real CLI install.
Exactly two active files were created: `/usr/local/bin/workshop-motd.py` with
mode 0755 and `/etc/profile.d/workshop-motd.sh` with mode 0644. The existing
standard-dispatch profile was unchanged. Reinstallation was byte-identical;
uninstallation removed both active files.

Recovery backups are inactive copies under `/var/backups/workshop-motd`.
The uninstall proof retained the two originals and a recovery README; these are
not additional runtime dependencies and are never sourced during login.
A nonstandard profile may receive a validated owned dispatch block, and explicit
Fastfetch suppression may add its validated prelude to the existing profile.

Management tests verify RC2 literal-setting migration, the new default budgets,
customization preservation, exact owned-block matching, duplicate/edited block
refusal, foreign/modified runtime refusal, symlink and writable-file refusal,
unknown-setting refusal, non-executing inspection, concurrent-change detection
and rollback after an injected publication failure. Existing unrelated startup
text, including a missing final newline, survives the supported transitions.

The installed integrity comment checks code outside the editable defaults
block; it is an ownership/drift check, **not a publisher signature**. Code
changes outside that block require review rather than silent replacement.
Publication uses complete staged files and atomic replacement per file.
Ordinary failures attempt rollback, with recovery copies retained; there is no
claim of crash-atomic publication across the runtime, hook and profile.

Production installation also requires the resolved Python interpreter and every
parent directory to be root-owned and not group/other-writable; setuid/setgid
interpreters are refused. A user-controlled virtualenv executable therefore
cannot silently become the global login hook's interpreter. The isolated SSH
harness uses a private copy of system Python with valid namespace ownership;
production trust checks are not relaxed for that test.

## 6. Performance evidence and its limits

The SSH harness measured ten alternating pairs of fresh authenticated
connections, from client launch through session exit after the first prompt:

| Measure | Observed median |
| --- | ---: |
| Complete connection with MOTD | 140.39 ms |
| Complete connection without MOTD | 88.13 ms |
| Paired added duration | 52.99 ms |

The paired statistic is the median of each pair's difference, not the difference
between the two displayed medians. This small sample includes authentication,
PTY and shell costs and shared-environment noise. It is not a tail-latency
guarantee, a cold-cache study or a large-process benchmark.

Large populations, actual created/visible process counts, CPU and memory loads,
bounded scratch I/O, rank/coverage observations, component profiles, top-one
versus top-three timing and full-runtime latency are documented separately in
[BENCHMARKS.md](BENCHMARKS.md). Use that report's final-source evidence and
limitations; do not substitute exploratory or earlier-source runs for the
qualified runtime.

## 7. Explicitly unqualified deployment conditions

No actual Interactive workshop host was accessed. The evidence does not verify
that host's PAM configuration, authentication policy, terminal emulator, disk
firmware or storage performance. Real OpenSSH was exercised, but the Debian 13
PAM login stack was not. A usable systemd bus was unavailable in the preparation
environment; successful systemd service/session responses are fixture-tested,
and unavailable-provider behavior is exercised live.

No physical block-device I/O result is asserted from the bounded scratch-file
load. No raw disk was modified. Cross-UID visibility, other procfs restrictions,
Windows, macOS, non-Linux systems and non-Bash automatic login integration were
not qualified. The safe early return when another shell sources the hook is
tested; that does not make that shell an automatic dashboard target.

## 8. Reproducing the checks

Run from this `python` directory as an ordinary user. The runtime needs no
third-party Python packages. Full private-login qualification additionally
needs Bash, bubblewrap with usable user namespaces, OpenSSH client/server tools
and SCP. The stress harness needs `cc` or `gcc` solely to build its temporary
workload generator; the installed runtime has no compiler dependency.

Check the runtime identity and run the complete suite:

```bash
sha256sum workshop-motd.py
python3 -I -S -B -m unittest discover -s tests -v
```

Run the same suite with actual installed interpreters and retain fresh logs
without overwriting the release evidence:

```bash
python3 -I -S tools/test_matrix.py \
  --python /path/to/python3.8 \
  --python /path/to/python3.12 \
  --python /path/to/python3.13 \
  --out evidence/local-matrix
```

Replace those three paths with real executables; unavailable interpreters are
not replaced by syntax emulation. A missing bubblewrap capability or running
as root can cause explicitly reported unit skips; inspect the log, not only
the exit status, before comparing a local run with the zero-skip release run.

Reproduce real SSH checks and the presentation gallery:

```bash
python3 -I -S tools/test_ssh.py --out evidence/local-ssh/integration-ssh.json
python3 -I -S tools/build_previews.py --out examples/local-gallery
```

For just the requested canonical 80×50 preview:

```bash
python3 -I -S tools/capture.py \
  --fixture tests/fixtures/workshop --size 80x50 --out examples/local-80x50
```

Compare fixture ANSI bytes and their hashes; live process names, addresses,
sessions and resource values are expected to differ between machines. Consult
[BENCHMARKS.md](BENCHMARKS.md) for the bounded stress commands and interpretation
of process counts, timeout coverage and physical-I/O limitations.
