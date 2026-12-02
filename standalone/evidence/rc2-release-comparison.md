# Workshop MOTD release comparison

Measured at 2026-12-02T08:52:26.823938+00:00.

Scope: **whole**. Serial paired real-PTY invocations, with baseline/candidate order alternating and process-table limits interleaved in rotating order. No cache dropping or sampling sleeps.

The samples were collected in the execution environment below, not on the Interactive workshop machine. Small differences may be scheduling noise; this is an observed comparison, not a latency guarantee.

## Input sources

| Source | SHA-256 |
|---|---|
| Baseline | `2b0e0c5722c0ce720ef56e8218d82a5ca158b45f06008d62b96595b95ffc2860` |
| Candidate | `b87765dbc846ed8e38dcf957c247635a889d7e64c787660becb0662fe52cef76` |
| Compared candidate | `b87765dbc846ed8e38dcf957c247635a889d7e64c787660becb0662fe52cef76` |

The JSON also records every executed source hash after setting its process-table limit. Complete input files must remain unchanged for the duration of the comparison.

## Paired results

| Processes | Limit | Pairs | Baseline median ms | Candidate median ms | Paired median saved ms |
|---|---:|---:|---:|---:|---:|
| live | 1 | 12 | 84.946 | 76.698 | 9.202 |
| live | 2 | 12 | 86.293 | 78.541 | 9.104 |
| live | 3 | 12 | 87.096 | 76.368 | 10.300 |

A positive paired saving means the candidate completed sooner. The median of paired differences need not equal the difference of the two medians.

## Interpretation limits

- Wall time includes process launch, collection, output and PTY drain; it excludes SSH authentication, network latency and client drawing.
- A smaller table limit still examines every captured process. It reduces ranking and formatting work, not the number of candidate PIDs.
- Large scenarios are synthetic files, not thousands of live tasks. RSS increases in scan order, so every process becomes a RAM leader; this deliberately exercises insertion work.
- CPU/RAM finish from captured ps data after the I/O budget expires. Large lists may exceed the cooperative overall budget; it is not a hard wall-clock limit.
- I/O leaders are only among readable, collected counters when coverage is partial; zero and unavailable observations remain distinct.
- Repeated runs are warm observations without a cold-cache guarantee. Raw paired samples and coverage for every run are retained in the JSON.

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

Run from standalone/ with trusted baseline and candidate files. Check their hashes against the input hashes above. Timing will vary with the host and its load.

```bash
python3 tools/compare_releases.py --baseline /path/to/rc1.sh --candidate workshop-motd.sh --scope whole --top-counts 1 2 3 --live-pairs 12 --fixture-pairs 4
```

Neither this tool nor Python is installed by the standalone runtime.
