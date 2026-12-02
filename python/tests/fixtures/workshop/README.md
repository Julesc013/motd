# Simulated workshop fixture

These are deterministic **simulated** command outputs and procfs records, not measurements from Interactive. The production Bash collectors parse the same fields they use on a live Linux host. The manual `--show --fixture DIR` path must visibly identify the simulation.

The host uptime is 3 days, 14 hours and 2 minutes. Six processes are each 120 seconds old. CPU percentages and RSS come from one synthetic `ps` response; I/O lifetime averages are calculated by the real collector from cumulative `read_bytes` / `write_bytes`, `/proc/uptime` and each process start time. The CPU and RAM leaders differ, and the combined I/O ranking has separate read/write values. Three current login rows include two distinct terminals for the same account. An additional logind record for the first terminal tests deduplication.

All network addresses use documentation ranges. The expected numeric results are recorded in `expected.json`; they are not inputs to the production renderer.

V3 includes both Debian/systemd's `sshd pts/N` prefix and traditional `who` records, with month/day and ISO dates. The synthetic sysfs tree has a 512 GiB system disk and a 4 TiB unmounted workshop disk. Their capacity comes from 512-byte sectors, independently of the root filesystem's usage. `/tests` remains in the `df` input as a regression case and must not appear in the dashboard.
