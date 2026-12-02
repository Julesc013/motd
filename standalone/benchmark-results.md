# Workshop MOTD benchmark

Runtime SHA-256: `b87765dbc846ed8e38dcf957c247635a889d7e64c787660becb0662fe52cef76`.

Measured at 2026-12-02T08:51:55.928675+00:00.

Measurements were taken in the execution workspace described below. They are not predictions or measurements of an Interactive workshop host.

## End-to-end runtime

Each command wrote actual coloured output to an 80×50 pseudo-terminal. The timing includes launch, collection and terminal output; it excludes PNG rendering. It does not include SSH authentication or network latency.

| Series | Runs | Median ms | P95 ms | P99 ms | Min ms | Max ms |
|---|---:|---:|---:|---:|---:|---:|
| Standalone, ordinary user | 100 | 77.739 | 90.566 | 131.918 | 66.659 | 140.399 |
| Standalone, isolated comparison | 20 | 85.199 | 119.697 | 126.511 | 72.074 | 128.215 |
| Unmodified EXT-IT, isolated comparison | 20 | 134.178 | 182.840 | 194.431 | 117.457 | 197.329 |

First recorded standalone run: **94.901 ms**. This is a first invocation in this benchmark, not a cold-cache guarantee; caches were not dropped.

Warm median CPU time: **53.414 ms user + 24.916 ms system**. Maximum reported `wait4` RSS: **9688 KiB**. RSS is the kernel-reported maximum for the launched command/its reaped descendants, not the sum of all concurrent processes; harness launch also contributes overhead.

A separate ten-run empty-Bash launch control measured 3.300 ms median and 9740 KiB maximum reported RSS. This demonstrates the harness/process-launch measurement floor. Those values were not subtracted from the MOTD results; the RSS figure is not a claim about isolated Bash memory consumption.

## Individual stages

Twenty instrumented runs used `--profile`. Stage timestamps use the runtime's clock and exclude initial Bash parsing; the parent harness independently measures monotonic wall time. Profile output and bookkeeping have a small additional cost. Stages are serial, so their values should not be added to a separately measured wall distribution.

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
| total | 62.813 | 66.649 |

## Process-count scaling

These are deterministic fixtures, not thousands of live processes. The real collector reads the synthetic proc files. Temporary fixture files are removed after each case. CPU/RAM retain captured rows while I/O stops when its cooperative budget is exhausted. Coverage is from one additional capture after the five timing runs; the exact readable count varies with scheduling.

| Processes | Fixture bytes | Median ms | P95 ms | Budget/coverage observation |
|---:|---:|---:|---:|---|
| 1000 | 120247 | 382.384 | 402.243 | I/O coverage 217/1000; collection budget reached |
| 4096 | 472881 | 985.390 | 1065.134 | I/O coverage 223/4096; collection budget reached |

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
| processes_visible_before_benchmark | 2 |
| terminal | 80 columns x 50 rows; real PTY; xterm-256color; C.UTF-8 |
| location | ChatGPT execution workspace; not the Interactive workshop machine |

## Reproduce

```bash
python3 tools/benchmark.py --runs 100 --upstream /path/to/ext-it/motd/10-system-info.sh
```

The benchmark is development tooling. Neither it nor Python is installed by the standalone MOTD.
