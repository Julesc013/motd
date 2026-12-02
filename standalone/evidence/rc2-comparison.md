# Workshop MOTD V3 RC2: comparison and performance evidence

Measured on 2026-12-02 in the execution workspace, not on the Interactive workshop machine. Raw samples are retained alongside this report.

## Result

The final runtime completed 100 real-PTY runs with a **77.739 ms median**, **90.566 ms P95**, **131.918 ms P99** and **140.399 ms maximum**. Every run exited successfully. Timing includes Bash launch, collection, ANSI output and PTY drain; it excludes SSH authentication, network latency and client drawing.

The paired whole-release comparison below observed approximately 9–10 ms lower median paired completion time for RC2 on this small host. Showing one row did not demonstrate an advantage over three rows here. Large synthetic process lists show a clearer collector improvement, with the limitations described below.

## Source identity

| Source | SHA-256 |
|---|---|
| Preserved RC1 whole script | `2b0e0c5722c0ce720ef56e8218d82a5ca158b45f06008d62b96595b95ffc2860` |
| Final RC2 whole script | `b87765dbc846ed8e38dcf957c247635a889d7e64c787660becb0662fe52cef76` |
| Final process collector fragment | `0ccf238e30dbf49b40095ceb1ccddd6792d9a9e96b82de2bed43d8c08ffcb4f7` |

The whole-release JSON records hashes for the comparison harness, PTY helper and each temporary source after changing its literal TOP_COUNT setting. Both input files were checked again after the comparison. The 100-run benchmark independently verified that the final source did not change.

## Whole RC1 versus final RC2

Twelve pairs per limit; variants alternate order within each pair. Limits 1, 2 and 3 are interleaved in rotating order across rounds. Both scripts produce actual coloured output on an 80×50 pseudo-terminal. This compares the complete release changes, including the CPU parser and rendering.

| Maximum rows per process table | RC1 median ms | RC2 median ms | Median paired saving ms |
|---:|---:|---:|---:|
| 1 | 84.946 | 76.698 | 9.202 |
| 2 | 86.293 | 78.541 | 9.104 |
| 3 | 87.096 | 76.368 | 10.300 |

A paired saving is baseline minus candidate for the corresponding pair. The median paired difference is not necessarily the difference of the two medians. Twelve pairs are a compact comparison, not a confidence interval or performance guarantee.

## Collector-only comparison

This earlier experiment kept the entire RC1 script unchanged except for replacing its marked process collector. It isolates the ranking/metadata changes from the CPU parser and renderer. There were 12 live pairs, six 1,000-process pairs and four 4,096-process pairs at each row limit. Variant order alternated; limits were interleaved.

| Processes | Limit | RC1 median ms | Improved collector median ms | Median paired saving ms |
|---|---:|---:|---:|---:|
| live | 1 | 81.218 | 80.366 | 1.523 |
| live | 2 | 83.358 | 81.332 | -1.595 |
| live | 3 | 83.533 | 81.156 | 1.866 |
| 1000 | 1 | 383.227 | 345.892 | 34.386 |
| 1000 | 2 | 397.374 | 368.788 | 26.533 |
| 1000 | 3 | 422.270 | 391.208 | 34.792 |
| 4096 | 1 | 1047.902 | 892.971 | 163.465 |
| 4096 | 2 | 1137.436 | 943.975 | 171.412 |
| 4096 | 3 | 1180.311 | 980.440 | 201.006 |

The collector-only live differences are small and inconsistent; they do not establish a useful small-host speedup. The large-list comparison supports the measured benefit of rejecting nonleaders before helper calls and formatting. The collector changes add seven explicit lines (173→180; 9,218→9,760 bytes); the collector itself is not claimed to have become smaller.

The complete runtime also grew, from 82,169 bytes / 1,511 lines to 84,426 bytes / 1,553 lines. These exact counts are recorded in rc2-source-size.json. Performance improvements do not imply that the source file became smaller.

The fixtures contain increasing RSS in scan order, so each subsequent process enters the RAM leaders. This deliberately exercises ranking insertion and makes the row-limit effect more pronounced than a small ordinary process list. It does not create thousands of real processes.

Every captured process is still considered for CPU/RAM. I/O stops at its cooperative allowance and the output labels the remaining coverage as partial. Reducing the row limit does not make inspecting only the first few PIDs correct.

The first attempted collector optimization produced inconsistent/noise-scale timings. Its original raw data is retained as rc2-collector-comparison-first.json; it is historical exploratory evidence, not the basis for the final speed claims.

