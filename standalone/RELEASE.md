# Interactive Workshop MOTD 3.0.0 — RC 2

Prerelease tag: `workshop-v3.0.0-rc.2`. Source branch: `new`.
The runtime reports `3.0.0-rc.2`.

RC2 refines the single-file EXT-IT derivative in `standalone/`: process panels use the observations they have, their maximum is easy to change, sessions remain uncapped, and unavailable process data offers a useful next command. The repository's original Python configurator is unchanged by this component release.

## What changed from RC1

- **Variable process sections:** default maximum three per CPU, RAM and I/O table; `--top N` accepts 1–10 for a manual invocation. One observed row displays once, two display twice, and missing observations do not create blank headings or dash rows. CPU/RAM rankings are independent.
- **All sessions:** the process maximum never caps sessions. One session occupies one data row at ordinary widths; all 30 are retained in the large-session regression. Narrow widths wrap records naturally. Zero sessions become one compact status line that distinguishes a provider reporting none from unavailable providers.
- **Actionable fallback:** missing CPU/RAM data suggests installed `htop` or `top`; missing or partial I/O can suggest installed `iotop`, otherwise the actual script path with `--doctor`. Suggestions are not run or installed. Deliberately disabled sections generate no hints.
- **Less work per candidate:** reject nonleading candidates before formatting their rows, avoid disabled metric rankings, and check I/O readability before opening process metadata. All captured CPU/RAM candidates are still considered; I/O coverage remains explicit and bounded by its collection allowance.
- **Faster hardware parsing:** count kernel logical-CPU records and stop model parsing once a nonempty model is found. Retain full-file fallback for missing count information. Hardware-disabled configurations skip those files.
- **Boundary fixes:** reject overflowing width inputs before arithmetic; accept decimal leading-zero thresholds; fall back for invalid/reversed warning thresholds; silently handle a process status file disappearing during collection.
- **Code cleanup:** remove unused state and duplicate I/O rendering loops. Additional validation and fallback behaviour make the complete script slightly larger. The release does not trade ownership checks, sanitisation or process-identity checks for a smaller line count.

V3's existing process-first collection, whole-disk capacity inventory, Debian session parsing, profile backups, startup diagnostics and optional Fastfetch suppression remain included.

## Install or upgrade

Download the attached `workshop-motd.sh`, then run:

```bash
sudo bash ./workshop-motd.sh --install
```

From the repository's `new` branch:

```bash
sudo bash ./standalone/workshop-motd.sh --install
```

Open a new interactive SSH connection. Only the Bash runtime is installed; tests and preview tools remain development files. No Python, background sampler, configuration companion or daemon is required at login.

For a temporary maximum of one process per metric:

```bash
bash /etc/profile.d/workshop-motd.sh --show --top 1
```

For a permanent SSH default, edit `TOP_COUNT=3` in the marked company-defaults block of your deployment copy, then reinstall that copy. The supported range is 1–10; keep three for the workshop unless the shorter presentation itself is preferable. Existing inline customisations must be carried into a fresh release file before installation. A smaller maximum does not let the script skip inspecting arbitrary candidates while still finding the busiest ones.

Inspect startup configuration and collector reasons as the normal login account:

```bash
bash /etc/profile.d/workshop-motd.sh --doctor
```

Fastfetch suppression remains explicit: use `--install --suppress-fastfetch-ssh` if wanted, or `--install --keep-fastfetch-ssh` to undo it. Plain reinstall preserves a previous explicit choice. See the [complete instructions](https://github.com/Julesc013/motd/blob/workshop-v3.0.0-rc.2/standalone/README.md).

## Previews and verification

The release includes 80×50 colour previews for one row, two rows, the populated workshop fixture, unavailable process observations and bounded real workloads. The complete ZIP also contains 40×25, 80×25, 120×50 and 160×50 views, ASCII/plain/light-palette variants, original PTY ANSI transcripts, fixtures, test runners and raw benchmark observations.

Fixture previews are labelled **SIMULATED**. The live preview shows the preparation environment with a bounded CPU/RAM child and one 16 MiB regular-file write; neither is a new capture from Interactive's machine. No section is cropped merely to fit a screenshot. More sessions/devices can exceed 50 rows and enter normal terminal scrollback.

See the attached `verification-report.md`, `benchmark-results.md` and `rc2-comparison.md` for the final source hash, actual pass/block counts, end-to-end timings, per-stage observations and paired RC1/RC2 comparisons. [Tracked evidence](https://github.com/Julesc013/motd/tree/workshop-v3.0.0-rc.2/standalone/evidence) includes the first inconclusive optimization attempt as well as the final comparison. Small live-host process counts do not establish a material speedup from choosing one row instead of three. Large synthetic lists benefit more from avoiding repeated ranking and formatting work.

CPU and I/O remain lifetime averages, while RAM is current RSS. Cross-user I/O visibility depends on permissions and kernel policy; `iotop` can also require privileges and accounting support. The 400 ms collection budget is cooperative, not a hard total-runtime deadline. Optional probes stop, but ranking captured CPU/RAM rows and rendering continue. Large process lists can therefore exceed that allowance.

Traditional `last` history remains optional; no `wtmpdb` history provider was added. Updates read an existing local cache. Installer file replacements are individually staged; a runtime/profile change is not an atomic multi-file transaction. Backups and explicit partial-failure reports remain available. Tests use isolated system directories and an ephemeral SSH server; target-host PAM policy and unexecuted platforms are not certified.

`SHA256SUMS-release.txt` verifies downloaded assets. The complete ZIP's internal `SHA256SUMS` verifies extracted files. Release automation rechecks the runtime, runs the portable regression suites, reproduces the canonical 80×50 ANSI and PNG pixels, binds the tag to the verified commit, then downloads and checks uploaded assets before publishing the prerelease. Existing releases are not overwritten. EXT-IT attribution and the complete Apache-2.0 licence remain included.
