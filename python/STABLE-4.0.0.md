# Workshop MOTD 4.0.0 stable: changes and qualification

This release applies the requested presentation refinements to Python V4 RC1.
The release identity and exact runtime hash are recorded in [release.json](release.json).
The installed shape remains one Python program plus one small Bash SSH hook.
Collection still uses the same metric definitions, no sampling sleep and a
2,000 ms default cooperative allowance.

## Requested changes

| Area | Stable behavior |
|---|---|
| Prompt spacing | Human MOTD output ends with one empty line after the last message. JSON, help and diagnostic stream contracts remain separate. |
| Width | `MAX_WIDTH=100` caps the terminal layout, including its existing margins. The old published RC1 default was 160. |
| Header | The title is bold. All box edges use the dim accent style, with an explicit reset after the title so the right edge cannot inherit bold. |
| Accent | `ACCENT_COLOR=cyan` remains the default. `--accent` accepts eight standard ANSI colour names and `default`. |
| Semantic colours | `COLOR_CODED=true` keeps status and usage colours independent of the accent; `--no-color-coded` disables that coding. Global colour/capability controls remain authoritative. |
| Process annotations | `SHOW_PROCESS_DIAGNOSTICS=false` and `SHOW_PROCESS_HINTS=false` hide routine coverage/convention lines and tool suggestions. |
| Available data | Useful partial leaders remain visible; unpopulated CPU, RAM and I/O panels collapse independently. Valid readable zero values are retained. |

The CPU and disk-I/O titles continue to identify lifetime-average semantics.
Current sessions remain uncapped and distinct from the process row maximum.
Permission restrictions and missing observations remain in `--json` and
`--profile`; the quiet presentation does not convert them into healthy zeros.

For temporary colour changes:

```bash
python3 -I -S workshop-motd.py --show --accent magenta
python3 -I -S workshop-motd.py --show --accent blue --no-color-coded
```

For process explanation and hints on demand:

```bash
python3 -I -S workshop-motd.py --show --profile
python3 -I -S workshop-motd.py --show --set SHOW_PROCESS_DIAGNOSTICS=true --set SHOW_PROCESS_HINTS=true
```

Persistent settings stay in the marked literal `DEFAULTS` block. The
[installation guide](README.md) describes validation and all supported options.

## Upgrade behavior

Use the new downloaded file with the ordinary installer:

```bash
sudo /usr/bin/python3 -I -S ./workshop-motd.py --install
```

For a recognized RC1 installation, a width equal to the old factory default of
160 becomes 100. Other widths, including 120, survive. A deliberate choice of
160 is indistinguishable from that old factory value; set it back to 160 after
the upgrade if desired. New settings receive their stable defaults. Subsequent
ordinary reinstalls retain the resulting values. Existing ownership, integrity,
profile-block and rollback checks remain in force.

## Fresh qualification records

The [stable qualification manifest](evidence/stable-qualification.json) binds
the runtime, test logs, captures and benchmark inputs by SHA-256. Its version and
reference identity are checked by the release packager. The records are:

| Record | Scope |
|---|---|
| [Actual-interpreter matrix](evidence/stable/tests-matrix.json) | Current source, actual interpreter versions, unittest counts, exit codes and full logs |
| [Stable terminal captures](examples/stable/) | Current captured ANSI bytes, PNGs, terminal geometry, accent variants and adaptive process examples |
| [Short end-to-end workload check](evidence/stable/stress.json) | Current source, actual process populations, complete invocation timings, exit status and separate diagnostic observations |

All **135 unittest methods passed without skips** on actual Python **3.8.20,
3.12.16 and 3.13.5**, with the frozen runtime hash unchanged. These include the
new spacing, default-width, header-style, accent/semantic-colour, compact-panel,
diagnostic opt-in and RC1-upgrade regressions. The source comparison found the
collector functions' ASTs unchanged from RC1.

