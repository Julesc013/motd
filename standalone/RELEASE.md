# Interactive Workshop MOTD 2.0.0 — RC 1

GitHub prerelease tag: `workshop-v2.0.0-rc.1`. Source branch: `new`.

This is the separately qualified single-file EXT-IT derivative under `standalone/`.
The existing configurator remains at its existing version and is not part of this
component's version numbering. The runtime's `--version` reports `2.0.0`; this
first GitHub publication is marked as a prerelease.

## Install

Download the attached `workshop-motd.sh` and run:

```bash
sudo bash ./workshop-motd.sh --install
```

From this repository branch, use `sudo bash ./standalone/workshop-motd.sh --install`.
Open a new interactive SSH connection. Only the Bash file is installed; Python,
tests and preview tools are development dependencies only.

## Included

- One installed file with inline company defaults, install/uninstall and guarded
  migration of the earlier managed packages.
- Hardware, resources, relevant services, all reported current sessions and
  top-three CPU, RSS RAM and combined read/write storage process tables.
- Shared terminal geometry; narrow, ASCII, plain and coloured output.
- Deterministic fixtures, bounded live workloads, real SSH/protocol tests,
  original ANSI captures, PNG previews and per-stage/end-to-end timing evidence.
- EXT-IT Apache-2.0 provenance and licence.

## Qualification

89 automated checks passed, with no recorded failures. Five integration checks
were explicitly blocked. Tested on Debian 13, Bash 5.2, x86_64 and OpenSSH 10.0p2.
The tested runtime bytes are unchanged in this publication:

```text
9f0ff94ca6942a8ced9860c537c7544f2b792197a17ef5c756cfc8a4542527c9  workshop-motd.sh
```

CPU and I/O are lifetime averages; readable cross-user I/O depends on permissions.
SSH tests used `UsePAM=no`. ControlMaster was blocked; real rsync/tmux/screen and
ShellCheck were unavailable. Other platforms and the actual workshop machine
remain unverified. The 400 ms collection budget is cooperative, not a hard total
runtime ceiling. See [verification-report.md](verification-report.md) and
[benchmark-results.md](benchmark-results.md) for exact observations and limits.

## Complete package and source archives

Download the attached **`workshop-motd-2.0.0.zip`** for the exact reviewed package,
including `SHA256SUMS` and `provenance/history.bundle`. Those two generated
packaging files are deliberately not committed. The README's history-bundle
cloning command applies to the attached ZIP. GitHub's automatically generated
source archives contain the repository, including the older configurator, with
this component under `standalone/`.

Reviewed ZIP SHA-256:

```text
efef4fe2fae8ee1e1af80c1b82da80e949b58038f77ce5b19d7401c99d2329b3  workshop-motd-2.0.0.zip
```

The release's `SHA256SUMS-release.txt` verifies downloaded release assets. The
ZIP's internal `SHA256SUMS` verifies files after extraction. The two manifests
serve different purposes.

The workshop PNG uses visibly labelled simulated data; the live PNG uses actual
preparation-container data with bounded workloads. Neither depicts the user's
actual workshop host. All 80×50 source ANSI and additional size variants remain
in the complete package and tracked source.
