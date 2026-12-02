# Interactive Workshop MOTD 3.0.0-rc.2

A single installed Bash file, derived from [EXT-IT/motd](https://github.com/EXT-IT/motd), for a Linux workshop machine. It shows a verbose, coloured overview once when an interactive Bash SSH login starts. There is no production Python dependency, separate configuration file, background sampler, timer or cache.

This is the standalone component on the [`new` branch](https://github.com/Julesc013/motd/tree/new/standalone), released as the [`workshop-v3.0.0-rc.2` prerelease](https://github.com/Julesc013/motd/releases/tag/workshop-v3.0.0-rc.2). Its version is separate from the repository's Python configurator.

V3 addresses the supplied Debian workshop captures: optional probes could consume the collection budget before `ps`; newer `who` output shifted session columns; firmware and partition mount rows cluttered the resource section; and unavailable providers left empty tables. It preserves the existing dashboard style while correcting those behaviours. Fastfetch suppression is an explicit option because the notes leave that preference undecided.

RC2 makes the process maximum directly selectable with `--top N`, retains only observed rows, adds an actionable command hint when process data cannot be shown, and keeps every reported session. It reduces work on process candidates that cannot enter the displayed leaders and shortens CPU-model parsing on large machines. The installed artifact remains one Bash file.

## Install

Download `workshop-motd.sh` into any convenient directory on the target machine, then run:

```bash
sudo bash ./workshop-motd.sh --install
```

The command installs that same file as `/etc/profile.d/workshop-motd.sh`, owned by `root:root`, mode `0644`. A Bash profile hook is sourced, so executable permission is unnecessary. Open a **new interactive SSH connection** to see it automatically. The original EXT-IT clone is not required after this installation.

The installer recognises common `/etc/profile.d` loops, Debian 13's `run-parts --list … /etc/profile.d` form, and the explicit source line from the earlier local installation. A trailing slash is not required. If no recognised dispatch exists, it backs up `/etc/profile` and prepends a guarded, owned fallback block. This is a static inspection, so verify the result in a new SSH login. Existing recognised profile text is otherwise preserved.

From a checkout of this repository's `new` branch, run from its root:

```bash
sudo bash ./standalone/workshop-motd.sh --install
```

To inspect the file's actual current-host output before installation:

```bash
bash ./workshop-motd.sh --show
```

To check that the installed file matches your download:

```bash
cmp ./workshop-motd.sh /etc/profile.d/workshop-motd.sh
```

No output and exit status zero means the bytes match. Download `SHA256SUMS-release.txt` alongside the release file to verify downloaded assets:

```bash
sha256sum --check --ignore-missing SHA256SUMS-release.txt
```

The complete component package also includes an internal `SHA256SUMS` manifest for its extracted contents. GitHub's automatic repository source archives include the broader configurator, with this component in `standalone/`.

## Everyday commands

```bash
# Show current data manually, even from a local terminal.
bash /etc/profile.d/workshop-motd.sh --show

# Show at most one process per metric for this invocation; sessions stay uncapped.
bash /etc/profile.d/workshop-motd.sh --show --top 1

# Plain ASCII output, suitable for saving in a log.
bash /etc/profile.d/workshop-motd.sh --show --plain --ascii

# Check the 80-column layout and write stage timings to a separate file.
bash /etc/profile.d/workshop-motd.sh --show --width 80 --profile 2>motd-timings.tsv

# Locate Fastfetch startup references and show live collector diagnostics.
bash /etc/profile.d/workshop-motd.sh --doctor

# Optional bounded fail2ban/Docker details, if available and permitted.
bash /etc/profile.d/workshop-motd.sh --show --details

# Administrator view, when the login account cannot read other users' I/O.
sudo bash /etc/profile.d/workshop-motd.sh --show

# Remove the runtime and its exact owned profile blocks; retain backups/notices.
sudo bash /etc/profile.d/workshop-motd.sh --uninstall
```

The administrator view is an explicit manual command. The automatic login path runs as the login user and never invokes sudo. Root access inside a container still cannot reveal processes outside its PID namespace or bypass all host restrictions.

`--profile` writes a timing table followed by `#` comment records to stderr. Those records distinguish timeouts, missing commands, nonzero exits, unavailable providers and exhausted allowances. Consumers of the timing TSV must skip comment lines. `--doctor` adds startup inspection, then shows a plain dashboard and the same live diagnostics; it makes no installation changes. Hidden optional sections are not evidence that the corresponding service or resource is healthy.

## Fastfetch: inspect first, suppress only if wanted

Run `--doctor` as the normal workshop account so it inspects that account's `HOME`. It reports Fastfetch references in known system and user startup files by **path and line number**, without printing their contents or executing them. References can be comments; inspect the reported lines locally to determine which call actually runs. The scan stops at 10,000 lines per file and skips files over 1 MiB. It does not follow arbitrary sourced files or inspect other users' home directories.

To suppress ordinary Fastfetch calls in interactive SSH Bash logins while retaining local-terminal behaviour:

```bash
sudo bash ./workshop-motd.sh --install --suppress-fastfetch-ssh
```

To undo that choice:

```bash
sudo bash ./workshop-motd.sh --install --keep-fastfetch-ssh
```

An ordinary `--install` preserves a prior explicit suppression choice; a fresh install leaves Fastfetch alone. Suppression adds an exact owned `/etc/profile` prelude that prepares a Bash function before other login code. It does not rewrite arbitrary startup commands or replace the Fastfetch executable. Within a suppressed SSH login, use `command fastfetch` for a deliberate manual invocation.

Absolute-path calls, `command fastfetch`, `env fastfetch`, later aliases/function redefinitions, and PAM or `~/.ssh/rc` execution before the login shell are outside that wrapper. There is no claim that the supplied capture identifies the actual calling file on the workshop host: `--doctor` is the local inspection step. Uninstall removes the exact owned prelude; it refuses edited or duplicate owned blocks.

## Automatic display policy

All of these must be true: the file is being sourced by Bash, the shell is interactive and a login shell, SSH has supplied `SSH_CONNECTION` and `SSH_TTY`, and standard output is a terminal. An inherited marker keyed to the SSH connection and terminal suppresses repeats in nested shells.

Consequently, the tested hook stays silent for local terminal creation, ordinary subshells, nested login shells in the same SSH session, remote commands, and forced-TTY remote commands. Actual SFTP and legacy SCP binary transfers were verified. A new independent interactive SSH connection receives its own overview. A manually invoked `--show` always renders when requested.

The script does not change SSH/PAM configuration, `/etc/motd`, `/etc/issue`, or vendor policy notices. Existing PAM or distribution messages may therefore still appear independently. This hook is separate from PAM's `.hushlogin` handling; it does not implement a per-user opt-out file.

## What the default shows

| Section | Default behaviour |
|---|---|
| Identity and hardware | User, hostname, OS, architecture, virtualization type, kernel, CPU model and logical CPU count |
| System state | Uptime, load averages, relevant local IPv4/IPv6 addresses |
| Resources | RAM and swap usage bars; root filesystem usage; whole-disk device names and capacities |
| Services | One batched systemd state query for recognised installed units; observed inactive, failed and masked states remain visible; unknown optional rows are hidden |
| Updates | A readable existing update-notifier count, including a known zero; omitted when the cache is unavailable; reboot-required notice when present |
| Top CPU | Up to three observed processes by `ps` CPU lifetime percentage |
| Top RAM | Up to three observed processes by current RSS, in MiB |
| Top disk I/O | Up to three readable processes ranked by lifetime read-plus-write byte rate; separate read, write and combined MiB/s columns |
| Current sessions | Every reported session across accounts, including multiple terminals for the same user; `who`, logind and current SSH metadata are reconciled conservatively; no process-count cap |
| Recent logins | Up to three readable completed login records for the current account from `last`; omitted when unavailable or empty |

The service catalogue includes SSH, FTP, TFTP, RDP, SMART daemon, Samba, NFS, DNS/PXE, DHCP, firewall, databases, web servers, monitoring, backup and security services. Only recognised installed services with useful observed states are normally displayed. Add company-required units to `REQUIRED_SERVICES` to retain explicit `missing` or `unknown` rows when a requirement cannot be established.

`SMART:up` describes a daemon state, not a drive health result. Likewise, `SSH:up` means systemd reports the unit active; it is not an end-to-end connection test.

**Storage has two different measurements.** `Root /` is the only filesystem usage bar, from `df -PTk /`. Rows such as `Disk: /dev/sda 931.5 GiB` report a whole-disk device's capacity from sysfs. Partition and additional mountpoint rows, including `/boot/efi` and firmware variables, are not displayed. The inventory excludes loop, RAM, mapper, software RAID and optical devices, hidden device paths and internal MMC boot areas. A virtual machine can expose virtual whole disks; a hardware RAID controller can expose a logical disk rather than its individual drives. Kernel visibility determines the inventory.

Root filesystem usage is never assigned to an assumed parent disk: LVM, RAID and other arrangements can span devices, and raw disks do not have a meaningful filesystem-used percentage. The collector reads existing kernel metadata without invoking SMART, scanning devices or mounting anything.

Process tables contain only the rows actually observed, up to the configured maximum. One observed process produces one row per enabled metric; two produce two; a real zero CPU or I/O value is still a valid observation. Adjacent CPU/RAM panels use the larger observed row count, so a shorter neighbour may have empty cells but no extra whole placeholder rows. Sessions are independent: one session has one data row at ordinary widths, while 30 sessions retain all 30. Narrow terminals can wrap a record onto multiple physical lines.

Empty process tables and their column headings are omitted. If CPU/RAM observations are unavailable, the dashboard shows one `Top processes: run htop` hint when `htop` is installed, otherwise `top` when available. Missing or partial I/O observations get a `Disk I/O` hint for installed `iotop`, or a shell-quoted invocation of this script with `--doctor`. No suggested command is launched or installed. `iotop` can require privileges and kernel accounting support; see its [Debian manual](https://manpages.debian.org/trixie/iotop/iotop.8.en.html). If all process observations are missing, one shared hint keeps the display compact. Disabled sections generate no hints.

An empty session list becomes one `Sessions:` status line, distinguishing a successful provider reporting none from unavailable providers. Missing memory/storage observations, unknown optional service states, absent update data and empty recent history are omitted. A populated I/O table retains its coverage/measurement note; detailed absence and timeout reasons remain available through `--profile` or `--doctor`. Long diagnostic command paths wrap at the terminal width and must be rejoined if copied from several screen lines.

Default colours use standard ANSI foreground colours with no forced background. Warnings and states also have text labels. `NO_COLOR`, `TERM=dumb`, ASCII fallback and explicit plain mode are supported. All observed names and strings are sanitised for terminal controls; non-ASCII data characters become `?` to keep cell widths predictable without a Unicode-width runtime library. Decorative borders can remain Unicode in a UTF-8 terminal.

At 80 columns, the header and full dividers share a 76-cell width and two-cell left margin. CPU and RAM occupy aligned adjacent panels when both have data; narrow terminals stack sections. Device names remain readable rather than becoming clipped mountpoint labels. Terminal themes and fonts can change the exact colours and glyph shapes.

All collected session and whole-disk rows are retained. A host with many sessions or devices can legitimately need more than 50 rows; excess output enters normal scrollback. The representative 80×50 fixture is checked separately from these larger cases. There is no pager, screen clear, alternate screen, cursor movement or refresh loop.

## The observation model

This implementation takes one `ps` observation and reads cumulative kernel counters. It never deliberately sleeps to create a measurement interval.

**CPU is a lifetime average.** `ps %cpu` reports CPU time divided by elapsed process lifetime. 100% is one fully used logical CPU; a multithreaded process can exceed 100%. A sustained job that has been active since launch is a useful match for this model. A long-running daemon that only recently became busy can be understated. See the [procps `ps` manual](https://man7.org/linux/man-pages/man1/ps.1.html).

**RAM is current RSS.** This is resident physical memory attributed to that process, not private/proportional memory. Shared pages can appear in several processes' RSS. The script does not read expensive proportional-memory details for every process.

**I/O is lifetime storage accounting divided by process age.** The collector reads `/proc/PID/io` `read_bytes` and `write_bytes`, obtains start time from `/proc/PID/stat`, and refreshes uptime close to each observation. It checks process identity before and after to reject PID reuse, handles fractional young-process ages, and guards integer overflow. It ranks the combined rate while showing read and write separately. These counters can include waited-for children and have filesystem/cache/writeback semantics; this is not an instantaneous hardware-throughput meter. See the [Linux `proc_pid_io` manual](https://man7.org/linux/man-pages/man5/proc_pid_io.5.html).

**Permission coverage is explicit.** Linux restricts access to another process's I/O accounting. A normal workshop login may see CPU/RAM for a root-owned `dd` while being unable to read that job's I/O counters. A populated I/O table ranks the readable subset and states coverage/unreadable counts; if none can be read, the table is omitted. An unreadable value is never represented as zero. Missing `ps`, absent data, real zero counters, vanished processes and exhausted budget are distinguished in diagnostics. No sudoers rule, privilege helper, daemon or weakened `/proc` policy is installed.

**Sessions reflect the available providers.** V3 accepts both ISO dates and C-locale month/day dates, and the systemd-backed `who` form containing a service prefix such as `sshd pts/1`.[^debian-who] It locates the date before interpreting the preceding terminal fields. Real service-only records remain no-PTY sessions rather than terminals named `sshd`.

Matching uses exact user/terminal identity where available. For a record without a terminal, additional host, login-minute and service evidence is required, with one-to-one matching; the collector does not collapse separate sessions merely because they share an account and address. Display/seat and current `XDG_SESSION_ID` associations can resolve graphical or current SSH records. The current SSH terminal is added from the connection environment when the providers have not recorded it. Providers can still omit sessions or leave ambiguous records; the dashboard names its sources rather than claiming a complete machine-wide audit.

**Recent history and package counts are optional.** Debian 13 stopped shipping the old `last` command in util-linux and documents `wtmpdb` as a replacement.[^debian-history] This release has no `wtmpdb` history provider; the recent-login section is therefore normally absent on that arrangement. It does not install accounting packages or modify PAM. Updates use only `/var/lib/update-notifier/updates-available` if it already exists and is readable. They are labelled as a local cache, with no freshness guarantee; the MOTD does not run `apt update`, query a network repository or infer zero from a missing cache.

## Speed and bounded work

One batched `ps` call supplies CPU/RAM rankings; one batched systemctl call supplies service states; one `df` call supplies root filesystem usage. Direct Bash `/proc` and sysfs reads avoid spawning a command for each I/O record or disk. There is no production Python, `top` sampling loop, `pidstat` delay, package refresh, public-IP request, network service probe, SMART scan or persistent write during display.

Selecting `--top 1` reduces retained-ranking and formatting work; it does not permit examining only one arbitrary process. CPU/RAM still consider all valid captured candidates, and I/O considers the readable candidates reached within its allowance. RC2 rejects candidates below an established cutoff before formatting them, skips disabled metric rankings, and avoids opening I/O metadata when its counters are unreadable. The logical CPU count comes from kernel `cpuN` records, allowing CPU-model parsing to stop at the first nonempty model; a full `cpuinfo` fallback remains when the kernel count is unavailable. This count is not a per-process CPU quota.

The default external probe timeout is 150 ms; the cooperative collection budget is 400 ms. V3 gives the process collector first priority with a separate 200 ms allowance **within** that overall budget. It runs the single bounded `ps` observation before optional system/session/service probes, so those probes cannot consume its allowance first. I/O traversal stops at the process allowance, leaving the remaining overall time for other providers. This adds no intentional sleep.

A timeout has a short termination grace. These allowances **are not hard end-to-end deadlines**: captured CPU/RAM rows still need ranking, and output still needs rendering. Kernel I/O stalls and filesystem behaviour also prevent an unconditional shell-level ceiling. Large process namespaces can therefore exceed the collection budget while retaining captured CPU/RAM rows and only partial I/O coverage. See [benchmark-results.md](benchmark-results.md) for the measured distribution, per-stage timings, scaling and exact conditions for the released bytes.

One installed file does not mean one operating-system process. Bash uses an isolated subshell so the login shell keeps its options, traps and variables, and launches ordinary utilities where useful. Syscall/process tracing was prohibited in this execution environment; the reports do not invent a fork count.

## Company configuration and updates

Edit the clearly marked **EDITABLE COMPANY DEFAULTS** block near the top of your deployment copy, then rerun the install command. Keep that copy in your own source control and deploy the same reviewed file across machines.

Relevant defaults are `COMPANY_NAME`, `MOTD_SUBTITLE`, `MAX_WIDTH`, `COLOR`, `UNICODE`, `TOP_COUNT`, `SHOW_*`, warning/critical percentages, `PROBE_TIMEOUT_MS`, `PROCESS_BUDGET_MS`, `TOTAL_BUDGET_MS`, service candidates, required services, and a footer. Use `true` or `false` for `SHOW_*`. Numeric settings use ordinary decimal integers. `TOP_COUNT` supports 1–10; the workshop default is three. Change that inline setting and reinstall to persist the maximum for SSH logins. `--top 1`, `--top 2` or `--top 3` overrides it for one manual invocation; it does not edit the file. The setting never limits sessions, devices or recent-login history.

`SHOW_SECURITY_DETAIL=false` is deliberate: the core security/service status remains enabled, while extra fail2ban and Docker queries are available with `--details`. Broad audit-log scans, remote checks and package-manager refreshes are not part of the SSH path. Docker access may itself require additional account permissions.

Reinstallation validates Bash syntax, backs up a changed installed runtime under `/var/backups/workshop-motd/change-*`, and replaces that single file with an adjacent staged copy. It does not overwrite a foreign target or a symlink. Inline settings are part of the file: installing a fresh unedited release replaces previous inline customisations, so carry those changes forward in your deployment copy.

An optional profile change is staged and syntax-checked too. Existing owned blocks must match exactly; changed or duplicate blocks cause refusal. A changed `/etc/profile` is backed up with its original path, owner and mode before publication. Each file replacement is atomic, but the combined install is **not an atomic multi-file transaction**. If profile publication fails after the runtime was replaced, the command reports that partial outcome and the backup location. Diagnose the stated error before retrying.

To roll back, inspect the reported `change-*` directory, syntax-check its saved runtime, and reinstall that saved copy with `sudo bash /path/to/saved/workshop-motd.sh --install`. Before downgrading to V2, use the still-installed V3 command `sudo bash /etc/profile.d/workshop-motd.sh --install --keep-fastfetch-ssh` to remove the V3 preparation prelude; V2 does not implement its preparation mode. The saved `/etc/profile` is also available for deliberate restoration; compare it with the current file first so later unrelated edits are not lost. Backups preserve the prior file owner/mode, but this release does not claim a general ACL/xattr transaction system. Do not blindly restore a whole old profile over subsequent administrator changes.

### Migration from the earlier packages

The installer recognises the exact EXT-IT native script and compact/verbose hooks delivered earlier in this task. For the old verbose extension, it checks root-owned ownership records and file digests before retiring Python files, launcher, sampler units and cached output. Recognised files are backed up under `/var/backups/workshop-motd/migration-*`; the backup contains original paths and restoration notes. It stops/disables the known timer before publishing the new hook when systemd is running.

Changed or unrecognised active legacy files cause a clear refusal instead of being silently overwritten. A customised `/etc/motd.conf` is retained and is not read by this version. Existing upstream backups and previous modes of distribution MOTD snippets are retained. Backups are not runtime dependencies. Uninstallation removes the new managed hook and exact owned profile blocks; it does not automatically reactivate an earlier package or remove the earlier explicit source line supplied outside this installer. That source line is guarded by a readability check and remains harmless after removal.

The replacement file is published atomically; the multi-step migration as a whole is not a filesystem transaction. If an operating-system error interrupts a migration, inspect the reported path and retained backup before retrying. No ordinary display invocation performs migration work.

## Source, provenance and licensing

The base is EXT-IT commit `dbeb19c974c09b6c123f85213934988c11119046`, file `motd/10-system-info.sh`, SHA-256 `0a70f9316b067d280d0b18613d2c15c7dd34b3962e9774e4204f6f99086e821f`.

This is a modified derivative, not a wrapper launching the original script. It retains the upstream approach, attribution, service catalogue and useful formatting/resource ideas, then unifies configuration, collection and rendering in one file. The header, separator geometry, SSH gating, additional session/process collectors and installation logic are explicit changes. Apache-2.0 is included both as `LICENSE` in the source package and as comments in the standalone file. The development renderer's bundled font has its own `tools/FONT-LICENSE.txt`.

The tracked [GitHub component history](https://github.com/Julesc013/motd/commits/new/standalone) and release tag identify the implementation changes. `provenance/upstream.json` records the upstream base and packaged runtime identity. There is no required `history.bundle` file in V3.

The source bundle contains tests, fixtures, previews and evidence. Those files are for development and review; the installer copies only `workshop-motd.sh`.

## Reproduce tests and previews

Run these from the extracted source directory. Python is required for these **development commands only**, not for the installed MOTD.

```bash
python3 tests/test-runtime.py
python3 tests/test-processes.py
python3 tests/test-v3-collectors.py
python3 tests/test-v3-display.py
python3 tests/test-v3-startup.py
python3 tests/test-adaptive.py
python3 tests/test-system.py
python3 tests/test-processes.py --live-check
python3 tests/test-integration.py
python3 tools/capture.py --fixture tests/fixtures/workshop --matrix
python3 tools/capture.py --live-load --out examples/live --prefix live
python3 tools/capture_variants.py
python3 tools/benchmark.py --runs 100
```

Run from the complete component package, or `cd standalone` in the repository checkout. The integration/startup harnesses need `bwrap`; real SSH tests also need OpenSSH client/server programs. System-file changes run inside private mounts and user namespaces, never against the development host's login files. The optional upstream timing comparison accepts `--upstream /path/to/motd/motd/10-system-info.sh`. See each tool's `--help` where supported. Run the test suite as an ordinary user; permission tests rely on that boundary.

The capture matrix covers 40×25, 80×25, 80×50, 120×50 and 160×50, plus 80×50 ASCII, plain and light-palette views. Width, terminal-control and screen/scroll results are recorded in the capture report; the full transcript is retained when a small viewport needs scrollback. The tests additionally exercise malformed/missing providers, service requirements, storage filtering, session multiplicity, slow optional probes, terminal widths and installation failures.

`capture_variants.py` adds actual 80×50 executions with zero, one, two and three synthetic process/session observations while retaining the default maximum of three. Its zero-process case deliberately removes the snapshot to exercise the unavailable-data hint. The independent adaptive tests also check a real empty snapshot, injected timeout, valid zero measurements, 30 sessions with `--top 1`, asymmetric panels and maximum ten. Outputs and fixture digests are under `examples/cardinality/`.

The preview tool executes the delivered Bash file in a real pseudo-terminal, retains the original ANSI bytes, and rasterises its terminal cells into a PNG using a bundled font and fixed ANSI palette. It does not invent the layout or values. Fixture previews are visibly labelled **SIMULATED**; they use the included deterministic data and can be compared byte for byte with matching terminal settings. The workshop fixture includes the service-prefixed/month-date session shape from the supplied evidence using documentation addresses. Live previews show the preparation container, not Interactive's host. The bounded live writer writes one 16 MiB scratch file and then waits; its displayed lifetime rate is not a sustained disk benchmark. Test children and scratch files are cleaned up.

To compare the deterministic layout in your own terminal without running Python:

```bash
bash ./workshop-motd.sh --show --fixture ./tests/fixtures/workshop --width 80
```

To compare canonical plain text:

```bash
LC_ALL=C.UTF-8 TERM=xterm-256color bash ./workshop-motd.sh --show --fixture ./tests/fixtures/workshop --width 80 --plain --ascii > actual.txt
diff -u examples/workshop-80x50-ascii.full.txt actual.txt
```

Terminal colour output is adaptive, so a redirected file naturally omits colours. Live numbers, process IDs, timestamps and available services will differ on your actual machine. Verify those against local tools rather than expecting the simulated fixture's values.

## Tested scope

See [verification-report.md](verification-report.md) for the final runtime hash, exact versions, pass/skip/block results and limitations, and [benchmark-results.md](benchmark-results.md) for measured timing. Counts from the earlier V2 release are not V3 evidence.

The implementation targets Linux with Bash 4 or newer, GNU coreutils, procps, util-linux and iproute2. systemd/logind/update-notifier are optional providers. Missing optional data is omitted from the dashboard and described by diagnostics; required service failures remain explicit. Runtime tests have used the available Debian/Bash environment recorded in the report. Other distributions, architectures and Bash versions remain unverified unless that report names a corresponding execution.

Real SSH validation uses an ephemeral loopback server with `UsePAM=no`; it does not establish the target host's PAM policy. Optional ControlMaster/rsync/tmux/screen checks and static analysis depend on the execution environment; consult the report for their actual status. Cross-UID visibility remains constrained by the real host's policy. The supplied workshop captures informed regression fixtures, but the actual workshop host has not been accessed or retested by this release work.

[^debian-who]: [Debian bug #1080330: coreutils `who` and seat-manager integration](https://bugs.debian.org/1080330), including the documented `sshd pts/…` output shape. Consulted 2026-12-02.
[^debian-history]: [Debian 13 release notes, “The last, lastb and lastlog commands have been replaced”](https://www.debian.org/releases/trixie/release-notes/issues.en.html#the-last-lastb-and-lastlog-commands-have-been-replaced). Consulted 2026-12-02. `wtmpdb` requires its own accounting setup; V3 does not add that provider or install its packages.
