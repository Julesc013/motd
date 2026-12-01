# Interactive Workshop MOTD 2.0.0

A single installed Bash file, derived from [EXT-IT/motd](https://github.com/EXT-IT/motd), for a Linux workshop machine. It shows a verbose, coloured overview once when an interactive Bash SSH login starts. There is no production Python dependency, separate configuration file, background sampler, timer or cache.

## Install

Download `workshop-motd.sh` into any convenient directory on the target machine, then run:

```bash
sudo bash ./workshop-motd.sh --install
```

The command installs that same file as `/etc/profile.d/workshop-motd.sh`, owned by `root:root`, mode `0644`. A Bash profile hook is sourced, so executable permission is unnecessary. Open a **new interactive SSH connection** to see it automatically. The original EXT-IT clone is not required after this installation.

The normal system `/etc/profile` must source readable `/etc/profile.d/*.sh` files. This is true in the tested Debian setup. On a system with a custom profile policy, first check that integration; simply placing a file in an unused directory cannot activate it.

To inspect the file's actual current-host output before installation:

```bash
bash ./workshop-motd.sh --show
```

To check that the installed file matches your download:

```bash
cmp ./workshop-motd.sh /etc/profile.d/workshop-motd.sh
```

No output and exit status zero means the bytes match. The release hashes are in `SHA256SUMS` in the source archive.

## Everyday commands

```bash
# Show current data manually, even from a local terminal.
bash /etc/profile.d/workshop-motd.sh --show

# Plain ASCII output, suitable for saving in a log.
bash /etc/profile.d/workshop-motd.sh --show --plain --ascii

# Check the 80-column layout and write stage timings to a separate file.
bash /etc/profile.d/workshop-motd.sh --show --width 80 --profile 2>motd-timings.tsv

# Optional bounded fail2ban/Docker details, if available and permitted.
bash /etc/profile.d/workshop-motd.sh --show --details

# Administrator view, when the login account cannot read other users' I/O.
sudo bash /etc/profile.d/workshop-motd.sh --show

# Remove the new hook. Migration backups and existing notices remain.
sudo bash /etc/profile.d/workshop-motd.sh --uninstall
```

The administrator view is an explicit manual command. The automatic login path runs as the login user and never invokes sudo. Root access inside a container still cannot reveal processes outside its PID namespace or bypass all host restrictions.

## Automatic display policy

All of these must be true: the file is being sourced by Bash, the shell is interactive and a login shell, SSH has supplied `SSH_CONNECTION` and `SSH_TTY`, and standard output is a terminal. An inherited marker keyed to the SSH connection and terminal suppresses repeats in nested shells.

Consequently, the tested hook stays silent for local terminal creation, ordinary subshells, nested login shells in the same SSH session, remote commands, and forced-TTY remote commands. Actual SFTP and legacy SCP binary transfers were verified. A new independent interactive SSH connection receives its own overview. A manually invoked `--show` always renders when requested.

The script does not change SSH/PAM configuration, `/etc/motd`, `/etc/issue`, or vendor policy notices. Existing PAM or distribution messages may therefore still appear independently. This hook is separate from PAM's `.hushlogin` handling; it does not implement a per-user opt-out file.

## What the default shows

| Section | Default behaviour |
|---|---|
| Identity and hardware | User, hostname, OS, architecture, virtualization type, kernel, CPU model and logical CPU count |
| System state | Uptime, load averages, relevant local IPv4/IPv6 addresses |
| Resources | RAM used/total, swap used/total, and relevant local mounted filesystem usage with coloured bars |
| Services | One batched systemd state query for recognised installed workshop/server units; inactive, failed, masked and unknown remain distinct |
| Updates | Existing local update-notifier count if readable; unknown when no usable cache exists; reboot-required notice when present |
| Top CPU | Three processes by `ps` CPU lifetime percentage |
| Top RAM | Three processes by current RSS, in MiB |
| Top disk I/O | Three readable processes ranked by lifetime read-plus-write byte rate; separate read, write and combined MiB/s columns |
| Current sessions | Every reported user session, including multiple terminals belonging to the same account; `who` plus logind, deduplicated by user/terminal |
| Recent logins | Up to three readable completed login records for the current account |

The service catalogue includes SSH, FTP, TFTP, RDP, SMART daemon, Samba, NFS, DNS/PXE, DHCP, firewall, databases, web servers, monitoring, backup and security services. Only recognised installed services are normally displayed. Add company-required units to `REQUIRED_SERVICES` if you want their absence explicitly reported.

`SMART:up` describes a daemon state. It is not a drive health result. Likewise, `SSH:up` means systemd reports the unit active; it is not an end-to-end connection test. Disk bars describe **mounted local filesystems**, not all attached raw drives. The script does not wake or scan drives to create an inventory.

Default colours use standard ANSI foreground colours with no forced background. Warnings and states also have text labels. `NO_COLOR`, `TERM=dumb`, ASCII fallback and explicit plain mode are supported. All observed names and strings are sanitised for terminal controls; non-ASCII data characters become `?` to keep cell widths predictable without a Unicode-width runtime library. Decorative borders can remain Unicode in a UTF-8 terminal.

At 80 columns, the header and full dividers share a 76-cell width and two-cell left margin. CPU and RAM occupy aligned adjacent panels. Narrow terminals stack sections. Long mount labels wrap onto their own line instead of becoming indistinguishable clipped paths. Terminal themes and fonts can change the exact colours and glyph shapes.

All session and filesystem rows are retained. A host with many sessions or mounts can legitimately need more than 50 rows; excess output enters normal scrollback. The included representative 80×50 fixture fits without scrolling. There is no pager, screen clear, alternate screen, cursor movement or refresh loop.

## The observation model

This implementation takes one `ps` observation and reads cumulative kernel counters. It never deliberately sleeps to create a measurement interval.

**CPU is a lifetime average.** `ps %cpu` reports CPU time divided by elapsed process lifetime. 100% is one fully used logical CPU; a multithreaded process can exceed 100%. A sustained job that has been active since launch is a useful match for this model. A long-running daemon that only recently became busy can be understated. See the [procps `ps` manual](https://man7.org/linux/man-pages/man1/ps.1.html).

**RAM is current RSS.** This is resident physical memory attributed to that process, not private/proportional memory. Shared pages can appear in several processes' RSS. The script does not read expensive proportional-memory details for every process.

**I/O is lifetime storage accounting divided by process age.** The collector reads `/proc/PID/io` `read_bytes` and `write_bytes`, obtains start time from `/proc/PID/stat`, and refreshes uptime close to each observation. It checks process identity before and after to reject PID reuse, handles fractional young-process ages, and guards integer overflow. It ranks the combined rate while showing read and write separately. These counters can include waited-for children and have filesystem/cache/writeback semantics; this is not an instantaneous hardware-throughput meter. See the [Linux `proc_pid_io` manual](https://man7.org/linux/man-pages/man5/proc_pid_io.5.html).

**Permission coverage is explicit.** Linux restricts access to another process's I/O accounting. A normal workshop login may see CPU/RAM for a root-owned `dd` while being unable to read that job's I/O counters. The I/O table then ranks the readable subset and states coverage/unreadable counts; an unreadable value is not represented as zero. Missing `ps`, missing data, real zero counters, vanished processes and exhausted budget are distinguished. No sudoers rule, privilege helper, daemon or weakened `/proc` policy is installed.

Sessions similarly reflect the sources the system exposes. The current SSH terminal is added from the authenticated connection environment if neither utmp nor logind has recorded it. If other sessions are absent from both backends, the script cannot invent them. The section names its available sources.

## Speed and bounded work

One batched `ps` call supplies CPU/RAM rankings; one batched systemctl call supplies service states; a single `df` call supplies filesystem usage. Direct Bash `/proc` reads avoid spawning commands for each I/O record. There is no production Python, `top` sampling loop, `pidstat` delay, package refresh, public-IP request, network service probe, SMART scan or persistent write during display.

The default external probe timeout is 150 ms and the cooperative collection budget is 400 ms. A timeout has a short termination grace. The budget bounds optional collection work, especially I/O reads, but **is not a hard end-to-end deadline**: captured CPU/RAM rows still need ranking, and output still needs rendering. Kernel I/O stalls and filesystem behaviour also prevent an unconditional shell-level deadline. A 4,096-process fixture therefore takes longer than 400 ms and truthfully reports partial I/O coverage. See `benchmark-results.md` for measured distributions, per-stage timings, scaling and exact conditions.

One installed file does not mean one operating-system process. Bash uses an isolated subshell so the login shell keeps its options, traps and variables, and launches ordinary utilities where useful. Syscall/process tracing was prohibited in this execution environment; the reports do not invent a fork count.

## Company configuration and updates

Edit the clearly marked **EDITABLE COMPANY DEFAULTS** block near the top of your deployment copy, then rerun the install command. Keep that copy in your own source control and deploy the same reviewed file across machines.

Relevant defaults are `COMPANY_NAME`, `MOTD_SUBTITLE`, `MAX_WIDTH`, `COLOR`, `UNICODE`, `TOP_COUNT`, `SHOW_*`, warning/critical percentages, probe and total budgets, service candidates, required services, and a footer. Use `true` or `false` for `SHOW_*`. Numeric settings use ordinary decimal integers. `TOP_COUNT` supports 1–10; the workshop default is three.

`SHOW_SECURITY_DETAIL=false` is deliberate: the core security/service status remains enabled, while extra fail2ban and Docker queries are available with `--details`. Broad audit-log scans, remote checks and package-manager refreshes are not part of the SSH path. Docker access may itself require additional account permissions.

Reinstallation replaces the owned target atomically after syntax validation. It does not overwrite a foreign target or a symlink. Inline settings are part of the file: installing a fresh unedited release replaces previous inline customisations, so carry those changes forward in your deployment copy.

### Migration from the earlier packages

The installer recognises the exact EXT-IT native script and compact/verbose hooks delivered earlier in this task. For the old verbose extension, it checks root-owned ownership records and file digests before retiring Python files, launcher, sampler units and cached output. Recognised files are backed up under `/var/backups/workshop-motd/migration-*`; the backup contains original paths and restoration notes. It stops/disables the known timer before publishing the new hook when systemd is running.

Changed or unrecognised active legacy files cause a clear refusal instead of being silently overwritten. A customised `/etc/motd.conf` is retained and is not read by this version. Existing upstream backups and previous modes of distribution MOTD snippets are retained. Backups are not runtime dependencies. Uninstallation removes only the new managed hook; it does not automatically reactivate an earlier package.

The replacement file is published atomically; the multi-step migration as a whole is not a filesystem transaction. If an operating-system error interrupts a migration, inspect the reported path and retained backup before retrying. No ordinary display invocation performs migration work.

## Source, provenance and licensing

The base is EXT-IT commit `dbeb19c974c09b6c123f85213934988c11119046`, file `motd/10-system-info.sh`, SHA-256 `0a70f9316b067d280d0b18613d2c15c7dd34b3962e9774e4204f6f99086e821f`.

This is a modified derivative, not a wrapper launching the original script. It retains the upstream approach, attribution, service catalogue and useful formatting/resource ideas, then unifies configuration, collection and rendering in one file. The header, separator geometry, SSH gating, additional session/process collectors and installation logic are explicit changes. Apache-2.0 is included both as `LICENSE` in the source package and as comments in the standalone file. The development renderer's bundled font has its own `tools/FONT-LICENSE.txt`.

`provenance/history.bundle` preserves the baseline and implementation Git checkpoints. To inspect the development history in a separate directory:

```bash
git clone provenance/history.bundle workshop-motd-history
```

The source bundle contains tests, fixtures, previews and evidence. Those files are for development and review; the installer copies only `workshop-motd.sh`.

## Reproduce tests and previews

Run these from the extracted source directory. Python is required for these **development commands only**, not for the installed MOTD.

```bash
python3 tests/test-runtime.py
python3 tests/test-processes.py
python3 tests/test-processes.py --live-check
python3 tests/test-integration.py
python3 tools/capture.py --fixture tests/fixtures/workshop --matrix
python3 tools/capture.py --live-load --out examples/live --prefix live
python3 tools/benchmark.py --runs 100
```

The integration harness needs `bwrap` and OpenSSH client/server programs. The optional upstream timing comparison accepts `--upstream /path/to/motd/motd/10-system-info.sh`. See each tool's `--help` where supported. Run the test suite as an ordinary user; permission tests rely on that boundary.

The preview tool executes the delivered Bash file in a real pseudo-terminal, retains the original ANSI bytes, and rasterises its terminal cells into a PNG using a bundled font and fixed ANSI palette. It does not invent the layout or values. Fixture previews are visibly labelled **SIMULATED**; they use the included deterministic data and can be compared byte for byte. Live previews show the preparation container, not Interactive's host. The bounded live writer writes one 16 MiB scratch file and then waits; its displayed lifetime rate is not a sustained disk benchmark. Test children and scratch files are cleaned up.

To compare the deterministic layout in your own terminal without running Python:

```bash
bash ./workshop-motd.sh --show --fixture ./tests/fixtures/workshop --width 80
```

To compare canonical plain text:

```bash
bash ./workshop-motd.sh --show --fixture ./tests/fixtures/workshop --width 80 --plain --ascii > actual.txt
diff -u examples/workshop-80x50-ascii.full.txt actual.txt
```

Terminal colour output is adaptive, so a redirected file naturally omits colours. Live numbers, process IDs, timestamps and available services will differ on your actual machine. Verify those against local tools rather than expecting the simulated fixture's values.

## Tested scope

The release was exercised on Debian 13, Bash 5.2, x86_64, OpenSSH 10.0p2. It is designed for Linux with Bash 4 or newer, GNU coreutils, procps, util-linux and iproute2. systemd/logind/update-notifier are optional data providers; missing providers are labelled rather than treated as healthy. Other distributions, architectures and Bash versions were not executed here and remain unverified.

Real SSH validation used an ephemeral loopback server with `UsePAM=no`; it does not establish the target host's PAM policy. ControlMaster was blocked by the execution environment's Unix-socket restrictions. Real rsync/tmux/screen and ShellCheck were unavailable. Cross-UID privileged process collection was not established. These limits and every pass/block are listed in `verification-report.md` and the machine-readable evidence.
