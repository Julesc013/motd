# V4 performance qualification

> **Historical RC1 record.** This document describes `workshop-v4.0.0-rc.1` and the source hashes recorded below. For the requested stable presentation changes and fresh qualification, see [STABLE-4.0.0.md](STABLE-4.0.0.md). The historical measurements are retained unchanged.

The released Python runtime completed the tested process populations without a collection cutoff. With the default three rows, its median full-run time was **52.48 ms with 1,000 additional processes and active workloads**, and **85.45 ms with 4,000 additional processes and active workloads**. When two CPU workers and the MOTD competed on one allowed CPU, the median was **165.09 ms**, with a largest observed time of **267.41 ms**. These are measurements in the preparation environment, not measurements of the Interactive workshop machine.

All final qualification files identify the same runtime:

```text
workshop-motd.py
SHA-256 a9a56c9461607c8c578c829e07555e766f2de611c6ab5b26144bf8a71e1bc1cd
```

The normal collection timeout is **2,000 ms**. That setting is a failure allowance, not the desired execution time. The design targets remain below 400 ms, preferably below 100 ms, and ideally below 50 ms. Every measured Python run was below 400 ms; the evidence does not establish a universal 400 ms upper bound. Under 100 ms was common in the unrestricted cases, but was not achieved at the tail of every distribution or during the one-CPU contention test. Under 50 ms was not a consistent result.

## Evidence and measurement boundaries

The source of every number in this report is retained:

- [stress-final.json](evidence/stress-final.json): primary Python 3.13 comparison, both Bash references, per-stage diagnostic observations, 100 color terminal timings and workload counters.
- [stress-versions-final.json](evidence/stress-versions-final.json): Python 3.8.20 and 3.12.16 on the final runtime.
- [stress-contention-final.json](evidence/stress-contention-final.json): the one-CPU contention case.
- [benchmark-summary.json](evidence/benchmark-summary.json): aggregated counts, tables, input hashes, descriptive fit and limitations.
- [stress_benchmark.py](tools/stress_benchmark.py): reproducible harness, including the bounded workload generator's source.
- [loaded-final capture](examples/loaded-final/capture-report.json): final runtime hash and metadata for the actual 80×50 terminal capture.

Primary measurements ran on 2026-12-03 from 00:12:35 to 00:15:19 AEDT, corresponding to 2026-12-02 13:12:35–13:15:19 UTC in the raw records. The subsequent version and contention sweeps finished at 00:16:38 and 00:17:11 AEDT. The environment reported Linux 6.18.64, x86_64, Debian 13, an AMD EPYC 9V45 CPU model, nine allowed logical CPUs and approximately 9.7 GiB of reported RAM. The benchmark ran as UID 1000. Cgroup limit files were not exposed to the process; they are recorded as unavailable rather than inferred.

Each normal timing begins before launching the executable and ends after stdout/stderr have been captured and the process has exited. It therefore includes process creation, Python startup, parsing the single source file, all enabled collectors, formatting, output and exit. It is not an imported-function microbenchmark. Normal timings use the default collectors and top count, with explicit 80-column plain ASCII output. The comparison additionally exercises `--top 1` with the same collectors.

**`--profile` is absent from the primary timed commands.** Each candidate receives a separate diagnostic invocation to expose stages, followed by an excluded normal warmup. Timed candidates are reproducibly interleaved within each population. The process population cases themselves run sequentially; caches are not flushed. These are fresh interpreter invocations with normally warm system caches, not cold-boot or cold-filesystem-cache measurements.

The final count is **1,700 Python pipe runs, 100 Python color PTY runs and 120 Bash pipe runs**. All 1,800 measured Python invocations exited successfully, reported complete process-I/O coverage for the visible population, and avoided the collection cutoff. For every Python sample, the observed population agreed with the separately counted visible population. The largest Python elapsed time across these final datasets was 267.41 ms. Diagnostic calls, warmups, preview generation and unit tests are excluded from those run counts.

The retained `stress-initial.json` and `examples/loaded-initial/` describe an earlier implementation checkpoint. They are useful development history, but are **not qualification evidence for the final runtime hash**.

## Full-run results with the default three rows

“Visible processes” includes the test controller and supervisor, and excludes the running MOTD itself. A loaded 1,000-process case contains 996 sleeping children and four workload children; it does not contain 1,000 sleepers plus four additional workers.

