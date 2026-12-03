# Interactive Workshop MOTD 4.0.0 — Python

V4 uses one readable Python file for collection, presentation, settings and installation. Stable 4.0.0 keeps the workshop layout with the requested spacing, width, colour and compact-process refinements described in [STABLE-4.0.0.md](STABLE-4.0.0.md). It requires **Linux and Python 3.8 or newer**, uses only the standard library, and installs **two active files**: the Python program and a small Bash SSH login hook. It does not require pip, a virtual environment, a daemon or a compiler.

The default is three process leaders in each populated category, every visible current session, a **100-column maximum terminal layout**, one empty line before the shell prompt, and a **2,000 ms collection allowance**. Routine process coverage text and tool hints are hidden by default; full observations remain available through `--json` and `--profile`. The performance targets remain under 100 ms preferred, under 50 ms ideal, and 400 ms as the design maximum. These are measured goals, not a real-time scheduling guarantee. The stable qualification is linked from [STABLE-4.0.0.md](STABLE-4.0.0.md); [BENCHMARKS.md](BENCHMARKS.md) retains the historical RC1 performance study and identifies its different source hash.

## Install the single downloaded file

Download `workshop-motd.py` from the [4.0.0 stable release](https://github.com/Julesc013/motd/releases/tag/workshop-v4.0.0), put it in your current directory, and run:

```bash
sudo /usr/bin/python3 -I -S ./workshop-motd.py --install
```

For a checkout containing this V4 component at `./motd/`:

```bash
sudo /usr/bin/python3 -I -S ./motd/python/workshop-motd.py --install
```

The checkout must contain tag `workshop-v4.0.0` or its successor on branch `new`. Installing from the downloaded file does not require the rest of the repository. Running the program through Python also means the downloaded file does not need its executable bit set.

The installer creates:

| Installed path | Purpose |
|---|---|
| `/usr/local/bin/workshop-motd.py` | Complete collector, renderer, settings, CLI and management code |
| `/etc/profile.d/workshop-motd.sh` | Small Bash gate that starts Python only for an eligible SSH login |

It uses the absolute, resolved Python interpreter that runs installation. For production installation the interpreter and its parent directories must be root-owned and not writable by group or other users. Use the distribution's `/usr/bin/python3`; a user-writable virtual environment is deliberately rejected.

Installation adds an integrity comment to the runtime, and upgrades can preserve local settings. Consequently, the installed file's whole-file hash can differ from the downloaded source even on a correct installation. Verify the downloaded asset against the release checksum manifest; use the included fixture to compare presentation. The installer checks its embedded code seal on later upgrades.

On a standard `/etc/profile` that already loads `/etc/profile.d/*.sh`, no existing startup file needs modification. Otherwise the installer adds a small, marked fallback block. Existing notices and unrelated startup text remain. Recovery backups are inactive files under `/var/backups/workshop-motd/`; they are not read at login.

Open a **new interactive SSH login** to see it. A local terminal, an ordinary child shell, a nested login shell in the same SSH session, `ssh host command`, SFTP and SCP should remain free of MOTD output. The hook requires Bash, an interactive login shell, `SSH_CONNECTION`, `SSH_TTY` and a terminal on standard output. It exports a session marker to prevent duplicates.

## Preview and diagnose

```bash
/usr/bin/python3 -I -S /usr/local/bin/workshop-motd.py --show
/usr/bin/python3 -I -S /usr/local/bin/workshop-motd.py --show --profile
/usr/bin/python3 -I -S /usr/local/bin/workshop-motd.py --doctor
```

`--profile` writes section timings, process coverage and provider failures to stderr. The dashboard remains on stdout. Its internal total begins after CLI parsing; use the supplied benchmark harness for elapsed time including interpreter startup and process exit.

`--doctor` inspects known startup locations without executing them. It lists Fastfetch references by path and line number. It does not recursively follow arbitrary sourced scripts or inspect every user's home directory. Run it as the affected user.

If an existing Fastfetch invocation precedes the dashboard and you want to suppress it for interactive Bash SSH logins:

```bash
sudo /usr/bin/python3 -I -S /usr/local/bin/workshop-motd.py --install --suppress-fastfetch-ssh
```

Use `--keep-fastfetch-ssh` on installation to remove that opt-in. An ordinary reinstall preserves the choice. `command fastfetch` bypasses the wrapper for a deliberate manual invocation. Calls using an absolute path or another execution mechanism are outside this wrapper's scope.

## Configure without another file

Company policy lives in the marked `DEFAULTS` dictionary near the top of `workshop-motd.py`. Edit that block in the installed file with your normal editor. Values must remain Python literals. There is no separate configuration file or shell expression evaluation.

Inspect the effective settings:

```bash
/usr/bin/python3 -I -S /usr/local/bin/workshop-motd.py --dump-settings
```

Try changes for one invocation:

```bash
/usr/bin/python3 -I -S /usr/local/bin/workshop-motd.py --show --top 1
/usr/bin/python3 -I -S /usr/local/bin/workshop-motd.py --show --top 5 --width 100
/usr/bin/python3 -I -S /usr/local/bin/workshop-motd.py --show --accent magenta
/usr/bin/python3 -I -S /usr/local/bin/workshop-motd.py --show --accent blue --no-color-coded
/usr/bin/python3 -I -S /usr/local/bin/workshop-motd.py --show --plain --ascii
/usr/bin/python3 -I -S /usr/local/bin/workshop-motd.py --show --set SHOW_PROCESS_DIAGNOSTICS=true --set SHOW_PROCESS_HINTS=true
/usr/bin/python3 -I -S /usr/local/bin/workshop-motd.py --show --set SHOW_RECENT_LOGINS=false
/usr/bin/python3 -I -S /usr/local/bin/workshop-motd.py --show --set 'MOTD_FOOTER=Interactive workshop'
/usr/bin/python3 -I -S /usr/local/bin/workshop-motd.py --show --set 'REQUIRED_SERVICES=["SSH|ssh.service","FTP|vsftpd.service"]'
```

`--set` does not persist settings and is not accepted with installation. During an ordinary upgrade, installed editable defaults take precedence over the downloaded defaults and new settings receive their defaults. The explicit RC1-to-stable migration changes the old factory width of 160 to 100; other widths are preserved. If you intentionally want 160 columns after upgrading, set `MAX_WIDTH` back to 160. The installer refuses drift in the managed code outside that block rather than overwriting it. To keep intentional local code changes, merge the new code first and explicitly reinstall the edited installed runtime itself.

| Setting / option | Default | Meaning |
|---|---:|---|
| `TOP_COUNT` / `--top` | `3` | Maximum CPU, RAM and combined read+write I/O leaders; 1–100 |
| `TOTAL_BUDGET_MS` / `--timeout-ms` | `2000` | Cooperative collection allowance; 0 disables the overall deadline |
| `PROCESS_BUDGET_MS` | `0` | Inherit the remaining overall allowance; a positive value sets a separate process cap |
| `PROBE_TIMEOUT_MS` | `2000` | Each optional command's cap, further limited by the overall remainder |
| `RECENT_COUNT` | `3` | Historical login rows; 0–100; current sessions remain uncapped |
| `COMPANY_NAME`, `MOTD_SUBTITLE` | Interactive, Workshop | Header text |
| `MARGIN`, `MAX_WIDTH` | `2`, `100` | Shared geometry; maximum refers to terminal columns, including margins |
| `COLOR`, `UNICODE` | `auto` | `auto`, `always`, `never`; `--plain`/`--ascii` select `never` |
| `ACCENT_COLOR` / `--accent` | `cyan` | Main header/divider colour: black, red, green, yellow, blue, magenta, cyan, white or default |
| `COLOR_CODED` / `--no-color-coded` | `true` | Enable semantic status/resource colours independently of the main accent; the CLI flag selects false |
| `SHOW_PROCESS_DIAGNOSTICS` | `false` | Opt in to routine process coverage, partial-observation and CPU convention lines |
| `SHOW_PROCESS_HINTS` | `false` | Opt in to diagnostic-command suggestions for unavailable/partial process observations |
| `WARN_PERCENT`, `CRIT_PERCENT` | `70`, `90` | Resource bar thresholds |
| `SHOW_*` | See source | Normal sections enabled; security detail and routine process annotations disabled |
| `SERVICE_CANDIDATES` | Workshop catalogue | Installed units to query together, with label aliases deduplicated |
| `REQUIRED_SERVICES` | Empty | Missing or unavailable required units are shown explicitly |
| `SHOW_SECURITY_DETAIL` / `--details` | `false` | Optional bounded fail2ban and Docker detail |
| `DOCKER_SOCKET` | `/var/run/docker.sock` | Local Unix socket for Docker detail; remote contexts are not followed |
| `MOTD_FOOTER` | Empty | Optional plain-text footer |

All settings pass a schema independent of the editable dictionary. Missing keys, unknown keys, invalid types, malformed service entries and out-of-range numbers cause an error before collection or installation.

Accent selection and semantic colour coding are separate controls. Changing the accent keeps colour-coded status and usage indications enabled unless `COLOR_CODED` is false. `--plain`, `COLOR=never`, and automatic terminal/`NO_COLOR` handling still govern whether colour escapes are emitted. Named colours are validated; arbitrary escape sequences are not accepted as colour settings.

To disable the overall deadline explicitly:

```bash
/usr/bin/python3 -I -S /usr/local/bin/workshop-motd.py --show --timeout-ms 0
```

With the default `PROCESS_BUDGET_MS=0`, this also removes the process scan's deadline. Optional commands retain their separate 2-second probe limit. On an installation with an intentionally customized positive process cap, set `--set PROCESS_BUDGET_MS=0` too if you want that cap removed.

## What the numbers mean

CPU percentage is cumulative user+system CPU time divided by process age. 100% means one logical CPU; multithreaded processes may exceed it. Storage I/O is cumulative `read_bytes` and `write_bytes` divided by process age, ranked by their sum. RAM is the kernel's current RSS count. There are no sampling sleeps or background measurements. A process that recently changed behavior can therefore differ from its lifetime average. The labels retain that distinction. Linux documents the fields and their limits in [proc_pid_stat(5)](https://man7.org/linux/man-pages/man5/proc_pid_stat.5.html) and [proc_pid_io(5)](https://man7.org/linux/man-pages/man5/proc_pid_io.5.html).

The process scan inspects every visible process even for `--top 1`. Only retained winners need owner lookup and final text formatting. The runtime excludes its own PID from the leaders. Numeric UIDs are retained when a name is absent from local `/etc/passwd`; it does not call network-backed account lookup services.

Unreadable I/O counters are counted as unreadable, not as zero. `hidepid`, namespaces and account permissions can limit visibility. CPU/RAM panels can remain available when I/O is denied. The default dashboard keeps usable leaders and omits unpopulated process panels, routine coverage lines and command hints. Diagnostic detail remains in `--profile` and `--json`; `SHOW_PROCESS_DIAGNOSTICS` and `SHOW_PROCESS_HINTS` restore the respective human-readable lines. A valid measured zero remains a valid row. The implementation never silently elevates privileges to fill gaps.

Current sessions merge `who` and logind conservatively, preserving distinct sessions for the same user. A visible current SSH terminal is a fallback when registration providers are unavailable. Every discovered session is rendered; long lists scroll. Historical logins are a separate, configurable section. A minimal host without `last`, utmp or logind cannot supply observations it does not maintain.

Root filesystem usage is separate from whole-device capacity. A disk's full capacity is not presented as though it were the root filesystem's usage. Updates come only from a readable local cache; no package refresh or network query runs at login.

## Upgrade, V3 migration and removal

Run the same `--install` command with the new downloaded file to upgrade a managed RC1 installation. Its integrity seal is checked before settings are read or files replaced. RC1's unchanged factory width of 160 becomes 100; a different width such as 120 survives. New colour and annotation settings are added with the stable defaults. Ordinary reinstalls preserve the resulting values.

The installer recognizes the released V3 RC2 runtime, checks its code independently of editable settings, and migrates literal company defaults without executing the Bash source. The old default 400/200/150 ms caps become 2000 ms overall, inherited process allowance, and 2000 ms per probe. Explicit nondefault values are preserved. Computed shell settings need manual translation to literal Python values and are refused before publication.

An older multi-file extension must first be migrated using its reviewed V3 installer. V4 refuses to overlay another automatic greeting whose ownership it cannot establish.

To remove V4:

```bash
sudo /usr/bin/python3 -I -S /usr/local/bin/workshop-motd.py --uninstall
```

This removes the owned runtime/hook and exact owned profile blocks, preserving unrelated text and recovery backups. File replacement is atomic per file, with rollback on ordinary failures; a power loss across multiple replacements is not claimed to be an atomic transaction. See [VERIFICATION.md](VERIFICATION.md).

## Reproduce the preview and tests

Extract the complete release ZIP and enter its `workshop-motd/` directory. These tools are development assets; only the two installed files above are used during SSH login.

```bash
python3 -I -S tools/capture.py --fixture tests/fixtures/workshop --out /tmp/motd-v4-preview --size 80x50
cmp examples/stable/workshop-80x50.ansi /tmp/motd-v4-preview/workshop-80x50.ansi
python3 -I -S -B -m unittest discover -s tests -v
```

The capture tool executes the actual runtime in a PTY and renders those terminal cells to PNG. It does not draw an invented dashboard. The included fixture is visibly marked **SIMULATED**. Current preview hashes are recorded in the stable capture reports and release checksum manifest. PNG compression bytes can depend on zlib; the release workflow also verifies decoded pixels. Live values, sessions, PIDs and timing naturally differ across machines.

The [stable change and verification record](STABLE-4.0.0.md) describes this release. The [RC1 verification report](VERIFICATION.md), [RC1 performance report](BENCHMARKS.md), [V4 postmortem](POSTMORTEM.md) and [conditional V5 C premortem](V5-PREMORTEM.md) retain the preceding research and its explicit limits. Their old runtime hashes identify historical evidence, not a new full qualification of stable 4.0.0. Python 3.8 is a tested compatibility floor, not an instruction to install an unsupported interpreter. Prefer your supported distribution Python; the [official Python lifecycle table](https://devguide.python.org/versions/) records upstream support status.
