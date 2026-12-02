# Workshop MOTD benchmark

Runtime SHA-256: `2b0e0c5722c0ce720ef56e8218d82a5ca158b45f06008d62b96595b95ffc2860`.

Measured at 2026-12-02T07:37:57.899929+00:00.

Measurements were taken in the execution workspace described below. They are not predictions or measurements of an Interactive workshop host.

## End-to-end runtime

Each command wrote actual coloured output to an 80×50 pseudo-terminal. The timing includes launch, collection and terminal output; it excludes PNG rendering. It does not include SSH authentication or network latency.

| Series | Runs | Median ms | P95 ms | P99 ms | Min ms | Max ms |
|---|---:|---:|---:|---:|---:|---:|
| Standalone, ordinary user | 100 | 115.380 | 144.244 | 162.130 | 90.596 | 180.349 |
| Standalone, isolated comparison | 20 | 114.417 | 157.785 | 187.889 | 95.241 | 195.415 |
| Unmodified EXT-IT, isolated comparison | 20 | 168.742 | 197.704 | 198.755 | 130.294 | 199.018 |

First recorded standalone run: **103.342 ms**. This is a first invocation in this benchmark, not a cold-cache guarantee; caches were not dropped.

Warm median CPU time: **67.458 ms user + 46.893 ms system**. Maximum reported `wait4` RSS: **9740 KiB**. RSS is the kernel-reported maximum for the launched command/its reaped descendants, not the sum of all concurrent processes; harness launch also contributes overhead.

A separate ten-run empty-Bash launch control measured 3.217 ms median and 9824 KiB maximum reported RSS. This demonstrates the harness/process-launch measurement floor. Those values were not subtracted from the MOTD results; the RSS figure is not a claim about isolated Bash memory consumption.

## Individual stages

Twenty instrumented runs used `--profile`. Stage timestamps use the runtime's clock and exclude initial Bash parsing; the parent harness independently measures monotonic wall time. Profile output and bookkeeping have a small additional cost. Stages are serial, so their values should not be added to a separately measured wall distribution.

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
| total | 99.059 | 127.682 |

## Process-count scaling

These are deterministic fixtures, not thousands of live processes. The real collector reads the synthetic proc files. Temporary fixture files are removed after each case. CPU/RAM retain captured rows while I/O stops when its cooperative budget is exhausted. Coverage is from one additional capture after the five timing runs; the exact readable count varies with scheduling.

| Processes | Fixture bytes | Median ms | P95 ms | Budget/coverage observation |
|---:|---:|---:|---:|---|
| 1000 | 120247 | 424.368 | 552.185 | I/O coverage 210/1000; collection budget reached |
| 4096 | 472881 | 1131.792 | 1352.243 | I/O coverage 208/4096; collection budget reached |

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
| cpu_model | Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz |
| logical_cpus_visible | 9 |
| euid | 1000 |
| processes_visible_before_benchmark | 3 |
| terminal | 80 columns x 50 rows; real PTY; xterm-256color; C.UTF-8 |
| location | ChatGPT execution workspace; not the Interactive workshop machine |

## Reproduce

```bash
python3 tools/benchmark.py --runs 100 --upstream ../ext-it-motd/motd/10-system-info.sh
```

The benchmark is development tooling. Neither it nor Python is installed by the standalone MOTD.
