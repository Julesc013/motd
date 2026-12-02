# Interactive Workshop MOTD 4.0.0-rc.1 — Python

V4 replaces the standalone Bash runtime with a standard-library Python program while keeping the released V3 RC2 default presentation exactly. The normal 80×50 ANSI output and PNG are byte-identical to the prior release.

## Install

Download the `workshop-motd.py` asset and run:

```bash
sudo /usr/bin/python3 -I -S ./workshop-motd.py --install
```

Exactly two active files are installed: the Python runtime and a small Bash profile hook. Automatic output is limited to interactive Bash SSH logins with a terminal, once per session. The installer migrates reviewed V3 RC2 literal settings, preserves unrelated startup text, checks managed-code ownership and retains inactive recovery backups.

## Changes

- One direct procfs scan for CPU, RSS and storage-I/O leaders; no sampling sleep.
- Default three leaders, configurable 1–100, with variable section heights. Current sessions remain uncapped.
- Default overall collection allowance raised to **2 seconds**; the process scan inherits it. `--timeout-ms 0` disables the overall deadline.
- Inline company settings plus validated `--set`, `--dump-settings`, `--json`, colour/Unicode controls and detailed timing/coverage diagnostics.
- Python **3.8+ compatibility**, standard library only. Prefer the maintained Python provided by the target distribution.
- Explicit partial/permission reporting, conservative session matching, trusted-interpreter installation and guarded migration of Bash settings.

## Qualified results

All **116 unittest methods** pass on real Python 3.8.20, 3.12.16 and 3.13.5. The suite includes 30 real-PTY comparisons against RC2. Real private OpenSSH checks: **18 passed, 5 explicitly blocked** by control-socket restrictions or absent optional programs.

Final performance evidence includes **1,700 Python pipe invocations and 100 colour 80×50 PTY invocations**, with zero nonzero exits or collection cutoffs. Top-three median time was **52.48 ms with 1,000 loaded children** and **85.45 ms with 4,000**. The deliberately contended single-CPU case reached **267.41 ms** at its slowest observed invocation. These are results from the documented test environment, not guarantees for the workshop hardware.

The regular-file I/O worker performed actual reads/writes, but this environment reported zero block-storage byte counters. Nonzero read/write ranking is validated with fixtures; physical disk-throughput accounting remains a deployment check.

## Included material

- [Installation and configuration guide](README.md)
- [Verification and limitations](VERIFICATION.md)
- [Performance results, complexity and raw evidence](BENCHMARKS.md)
- [Python V4 postmortem](POSTMORTEM.md)
- [Conditional C V5 premortem](V5-PREMORTEM.md)
- Exact 80×50 dark/light previews, a real loaded-environment preview, adaptive-row examples, raw ANSI transcripts, fixtures and development tools.

C remains a contingency. No C MOTD runtime is included or scheduled by this release. The complete source archive and individual assets are covered by SHA-256 manifests.