## Final release at large process counts

| Fixture processes | Runs | Final median ms | P95 ms | Additional capture coverage |
|---:|---:|---:|---:|---|
| 1000 | 5 | 382.384 | 402.243 | I/O coverage 217/1000; collection budget reached |
| 4096 | 5 | 985.390 | 1065.134 | I/O coverage 223/4096; collection budget reached |

These are the complete final release results, separate from the collector-isolation experiment. The 400 ms overall allowance is cooperative, not a hard completion bound: CPU/RAM parsing of a large captured process list can continue after I/O collection stops. Unknown I/O is never converted into zero.

## Isolated CPU parser

Twenty alternating pairs after one warm-up pair, using synthetic /proc/cpuinfo and /proc/stat records. The timer encloses only the extracted parser code; it excludes process startup, all other collectors and rendering. Every iteration checked the model string and logical CPU count. Raw historical data is preserved unchanged.

| Logical CPUs in fixture | RC1 parser median ms | RC2 parser median ms | Median paired saving ms |
|---:|---:|---:|---:|
| 9 | 3.300 | 0.769 | 2.442 |
| 32 | 4.370 | 0.474 | 3.881 |
| 256 | 29.849 | 2.958 | 26.597 |

The nine-CPU case varied substantially between a preliminary observation (1.089→0.188 ms) and the final recorded set (3.300→0.769 ms). The table is one recorded run set, not a stable absolute latency estimate; no speed claim is based on that nine-CPU microbenchmark.

A 32-CPU synthetic record is not a measurement of the workshop EPYC host. The portable reproduction tool retains the same parser extraction, synthetic fields and timing loop; it accepts explicit source files instead of relying on Git HEAD.

## Environment and remaining limits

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

- The host had only two baseline visible processes. These measurements do not predict a machine with different services, account databases, mount layout or workloads.
- No caches were dropped. First-run numbers are first observations, not guaranteed cold-cache results.
- The isolated EXT-IT comparison in benchmark-results.md runs different feature sets under the same private /etc overlay; it is contextual evidence rather than a feature-equivalent RC1/RC2 comparison.
- ptrace/strace was denied by the execution environment. No syscall count or one-process execution claim is made.
- Profile stage values, whole-runtime distributions and synthetic parser timings are separate experiments; their medians should not be added or subtracted to invent an unmeasured total.

## Reproduce

From standalone/, obtain the RC1 script from the published RC1 revision and verify its SHA-256 against the source table above. The following uses that file as /path/to/rc1.sh. Run serially on an otherwise idle host; no host login files are installed or changed.

```bash
python3 tools/benchmark.py --runs 100
python3 tools/compare_releases.py --baseline /path/to/rc1.sh --candidate workshop-motd.sh --scope whole --live-pairs 12
python3 tools/compare_releases.py --baseline /path/to/rc1.sh --candidate workshop-motd.sh --scope collector --live-pairs 12 --fixture-pairs 6 --scale 1000 --output evidence/collector-1000-recheck.json
python3 tools/compare_releases.py --baseline /path/to/rc1.sh --candidate workshop-motd.sh --scope collector --live-pairs 12 --fixture-pairs 4 --scale 4096 --output evidence/collector-4096-recheck.json
python3 tools/compare_cpu_parser.py --baseline /path/to/rc1.sh --candidate workshop-motd.sh
```

The two collector recheck commands use the same per-fixture pair counts as the historical experiment. Their warm-up/load history and raw timing values will differ. The final CPU-parser recheck writes a new file by default, preserving the historical sample.

To repeat the optional upstream context, append `--upstream /path/to/ext-it/motd/10-system-info.sh` to the first command. The measured upstream source SHA-256 was `0a70f9316b067d280d0b18613d2c15c7dd34b3962e9774e4204f6f99086e821f`.

## Evidence files

- benchmark.json and ../benchmark-results.md: 100-run final benchmark, stage profile, scaling and optional upstream context.
- rc2-release-comparison.json and rc2-release-comparison.md: complete RC1/final-RC2 paired runs, exact source/harness hashes and coverage per observation.
- rc2-collector-comparison.json: final collector-only experiment, original raw samples.
- rc2-collector-comparison-first.json: retained exploratory attempt.
- rc2-cpu-parser-comparison.json: exact original CPU-parser microbenchmark data.
- ../tools/compare_releases.py and ../tools/compare_cpu_parser.py: portable development-only reproduction tools.
