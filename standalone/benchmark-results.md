# Workshop MOTD benchmark

Runtime SHA-256: `9f0ff94ca6942a8ced9860c537c7544f2b792197a17ef5c756cfc8a4542527c9`.

Measured at 2026-12-01T13:11:05.013969+00:00.

Measurements were taken in the execution workspace described below. They are not predictions or measurements of an Interactive workshop host.

## End-to-end runtime

Each command wrote actual coloured output to an 80×50 pseudo-terminal. The timing includes launch, collection and terminal output; it excludes PNG rendering. It does not include SSH authentication or network latency.

| Series | Runs | Median ms | P95 ms | P99 ms | Min ms | Max ms |
|---|---:|---:|---:|---:|---:|---:|
| Standalone, ordinary user | 100 | 46.810 | 54.946 | 83.023 | 41.721 | 83.837 |
| Standalone, isolated comparison | 20 | 54.071 | 62.412 | 91.032 | 47.758 | 98.187 |
| Unmodified EXT-IT, isolated comparison | 20 | 93.336 | 119.407 | 126.193 | 71.820 | 127.889 |

First recorded standalone run: **54.691 ms**. This is a first invocation in this benchmark, not a cold-cache guarantee; caches were not dropped.

Warm median CPU time: **32.580 ms user + 14.825 ms system**. Maximum reported `wait4` RSS: **9904 KiB**. RSS is the kernel-reported maximum for the launched command/its reaped descendants, not the sum of all concurrent processes; harness launch also contributes overhead.

A separate ten-run empty-Bash launch control measured 2.011 ms median and 9940 KiB maximum reported RSS. This demonstrates the harness/process-launch measurement floor. Those values were not subtracted from the MOTD results; the RSS figure is not a claim about isolated Bash memory consumption.

## Individual stages

Twenty instrumented runs used `--profile`. Stage timestamps use the runtime's clock and exclude initial Bash parsing; the parent harness independently measures monotonic wall time. Profile output and bookkeeping have a small additional cost. Stages are serial, so their values should not be added to a separately measured wall distribution.

| Stage | Median ms | P95 ms |
|---|---:|---:|
| capabilities | 2.230 | 3.306 |
| system | 13.321 | 17.960 |
| network | 2.606 | 5.591 |
| filesystems | 2.679 | 5.561 |
| sessions | 6.876 | 8.463 |
| services | 5.163 | 7.639 |
| history_updates | 0.136 | 0.265 |
| processes | 7.896 | 11.540 |
| render | 2.765 | 3.978 |
| total | 45.516 | 58.339 |

## Process-count scaling

These are deterministic fixtures, not thousands of live processes. The real collector reads the synthetic proc files. Temporary fixture files are removed after each case. CPU/RAM retain captured rows while I/O stops when its cooperative budget is exhausted. Coverage is from one additional capture after the five timing runs; the exact readable count varies with scheduling.

| Processes | Fixture bytes | Median ms | P95 ms | Budget/coverage observation |
|---:|---:|---:|---:|---|
| 1000 | 119775 | 436.549 | 444.820 | I/O coverage 907/1000; collection budget reached |
| 4096 | 472409 | 791.791 | 824.596 | I/O coverage 1045/4096; collection budget reached |

## Process and syscall overhead

strace was unavailable or not permitted; no syscall-count claim is made.

Observed tracing failure:

```text
strace: test_ptrace_get_syscall_info: PTRACE_TRACEME: Operation not permitted
strace: ptrace(PTRACE_TRACEME, ...): Operation not permitted
strace: PTRACE_SETOPTIONS: Operation not permitted
strace: cleanup: waitpid(-1, __WALL): No child processes
```

## Comparison boundaries

- Execution workspace measurements; target workshop hardware, services and workloads may differ.
- No cache dropping; first-run values are not guaranteed cold-cache measurements.
- PTY-to-completion timing excludes SSH authentication, network latency and client drawing.
- The native baseline has fewer features: no current-session table or process rankings. Its default detailed security/apt fallback behaviour is retained.
- The paired upstream comparison adds the same bubblewrap launch and user namespace setup to both commands; compare paired rows with one another.
- Network namespace setup is unavailable here (NETLINK_ROUTE denied). Public-IP lookup is explicitly disabled; private hosts/nsswitch files force hostname resolution through files. Host files remain read-only.
- The retired Python extension is omitted because it depends on installed root-owned sampler state and would not be a like-for-like clean runtime comparison.
- Cooperative collection budgets are not hard kernel-I/O deadlines; large captured process lists still incur ranking/formatting work.

## Environment

| Field | Recorded value |
|---|---|
| os | Debian GNU/Linux 13 (trixie) |
| kernel | 6.18.64 |
| architecture | x86_64 |
| cpu_model | AMD EPYC 9V45 96-Core Processor |
| logical_cpus_visible | 9 |
| euid | 1000 |
| processes_visible_before_benchmark | 2 |
| terminal | 80 columns x 50 rows; real PTY; xterm-256color; C.UTF-8 |
| location | ChatGPT execution workspace; not the Interactive workshop machine |

## Reproduce

```bash
python3 tools/benchmark.py --runs 100 --upstream ../ext-it-motd/motd/10-system-info.sh
```

The benchmark is development tooling. Neither it nor Python is installed by the standalone MOTD.