| Additional test processes | Visible processes | Workload | Runs | Median ms | P95 ms | P99 ms | Maximum ms | Complete observations |
|---:|---:|---|---:|---:|---:|---:|---:|---:|
|0|3|Idle|100|44.64|67.68|97.26|113.00|100/100|
|100|103|Sleeping processes|100|41.81|57.02|64.46|68.56|100/100|
|1,000|1,003|Sleeping processes|100|53.21|70.93|76.96|80.00|100/100|
|4,000|4,003|Sleeping processes|100|79.88|109.63|126.28|140.80|100/100|
|1,000|1,003|CPU, memory and file-I/O workers|100|52.48|75.00|92.59|109.60|100/100|
|4,000|4,003|CPU, memory and file-I/O workers|100|85.45|109.75|114.92|123.59|100/100|

Percentiles use the nearest-rank definition. For 100 observations, P99 is the 99th observation in ascending order; the maximum is the 100th. For 50 observations, P99 is the sample maximum. For the 10-run Bash references, both P95 and P99 are the sample maximum. These statistics describe the collected samples; they are not confidence bounds or guarantees about future tail latency. The small population's higher median than the 100-process population illustrates the noise and constant costs in whole-program measurements.

### Terminal output and CPU contention

The actual color 80×50 pseudo-terminal path was measured 100 times while the 1,000-process workload was active. The captured data retain the emitted ANSI sequences, and the timing includes creating the terminal child, interpreter startup, collection, rendering and draining the terminal output. Median time was **53.71 ms**, P95 **69.92 ms**, P99 **74.04 ms**, and maximum **77.97 ms**. Every run completed the observed population. This does not include establishing a network connection, SSH authentication, PAM or other shell startup programs.

For the contention case, the controller, workload children and MOTD inherited an affinity restricted to one allowed CPU. Two continuously busy workers competed with the MOTD, alongside the other 998 children. This is more demanding than merely starting two workers on a machine with nine allowed CPUs.

| Top count | Runs | Median ms | P95 ms | P99/maximum ms | Complete observations |
|---:|---:|---:|---:|---:|---:|
|1|50|160.44|221.21|239.99|50/50|
|3|50|165.09|244.94|267.41|50/50|

### Does requesting only one process help?

The collector specializes retained-list insertion for one winner, but it must still inspect every candidate. In the final unrestricted cases, the median difference between top-one and top-three ranged from approximately 1.29 ms slower to 0.50 ms faster for top-one. The sign was inconsistent. The contention case showed a 4.65 ms smaller median for top-one, but that is not evidence of a general speed multiplier. There is no measured reason to reduce the workshop's default three rows for speed.

## Comparison with the released Bash implementation

The unmodified reference is V3 RC2, SHA-256:

```text
b87765dbc846ed8e38dcf957c247635a889d7e64c787660becb0662fe52cef76
```

A separate temporary reference changes only `TOTAL_BUDGET_MS`, `PROCESS_BUDGET_MS` and `PROBE_TIMEOUT_MS` to 2,000. Its hash is `83226f1a8c6c9e5dc9c0701026fa0641fc7b86900b45c26f72e5f20a106a3442`. Explicit internal probe limits elsewhere in RC2 remain unchanged. This is a benchmark control, not a modified release. Both references receive 10 timed runs per case.

| Visible processes / workload | V3 original median ms | V3 original complete | V3 with 2 s budgets median ms | V3 with 2 s budgets complete | V4 median ms |
|---|---:|---:|---:|---:|---:|
|3 / idle|39.17|10/10|39.35|10/10|44.64|
|103 / sleeping|91.78|10/10|89.63|10/10|41.81|
|1,003 / sleeping|257.07|0/10|504.97|10/10|53.21|
|4,003 / sleeping|393.57|0/10|1,964.59|9/10|79.88|
|1,003 / loaded|261.38|0/10|537.30|10/10|52.48|
|4,003 / loaded|400.57|0/10|1,978.04|7/10|85.45|

The tiny host is a real counterexample to “Python is always faster”: Bash's 39.35 ms median was lower than Python's 44.64 ms median. At 1,003 visible processes, the relaxed Bash reference completed every sample, and Python's median was **9.49 times faster in the sleeping case and 10.24 times faster in the loaded case**. The original Bash budget frequently ended I/O collection early, so its lower elapsed time cannot be treated as equal completed work.

