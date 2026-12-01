# Simulated workshop fixture

These are deterministic **simulated** command outputs and procfs records, not measurements from Interactive. The production Bash collectors parse the same fields they use on a live Linux host. The manual `--show --fixture DIR` path must visibly identify the simulation.

The host uptime is 3 days, 14 hours and 2 minutes. Six processes are each 120 seconds old. CPU percentages and RSS come from one synthetic `ps` response; I/O lifetime averages are calculated by the real collector from cumulative `read_bytes` / `write_bytes`, `/proc/uptime` and each process start time. The CPU and RAM leaders differ, and the combined I/O ranking has separate read/write values. Three current login rows include two distinct terminals for the same account. An additional logind record for the first terminal tests deduplication.

All network addresses use documentation ranges. The expected numeric results are recorded in `expected.json`; they are not inputs to the production renderer.
