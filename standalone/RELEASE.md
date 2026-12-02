# Interactive Workshop MOTD 3.0.0 — RC 1

Prerelease tag: `workshop-v3.0.0-rc.1`. Source branch: `new`.
The runtime reports `3.0.0-rc.1`.

This release improves the single-file EXT-IT derivative in `standalone/` using the supplied Debian workshop terminal captures and notes. The existing Python configurator has its own version and is unchanged by this component release.

## Fixes in V3

- **Process tables get priority.** One bounded `ps` snapshot runs before optional probes, with a 200 ms process allowance inside the 400 ms collection budget. Slow session/service probes no longer consume that opportunity first. No sampling delay was added.
- **Storage presentation is cleaner.** Keep the root filesystem usage bar; list whole-disk device names and capacities separately. Partition, firmware-variable and additional mountpoint rows are removed. Filesystem usage is not misrepresented as physical-disk usage.
- **Session columns and duplicates are corrected.** Parse service-prefixed `who` rows and both ISO/month-date formats, then reconcile logind records conservatively while retaining separate sessions across accounts.
- **Empty optional sections disappear.** Unavailable process tables, unknown optional services, missing update-cache data and empty history no longer fill the dashboard with placeholders. Known zeros, observed failures and required-service unknown/missing states remain meaningful data. `--profile` retains diagnostic reasons.
- **Startup inspection is available.** `--doctor` reports known Fastfetch startup references without executing or printing their source and includes live timing/provider diagnostics.
- **Fastfetch suppression is optional.** `--install --suppress-fastfetch-ssh` suppresses ordinary Fastfetch calls in interactive SSH Bash logins while preserving local terminals. `--install --keep-fastfetch-ssh` undoes it. Normal installation preserves an earlier explicit choice and otherwise leaves Fastfetch unchanged.
- **Installation handles the observed profile issue.** Recognise Debian 13's profile dispatch without a trailing slash; preserve the previous explicit hook; add a guarded owned fallback only when needed. Back up changed runtime/profile files and refuse modified or duplicate owned blocks.

## Install or upgrade

Download the attached `workshop-motd.sh` and run:

```bash
sudo bash ./workshop-motd.sh --install
```

From the repository's `new` branch:

```bash
sudo bash ./standalone/workshop-motd.sh --install
```

Open a new interactive SSH connection. Only the Bash runtime is installed; Python, tests and preview tools are development dependencies. Inspect startup configuration as the normal login account with:

```bash
bash /etc/profile.d/workshop-motd.sh --doctor
```

Suppression is not automatic: absolute-path calls, `command`/`env` bypasses, later aliases/functions and pre-shell/PAM calls are outside the wrapper. See [installation and Fastfetch instructions](https://github.com/Julesc013/motd/blob/workshop-v3.0.0-rc.1/standalone/README.md).

## Verification and limits

The complete package includes regression tests, deterministic fixtures, bounded live workloads, raw PTY ANSI captures, PNG previews and per-stage/end-to-end timing evidence. See the attached `verification-report.md` and `benchmark-results.md`, or their [tracked verification](https://github.com/Julesc013/motd/blob/workshop-v3.0.0-rc.1/standalone/verification-report.md) and [benchmark](https://github.com/Julesc013/motd/blob/workshop-v3.0.0-rc.1/standalone/benchmark-results.md) versions, for the final runtime hash, exact check results and unverified environments.

CPU and I/O are lifetime averages; cross-user I/O visibility depends on permissions. The 400 ms budget is cooperative, not a hard runtime deadline. Existing update data is only a local cache. Debian 13 replaced the old `last` provider; this release has no `wtmpdb` history provider, so missing history is omitted.[^history] Installer file replacements are individually staged, but a runtime/profile update is not an atomic multi-file transaction; partial failure is reported and backups retained.

The workshop PNG is visibly labelled simulated fixture data. The live PNG shows the preparation environment with bounded workloads. Neither is a new capture from the actual workshop host. The supplied evidence informed regression tests; production-host behaviour remains to be confirmed locally.

`SHA256SUMS-release.txt` verifies downloaded release assets. The complete component package's internal `SHA256SUMS` verifies extracted contents. GitHub's automatic source archives contain the broader repository with this component under `standalone/`; tracked Git history and this release tag provide implementation provenance. EXT-IT attribution and the complete Apache-2.0 licence remain included.

[^history]: [Debian 13 release notes: the login-history commands were replaced](https://www.debian.org/releases/trixie/release-notes/issues.en.html#the-last-lastb-and-lastlog-commands-have-been-replaced). The service-prefixed session format is documented in [Debian bug #1080330](https://bugs.debian.org/1080330). Sources consulted 2026-12-02.
