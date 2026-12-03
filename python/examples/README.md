# V4 terminal previews

> **Historical RC1 gallery.** The files and measurements described below belong to `workshop-v4.0.0-rc.1`. Stable captures are under [`stable/`](stable/) and are described in [STABLE-4.0.0.md](../STABLE-4.0.0.md). The current preview tools generate the stable presentation; the old byte-for-byte reproduction instructions below require the RC1 checkout.

These images are deterministic renderings of **actual captured PTY output**. The
terminal cells and ANSI colours come from `workshop-motd.py`. The bundled DejaVu
Sans Mono atlas and fixed palettes make the screenshots reproducible without a
browser or installed font packages. A user's terminal can map the same ANSI
colours to a different palette.

The main `workshop-80x50.png` and its ANSI transcript match the released V3 RC2
reference byte for byte. It contains simulated workshop data, visibly labelled
in the output. It is **not a measurement of Interactive's workshop machine**.

| Capture | Observations | Rows including cursor at 80×50 |
| --- | --- | ---: |
| `workshop-80x50` | Canonical V3 workshop fixture, three leaders per metric | 45 |
| `zero-items/zero-items-80x50` | No process or session records; actionable process hint | 28 |
| `one-item/one-item-80x50` | One process and one current session | 39 |
| `two-items/two-items-80x50` | Two processes and two current sessions | 42 |
| `three-items/three-items-80x50` | Three processes and three current sessions | 45 |
| `many-sessions/many-sessions-80x50` | All 150 simulated current sessions | 192 |
| `live/live-80x50` | Live execution environment; values change between runs | Variable |

The many-session case intentionally scrolls; all 150 session records remain in
the `.full.txt` and `.ansi` files. The terminal screenshot shows the final viewport.
Likewise, 40×25 and 80×25 have insufficient height for the full verbose default
and therefore scroll. Width checks ensure no logical row overruns the terminal.
The 80×50 default fits in the viewport without scroll or clipping.

Each capture report records its runtime SHA-256, input fixture hashes, terminal
size, transcript hash, PNG hash, row count, scroll count and geometry. The
`gallery-report.json` links the individual reports. A live benchmark capture,
when present, has separate workload metadata supplied by the benchmark harness.

From this `python` directory, reproduce all fixture and live captures with:

```bash
python3 -I -S tools/build_previews.py
```

For only the canonical 80×50 image:

```bash
python3 -I -S tools/capture.py --fixture tests/fixtures/workshop --size 80x50
```

Compare the canonical `.ansi` bytes or PNG checksum. Do not expect live host
names, processes, sessions, resource values, or command-availability hints to
match another machine. The preview and rendering tools are development files;
the installed runtime remains one Python file plus one small SSH profile hook.