The fresh gallery contains **17 PTY captures and 24 PNGs**, plus a separate
loaded capture from the benchmark. Both the canonical 80×50 and 100×50 captures
occupy 45 rows including the final cursor, with no scrolling. Other cases cover
terminal widths, plain/ASCII modes, accent choices and adaptive process rows.

The short benchmark ran **240 normal pipe invocations and 20 colour PTY
invocations**, all with exit status zero. The following default top-three rows
have 30 observations each; durations include interpreter startup through exit:

| Additional processes / workload | Median ms | P95 ms | Maximum ms |
|---|---:|---:|---:|
| 0 / small idle environment | 54.77 | 73.76 | 93.54 |
| 1,000 / sleeping | 55.29 | 78.69 | 83.64 |
| 1,000 / active CPU, memory and regular-file work | 55.38 | 68.99 | 81.87 |
| 4,000 / active CPU, memory and regular-file work | 88.89 | 119.17 | 121.19 |

The separate 20-run colour PTY measurement had a 56.60 ms median, 63.63 ms P95
and 66.86 ms maximum. The largest duration across all timed invocations,
including top-one cases, was 131.76 ms. Eight separate diagnostic invocations
reported complete scans with readable I/O coverage of 3/3, 1,003/1,003 or
4,003/4,003 as applicable, no partial status and no collection timeout. All
workload children were cleaned up, returning to the two-process test baseline.

The quiet timed output does not expose its per-invocation coverage; those records
explicitly say status is unknown. The diagnostic observations establish their
own completeness, not the completeness of every neighboring timing sample.
These measurements describe this test environment and do not establish a
universal latency bound or physical workshop/disk-throughput result.

The release gate requires successful actual Python 3.8 evidence, current-source
terminal reports, matching transcript/image hashes, no horizontal overflow, and
both 80×50 and 100×50 default captures. It also checks benchmark invocation exits
and the separately instrumented process-collection observation. The normal quiet
timing output no longer carries a coverage footer, so per-timed-invocation
completeness is not inferred from an absent line.

Hosted CI runs the actual Python 3.8, 3.11, 3.12, 3.13 and 3.14 interpreters. Its
preview job reproduces the current ANSI bytes, terminal text and decoded PNG
pixels. Publication builds from committed source, uploads a draft, downloads the
assets and verifies their hashes, then publishes stable 4.0.0 with
`prerelease=false`. Existing releases and tags pointing elsewhere are refused.

The capture tools render output emitted by the production executable in a real
pseudo-terminal. Fixture output is visibly marked **SIMULATED**. Terminal themes
can map the same ANSI colour codes to different RGB values. Live PIDs, sessions
and resource readings naturally differ between invocations and machines.

## Historical evidence and limits

The source archive retains the RC1 [performance report](BENCHMARKS.md),
[verification report](VERIFICATION.md), [postmortem](POSTMORTEM.md),
[gallery](examples/README.md) and their raw records unchanged apart from explicit
historical scope banners. Their source hash is
`a9a56c9461607c8c578c829e07555e766f2de611c6ab5b26144bf8a71e1bc1cd`.
They document RC1, including its extensive process-load and private SSH checks;
they are not relabelled as fresh full stress/SSH qualification for stable 4.0.0.

The physical workshop machine's complete SSH/PAM configuration and physical
block-I/O accounting still require observation there. The earlier environment's
regular-file workload did not expose nonzero storage-byte counters, although its
read/write character counters advanced. Deterministic tests validate nonzero
ranking and permission failures. This presentation release does not remove those
measurement limits or change lifetime-average CPU/I/O into interval samples.

## Reproduce the default preview

From the extracted archive's `workshop-motd/` directory:

```bash
python3 -I -S tools/capture.py --fixture tests/fixtures/workshop --out /tmp/motd-4-preview --size 80x50
cmp examples/stable/workshop-80x50.ansi /tmp/motd-4-preview/workshop-80x50.ansi
python3 -I -S -B -m unittest discover -s tests -v
```

Use `--size 100x50` to exercise the new default width cap. Fresh preview hashes
are recorded in the capture reports and release checksum manifest. No generated
preview or test file is needed by the installed SSH greeting.
