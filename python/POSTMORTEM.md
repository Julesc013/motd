# V4 Python postmortem

> **Historical RC1 record.** This document describes `workshop-v4.0.0-rc.1` and the source hashes recorded below. For the requested stable presentation changes and fresh qualification, see [STABLE-4.0.0.md](STABLE-4.0.0.md). The historical measurements are retained unchanged.

Qualification date: 2 December 2026 UTC / 3 December 2026 AEDT. Runtime: `4.0.0-rc.1`.

This report concerns the implemented, tested Python runtime. It distinguishes its measured behavior from earlier exploratory scanners, and from behavior that still requires validation on Interactive's workshop machine. The [benchmark report](BENCHMARKS.md) and [verification report](VERIFICATION.md) contain the detailed evidence, raw-file links and reproduction commands.

## Outcome

V4 meets the requested packaging and presentation goals: one Python runtime, one small Bash SSH hook, standard-library dependencies only, and the same default V3 RC2 terminal output. The canonical 80×50 ANSI transcript and PNG are byte-identical to the released reference. All 116 unittest methods pass on real CPython 3.8.20, 3.12.16 and 3.13.5. The real SSH qualification passed 18 checks, with five environmental limitations explicitly recorded rather than passed.

The final stress work includes 1,700 full Python invocations through pipes and 100 colour PTY invocations. Every measured Python invocation exited successfully and completed its process collection without the deadline cutting it short. The largest observed time was 267.41 ms in the deliberately contended single-CPU case. This is evidence that Python is sufficient for the tested workloads; it is not a universal upper bound on future scheduling or kernel latency.

The release keeps the requested priorities: under 50 ms ideal, under 100 ms preferred, 400 ms as the design maximum, and 2,000 ms as the actual default collection allowance. Under 50 ms was achieved at the median in the small-population cases, not in every run. Default top-three medians were 52.48 ms with 1,000 loaded children and 85.45 ms with 4,000. Contending with two busy workers on one CPU raised the median to 165.09 ms. A hard 50 ms guarantee would be an inaccurate description of these results.

The source SHA-256 qualified throughout the final tests is:

```text
a9a56c9461607c8c578c829e07555e766f2de611c6ab5b26144bf8a71e1bc1cd
```

## What stayed the same, and what deliberately changed

| Area | V4 decision |
|---|---|
| Appearance | Preserve the released RC2 renderer's geometry, colours, labels, ordering and default fixture bytes |
| Metric meanings | Keep lifetime CPU/storage-I/O averages and current RSS; no sampling pause |
| Process rows | Default maximum 3; only available rows are rendered; configurable 1–100 |
| Sessions | Preserve conservative provider merging and render every discovered current session |
| Installation | One Python runtime plus a small Bash gate; backups are inactive recovery material |
| Timeout | 2,000 ms overall; process collection inherits that allowance by default |
| Configuration | Literal inline defaults, schema validation, invocation overrides and machine-readable inspection |
| Collection | Direct procfs CPU/RSS/I/O scan, direct root filesystem stat, terminal-size ioctl |
| Observation quality | Explicit partial/unreadable observations, no account-name network lookup, no guessed ownership |
| Management | Safe RC2 literal migration, owned-code integrity, interpreter trust checks, rollback on ordinary failures |

“Same output” means equal observations and equal settings produce the same presentation. Live PIDs, CPU values, account visibility and session registrations change between invocations. V4 also excludes its own observer PID, uses a fresh clock near each process's counters and accepts full unsigned 64-bit I/O counters. Those correctness choices are more useful than reproducing incidental observer effects or arithmetic limitations of the Bash implementation.

## Where the speed came from

The old RC2 collector already avoided launching an external command for each PID. It used a batched `ps` observation followed by Bash parsing, procfs reads, identity checks and ranking. The relevant improvement is therefore not “thousands of subprocesses became one.” It is lower parsing/interpreter overhead, fewer per-process reads and less repeated work.

V4 enumerates `/proc` once. For each visible candidate it reads `stat`, which supplies CPU ticks, start time and RSS. When I/O is enabled it reads the matching `io` file through the opened PID directory. It retains only potential leaders and defers UID lookup, account-name mapping and terminal-safe formatting until after ranking. The implementation has no per-PID `ps`, `awk`, `grep`, `getconf`, username lookup process or uptime-file open.