At 4,003 processes, even the relaxed reference did not complete every run. Its latency and completion rate are reported together; this report does **not** use those cases to claim a fully qualified like-for-like speed ratio.

RC2 already used Bash builtins for much of its per-PID work. It did not launch a new external utility for every PID. The major improvement is replacing repeated Bash parsing and observations with one direct procfs scan: one `stat` and one `io` observation per process, an inexpensive adjacent clock read, and UID resolution only for retained winners. The global `ps`/`getconf` process path and per-PID uptime/status/repeated-stat reads are eliminated from this collector. Optional system providers elsewhere in the dashboard still use bounded subprocesses; V4 is not literally a single OS process for every enabled feature.

## Python compatibility and version comparison

The final runtime was exercised with real Python 3.8.20, 3.12.16 and 3.13.5 interpreters. The 26 process regression tests pass under all three. They cover adaptive counts, ties, top-one consistency, zero versus denied I/O, integer bounds, malformed and control-bearing data, reused-PID ownership, disabled metrics, real filesystem permission denial and both overall/process-only deadline behavior.

The 3.8/3.12 performance sweep interleaves those two interpreters and uses 50 samples per candidate and population. The 3.13 results below come from the separate 100-sample primary sweep. These windows, interpreter builds and sample sizes differ; this is not a controlled causal measurement of Python language-version changes.

| Interpreter | Runs per population |1,003 processes median / P95 ms|4,003 processes median / P95 ms|
|---|---:|---:|---:|
|Python 3.8.20|50|51.42 /77.87|87.58 /115.95|
|Python 3.12.16|50|53.05 /71.40|84.79 /118.81|
|Python 3.13.5|100|53.21 /70.93|79.88 /109.63|

Every sample completed. These measurements provide no evidence that a higher minimum Python version is necessary for a large performance gain. Compatibility with 3.8 does not mean an end-of-life interpreter should replace a distribution-maintained Python. The practical installation choice is the maintained system interpreter; the compatibility floor and the recommended deployment version answer different questions. See the [Python version status](https://devguide.python.org/versions/) for upstream maintenance status.

## Where the time goes and how it scales

These are separate **single diagnostic observations**, not per-stage percentile estimates:

| Stage |1,003 sleeping processes, ms|4,003 sleeping processes, ms|4,003 loaded processes, ms|
|---|---:|---:|---:|
|Process collection|9.42|37.09|37.44|
|System information|8.76|15.02|13.13|
|Network|1.11|1.51|1.42|
|Filesystems|0.02|0.02|0.02|
|Sessions|4.58|5.33|5.06|
|Services|2.76|6.50|6.60|
|Rendering|0.09|0.10|0.11|
|Instrumented internal total|27.66|66.96|65.07|

Interpreter startup and source parsing occur before those internal stage timers. Some lazy import cost belongs to the first stage using that dependency. The totals should not be subtracted from independently measured medians to manufacture a precise startup cost. The very small filesystem cost reflects this environment's simple visible storage, not a bound for a workshop with many devices or slow mounts.

For `P` visible processes and a requested maximum `K`, the collector must perform at least `Ω(P)` observations to identify a true maximum among those candidates. An uninspected process could have a larger value. Changing languages, using `top`, or piping to `grep` does not remove that requirement.

The implementation has three bounded leader lists. Candidate insertion is `O(K)` in the worst case, giving `O(PK)` worst-case selection work; with the fixed default `K=3`, this is linear in `P`. For `K=1`, selection is a comparison and replacement, also linear overall. Ranking storage is `O(K)`, rather than holding and sorting the whole population. The local UID-name map adds `O(U)` time/storage for `U` passwd records. At most `3K` distinct retained process identities require later owner resolution.

In the ordinary all-metrics path, each process requires an opened process directory and two small files. That is approximately eight explicit file operations per process—directory open/close plus open/read/close for `stat` and `io`—in addition to directory enumeration, parsing and clock access. The opened directory anchors the identity; the [Linux procfs documentation](https://docs.kernel.org/filesystems/proc.html) specifies that an old procfs descriptor does not redirect operations to a replacement process with the same numeric PID. Reopening a winner later for ownership additionally verifies its start time.

For the entire dashboard, rendering is proportional to output length. Session rows are uncapped. The current conservative merge of `W` who records and `L` logind records can take `O(WL)` comparisons in the worst case; it is not justified to describe the complete session collector as linear. No high-session-count latency claim follows from these process-population benchmarks.

A least-squares description of the four idle-population medians is:

```text
T_ms ≈ 43.088 + 0.0092313 × P
Observed range: P=3..4003; descriptive R²=0.9911.
```

This is a fit to four medians in one environment. It is not a prediction for another machine, a busy storage stack, a larger process population, a cold cache, many sessions or a guaranteed timeout boundary. The complexity argument is more transferable than this fitted slope.

## Workloads, cleanup and remaining limits

The harness compiles a small C **test workload generator**, not a C MOTD implementation. Sleeping children avoid loading a full Python interpreter per synthetic process. Loaded cases add two continuously busy CPU workers, a process that allocates and touches 64 MiB, and a worker that writes, synchronizes and rereads a 1 MiB scratch extent. The scratch file is unlinked immediately; no raw block device is opened. Work is bounded to 256 MiB written and 256 MiB read per case, with a 150 s supervisor watchdog and child death handling. Requested population creation must succeed exactly; the harness refuses to silently benchmark a smaller population.

The final 1,000-process loaded case recorded 53 MiB of additional `rchar` and 53 MiB of `wchar`; the 4,000-process case recorded 92 MiB each. The one-CPU case recorded 35 MiB each. CPU workers appeared as the leading CPU processes, and the memory holder appeared as the leading RSS process. All workload leaders remained alive through measurement and were reaped during cleanup. Each final benchmark returned to its two-process controller baseline after cleanup.

**The live I/O worker's `read_bytes` and `write_bytes` stayed zero in this environment**, despite its increasing read/write syscall counters. These results verify process enumeration under real CPU, memory and filesystem syscall work. They do not prove physical-disk throughput, nonzero block-I/O leader selection on this kernel, or behavior under a real saturated storage device. Nonzero read/write ranking, large counters and permission failures are covered by deterministic tests. The distinction between syscall-character counters and storage-accounting counters is documented in [Linux procfs I/O accounting](https://docs.kernel.org/filesystems/proc.html).

Other limits remain explicit: the environment does not expose a complete systemd desktop/login deployment; the benchmark does not include a network SSH handshake; process records are sequential observations rather than an atomic snapshot; CPU and I/O retain lifetime-average semantics; and RSS is the kernel's approximate count. The two-second allowance is cooperative for direct observations and bounds supported subprocess probes; it is not a promise that every possible blocked kernel/filesystem operation can be interrupted at exactly 2,000 ms.

## Reproduce on a test machine

From the repository root, with a C compiler available for the development-only workload generator:

```bash
python3 python/tools/stress_benchmark.py \
  --python /usr/bin/python3 \
  --baseline standalone/workshop-motd.sh \
  --populations 0,100,1000,4000 --loaded-populations 1000,4000 \
  --repeats 100 --baseline-repeats 10 --pty-repeats 100 \
  --output python/evidence/local-stress.json \
  --capture-dir python/examples/local-loaded

python3 python/tools/stress_benchmark.py \
  --python /usr/bin/python3 --single-cpu \
  --populations '' --loaded-populations 1000 --repeats 50 \
  --output python/evidence/local-contention.json
```

Use a test or maintenance environment with sufficient process capacity for the requested load. The harness fails if the exact process population cannot be created. Omit `--baseline` when testing a standalone Python bundle without the V3 source. Additional `--python /absolute/path/to/interpreter` options compare installed interpreters. The benchmark controller and terminal-capture tools also work under Python 3.8: a separate smoke test with a real 3.8.20 controller completed two PTY captures and PNG rendering without additional workload children. The recorded qualification sweeps used a Python 3.12.16 controller; the smoke test is not added to their sample counts. Portable child-exit decoding in the development capture helper does not change the measured MOTD runtime. No package is installed or fetched by these benchmark commands.

The harness takes a frozen copy of the runtime before measurement, records its hash and saves raw durations. Local results should be compared by runtime hash, completeness, workload and percentile definition—not just by the smallest displayed elapsed time.