That directory descriptor matters for correctness as well as performance. Linux specifies that operations through an already-open procfs descriptor for a dead process do not suddenly target a different process that inherited its PID. A later owner lookup reopens the directory and compares start time before accepting the UID. This permits the hot scan to avoid a second stat read for every PID while keeping later ownership attribution conservative. [Linux procfs documentation](https://docs.kernel.org/filesystems/proc.html)

The remaining Python choices are intentionally ordinary and inspectable:

- `os.scandir()` streams directory entries; the collector does not materialize or sort the entire process population.
- Integer counters and integer formatting preserve precision instead of round-tripping through formatted command output.
- A bounded insertion list is simple for the common K=3. The K=1 path becomes a comparison and replacement; it still examines candidates.
- Only retained process names are sanitized and formatted. Owners shared across leader categories are resolved once per PID/start-time identity.
- A terminal-size ioctl replaces `stty`; `statvfs` replaces `df` in live root-filesystem collection.
- Optional services use one batched `systemctl` query. Sessions use batched providers rather than one command per session.
- Expensive management modules are imported only when management runs. Normal CLI parsing uses a small explicit option table; there is no framework or plugin discovery during login.
- The installed hook uses Python `-I -S`, isolating Python startup from user module paths and skipping `site` processing. [Python command-line reference](https://docs.python.org/3/using/cmdline.html)

The runtime still starts optional standard utilities for information whose stable public interface is a utility: network addresses, virtualization detection, sessions, services and historical logins. It is one Python runtime file, not a promise that no child process will ever exist. Replacing every one of those interfaces immediately with custom netlink, D-Bus or libc bindings would add code and compatibility responsibilities. The measured results do not currently justify that complexity.

## The top-one shortcut has a limited benefit

For an exact leader among P arbitrary visible candidates, an unexamined candidate could be the largest. A fresh uncached query must therefore observe the relevant candidates: the information requirement is Ω(P), even when K=1. `top | grep` changes the presentation pipeline, not this requirement. Procps itself reads `/proc`, and its documented CPU percentage is a lifetime average. [ps(1)](https://man7.org/linux/man-pages/man1/ps.1.html)

For this implementation, the selection term is O(PK) in the worst case because a qualifying candidate can shift a bounded list of up to K entries. At the fixed default K=3, that is O(P). Retained ranking storage is O(K), with a separate O(U) local passwd map. Owner observations are bounded by the union of winners, at most 3K identities. Rendering grows with output length, and the conservative session merge currently has an O(W×L) worst case for W `who` rows and L logind records. It would be misleading to call every part of the entire application linear.

The measured top-one/top-three differences were small and noisy; top one was not consistently faster. That is the expected result when procfs observation and interpreter/provider startup dominate the small ranking list. K=1 is useful for a shorter dashboard, not a reliable order-of-magnitude latency switch. For unusually large K or thousands of session records, a heap or indexed session matching should be considered in Python before changing languages.

## Performance claims we can make

At 1,000 idle children, complete V4 top-three output had a 53.21 ms median, versus 504.97 ms for RC2 with its budgets raised to two seconds: a 9.49× median speed ratio for those runs. With the loaded 1,000-child case, the complete-result ratio was 10.24×. These are roughly 89–90% reductions in elapsed time within that measured scope.

The original RC2 short-budget runs often returned partial data. Those are not valid complete-result speedup baselines. At 4,000 children even the relaxed Bash version sometimes exhausted its allowance, so the report avoids claiming a like-for-like speedup there. At the tiny three-visible-process case, Python's 44.64 ms median was actually slower than the relaxed Bash version's 39.35 ms. The rewrite primarily improves scalability and predictable collection completeness; it is not universally faster at every population.

A descriptive fit to the four idle top-three median points was:

```text
T(P) ≈ 43.088 ms + 0.0092313 ms × P, for the observed P=3..4003 range.
```

The fit is an environment-specific summary, not a sizing guarantee or permission to extrapolate to 100,000 processes. Interpreter builds, scheduler contention, permissions, provider behavior, CPU architecture and filesystem/accounting implementation affect the constants. The final report includes per-stage observations separately from the normal uninstrumented timings. [Raw summary](evidence/benchmark-summary.json)

The actual colour 80×50 PTY experiment at 1,000 loaded children had a 53.71 ms median, 69.92 ms P95, 74.04 ms P99 and 77.97 ms maximum across 100 runs. A separate actual SSH experiment measured a 52.99 ms median paired addition for the MOTD across ten alternating connections. That SSH experiment used a small private PID namespace and disabled PAM; it is not a measurement of the workshop's real authentication path under a 4,000-process load. [SSH evidence](evidence/integration-ssh.json)

## Why Python 3.8 remains the compatibility floor

The same runtime passed actual 3.8.20, 3.12.16 and 3.13.5 tests. The final version comparison found no large performance advantage that required excluding 3.8: top-three medians at 1,000 idle children were 51.42 ms on 3.8 and 53.05 ms on 3.12; the separate primary 3.13 sweep measured 53.21 ms. At 4,000, the respective medians were 87.58, 84.79 and 79.88 ms. These were different interpreter builds and separate sweeps, so they do not isolate language-version causality.

Python's maintainers document startup and runtime improvements in newer CPython releases, including frozen core imports in 3.11. Those improvements can matter for short programs, but a generic Python benchmark percentage is not a benchmark of this MOTD. We tested the complete invocation rather than raising the floor based on a general claim. [Python 3.11 performance changes](https://docs.python.org/3.11/whatsnew/3.11.html#faster-cpython)

Compatibility is separate from operational support. Upstream 3.8 is end-of-life; do not install or downgrade to it just to run this program. Use the maintained Python provided by the target distribution. The workshop's Debian 13 system Python is an appropriate default. The floor records what the source and tests support, not an endorsement of an obsolete runtime. [Official lifecycle](https://devguide.python.org/versions/)

## Mistakes caught before release

Independent review and regression tests found concrete issues during implementation:

| Finding | Correction and regression |
|---|---|
| The local checkout was RC1 while the published reference was RC2 | Retrieved the exact released file, verified its SHA and generated golden transcripts from it |
| Deriving the required settings schema from editable defaults let deleted keys escape validation | Fixed the schema outside the editable block; missing, unknown and wrong-type keys fail clearly |
| `str.isdigit()` accepted a malformed non-ASCII passwd UID that `int()` rejected | Bound ASCII UID syntax/range; invalid records are skipped without losing valid owners |
| Expiry during retained-owner lookup could leave the overall budget flag false | Update overall exhaustion independently of a shorter process-only cap; test both cases |
| Unreadable process stat records could leave the observation looking complete | Label stat-denied/invalid coverage as partial without inventing a timeout |
| A computed Bash setting could be migrated as literal text | Refuse shell expansions and unsupported syntax before publication; preserve genuine literal dollar/hash text |
| A root-owned hook could retain a user-writable Python interpreter path | Require a root-owned non-writable executable and parent chain for production installation |
| A zero recent-login limit did not skip the provider; larger limits still requested only 12 records | Honor zero and scale the provider request while retaining the default behavior |
| Docker detail could inherit a remote client context | Pin an explicit local Unix socket and remove conflicting Docker environment selectors |

The first hosted release run also exposed a CI setup mistake: `ubuntu-latest` had moved to Ubuntu 26.04, for which `actions/setup-python` had no Python 3.8 build. The 3.8 job failed before running tests; the 3.11–3.14 jobs and preview passed, and the publication gate correctly skipped the release. The correction pins only the 3.8 matrix leg to `ubuntu-22.04`, whose x64 Python 3.8.18 artifact was verified in the official manifest. Release metadata records `build_revision: 2` to request a fresh gated run without changing the version, tag or qualified runtime. [Failed run](https://github.com/Julesc013/motd/actions/runs/46893010166) · [Official interpreter manifest](https://github.com/actions/python-versions/blob/main/versions-manifest.json)

The review also corrected evidence descriptions. A Python process visible in a live capture was not proven to be the MOTD itself; the collector explicitly excludes its own PID, while the capture harness can remain visible. Python 3.8.20 includes a backported integer-string digit limit, so we did not describe that version as lacking it. Explicit input bounds remain valuable for deterministic parsing.

## Limits that remain visible

The test workload created real processes, sustained CPU workers, a 64 MiB resident memory holder, and bounded regular-file reads/writes. Its character-I/O counters advanced while the environment's storage `read_bytes`/`write_bytes` stayed zero. Consequently, real process populations, CPU contention and filesystem-call activity were verified, but physical block-device throughput accounting was not. Exact nonzero read/write ranking is covered by deterministic fixtures. The workshop's actual disk workload remains the necessary deployment check. Linux also documents permission restrictions and accounting caveats for these counters. [proc_pid_io(5)](https://man7.org/linux/man-pages/man5/proc_pid_io.5.html)

RSS is the inexpensive kernel count, not a proportional-memory audit. Lifetime averages can conceal a workload's recent change in behavior. Sequential procfs reads are not a simultaneous machine-wide transaction. An ordinary login cannot see every process on a host that restricts process visibility. The two-second budget cannot force an uninterruptible kernel operation, stalled terminal or unscheduled process to complete on time. These limits survive a change of implementation language.

We did not access the actual workshop server. The release has not qualified its PAM configuration, real systemd service bus, all possible shell/profile arrangements, ControlMaster in this restricted environment, or missing rsync/tmux/screen integrations. Those boundaries are itemized in the verification report.

## Maintenance decision

Keep V4 in Python. The current measured performance does not justify paying for a C rewrite, separate architecture binaries and a larger memory-safety review surface. Keep the runtime in one file with its existing comment-block structure and the small hook as the only second active file. Preserve the golden transcripts as behavior tests, retain explicit observation quality, and require raw complete-result timing evidence for future optimization claims.

On the actual workshop host, start with the normal supported system Python and the 2-second allowance. Use `--profile` to identify any slow provider before altering the architecture. If sessions become unusually numerous, improve matching indexes in Python. If a slow optional utility dominates, replace that one provider only when its stable interface and measured benefit justify the code. The [V5 premortem](V5-PREMORTEM.md) records the conditions and risks to examine if Python eventually becomes insufficient; it does not schedule that work.
