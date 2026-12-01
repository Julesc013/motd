#!/usr/bin/env python3
"""Development-only capture of the actual standalone Bash MOTD in a real PTY.

Example from the project directory:
  python3 tools/capture.py --fixture tests/fixtures/workshop --matrix
  python3 tools/capture.py --out examples/live --label 'LIVE test environment'
  python3 tools/capture.py --live-load --out examples/live --prefix live

Python and the bundled PNG renderer are never installed on the target machine.
Fixtures are parsed by the production collectors; this tool does not fabricate
or modify rendered MOTD rows. The PNG is a deterministic rendering of captured
terminal cells, not a photograph of the user's workshop machine.
"""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
import contextlib
import datetime
import errno
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import pty
import re
import select
import signal
import struct
import subprocess
import sys
import termios
import time
import unicodedata

SGR = re.compile(r"\x1b\[[0-9;]*m")
MATRIX = ((40, 25), (80, 25), (80, 50), (120, 50), (160, 50))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cells(text: str) -> int:
    return sum(0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in text)


def geometry(text: str) -> dict:
    """Record borders and full dividers independently of ANSI styling."""
    borders = []
    dividers = []
    for index, line in enumerate(text.splitlines(), 1):
        stripped = line.lstrip(" ")
        indent = len(line) - len(stripped)
        if re.fullmatch(r"[╭╰]─+[╮╯]|\+-+\+", stripped):
            borders.append({"row": index, "left_margin": indent, "cells": cells(stripped)})
        # A paired CPU/RAM heading has two title prefixes and is intentionally
        # not a full-width divider. Record the single full section rules only.
        prefix = "─── " if stripped.startswith("─── ") else "--- "
        if stripped.startswith(prefix) and stripped.count(prefix) == 1 and stripped.endswith(prefix[0]):
            dividers.append({"row": index, "left_margin": indent, "cells": cells(stripped)})
    if borders:
        edge = (borders[0]["left_margin"], borders[0]["cells"])
        if any((x["left_margin"], x["cells"]) != edge for x in borders + dividers):
            raise RuntimeError("Header borders and full section dividers do not share their boundaries")
    return {"borders": borders, "full_dividers": dividers}


def capture(command: list[str], columns: int, rows: int, *, plain: bool = False,
            term: str = "xterm-256color", locale: str = "C.UTF-8", deadline: float = 10.0) -> tuple[bytes, float]:
    start = time.monotonic()
    pid, master = pty.fork()
    if pid == 0:
        try:
            fcntl.ioctl(1, termios.TIOCSWINSZ, struct.pack("HHHH", rows, columns, 0, 0))
            env = os.environ.copy()
            env.update(TERM=term, COLUMNS=str(columns), LINES=str(rows), LC_ALL=locale, LANG=locale)
            if plain:
                env["NO_COLOR"] = "1"
            else:
                env.pop("NO_COLOR", None)
            os.execvpe(command[0], command, env)
        except Exception as exc:
            os.write(2, ("capture child: %s\n" % exc).encode())
            os._exit(127)
    chunks = []
    count = 0
    timed_out = False
    try:
        while True:
            if time.monotonic() - start > deadline:
                timed_out = True
                os.killpg(pid, signal.SIGKILL)
                break
            ready, _, _ = select.select([master], [], [], 0.05)
            if not ready:
                continue
            try:
                part = os.read(master, 65536)
            except OSError as exc:
                if exc.errno == errno.EIO:
                    break
                raise
            if not part:
                break
            chunks.append(part)
            count += len(part)
            if count > 2 * 1024 * 1024:
                os.killpg(pid, signal.SIGKILL)
                raise RuntimeError("MOTD capture exceeded 2 MiB")
    finally:
        os.close(master)
        _, status = os.waitpid(pid, 0)
    raw = b"".join(chunks)
    code = os.waitstatus_to_exitcode(status)
    if timed_out:
        raise RuntimeError("MOTD exceeded capture deadline %.1fs" % deadline)
    if code:
        raise RuntimeError("MOTD exited %s: %s" % (code, raw.decode("utf-8", "replace")[-2000:]))
    if not raw.strip():
        raise RuntimeError("MOTD produced no output in manual PTY invocation")
    return raw, time.monotonic() - start


def render(raw_path: Path, columns: int, rows: int, *, theme: str = "dark", suffix: str = "") -> dict:
    png = raw_path.with_name(raw_path.stem + suffix + ".png")
    txt = raw_path.with_name(raw_path.stem + suffix + ".screen.txt")
    tool = Path(__file__).with_name("render_terminal.py")
    result = subprocess.run([sys.executable, str(tool), str(raw_path), "--columns", str(columns),
                             "--rows", str(rows), "--output", str(png), "--screen-text", str(txt),
                             "--theme", theme], check=True, capture_output=True, text=True)
    metadata = json.loads(result.stdout)
    metadata.update(png=png.name, png_sha256=digest(png), screen_text=txt.name)
    if metadata["unsupported_glyphs"]:
        raise RuntimeError("Unsupported rendered glyphs: %r" % metadata["unsupported_glyphs"])
    return metadata


def main() -> int:
    project = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--script", type=Path, default=project / "workshop-motd.sh")
    parser.add_argument("--fixture", type=Path)
    parser.add_argument("--out", type=Path, default=project / "examples")
    parser.add_argument("--label", default="LIVE preparation environment; not the user's workshop machine")
    parser.add_argument("--matrix", action="store_true")
    parser.add_argument("--live-load", action="store_true", help="development-only bounded CPU/RAM and 16 MiB scratch-write workload")
    parser.add_argument("--size", default="80x50")
    parser.add_argument("--prefix", default="workshop")
    args = parser.parse_args()
    if args.live_load and (args.fixture or args.matrix):
        parser.error("--live-load is a single live capture, incompatible with --fixture or --matrix")
    script = args.script.resolve()
    if not script.is_file():
        parser.error("MOTD file does not exist: " + str(script))
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", args.prefix):
        parser.error("--prefix must contain only letters, digits, underscore or hyphen")
    if not re.fullmatch(r"[0-9]+x[0-9]+", args.size):
        parser.error("--size should look like 80x50")
    args.out.mkdir(parents=True, exist_ok=True)
    sizes = MATRIX if args.matrix else (tuple(map(int, args.size.split("x"))),)
    fixture = args.fixture.resolve() if args.fixture else None
    command = ["/bin/bash", "--noprofile", "--norc", str(script), "--show"]
    if fixture:
        command += ["--fixture", str(fixture)]
    specs = [(c, r, "", False, False) for c, r in sizes]
    if args.matrix:
        specs += [(80, 50, "-ascii", False, True), (80, 50, "-plain", True, False)]
    report = {
        "captured_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "data_origin": "SIMULATED WORKSHOP FIXTURE; not measurements from Interactive" if fixture else args.label,
        "runtime_sha256": digest(script),
        "runtime": "workshop-motd.sh; only Bash and standard Linux utilities in production",
        "capture": "real pseudo-terminal, original stdout/stderr bytes retained",
        "viewport": "final terminal screen after the MOTD completes, without an added prompt",
        "runs": [],
    }
    if fixture:
        report["fixture_sha256"] = {str(p.relative_to(fixture)): digest(p) for p in sorted(fixture.rglob("*")) if p.is_file()}
    load_context = contextlib.nullcontext(None)
    if args.live_load:
        spec = importlib.util.spec_from_file_location("motd_test_processes", project / "tests/test-processes.py")
        if spec is None or spec.loader is None:
            parser.error("process test helper is unavailable")
        helper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(helper)
        load_context = helper.live_loads()
    with load_context as workload:
        if workload:
            time.sleep(0.5)  # Test preparation only; production MOTD never sleeps.
            report["data_origin"] = "LIVE preparation Linux environment with bounded real CPU/RAM and scratch-write children; not Interactive's machine"
            report["live_workload"] = dict(workload)
            report["live_workload"]["description"] = "CPU loop with 16 MiB resident allocation; one 16 MiB regular-file write followed by an idle hold; lifetime averages"
            report["live_workload"]["warmup_seconds"] = 0.5
        for capture_spec in specs:
            capture_one(command, args, report, capture_spec)
    if args.live_load:
        info = report["live_workload"]
        info["scratch_cleaned"] = not Path(info["scratch_path"]).exists()
        info["children_cleaned"] = all(not Path("/proc/%s" % info[key]).exists() for key in ("cpu_pid", "write_pid"))
        if not info["scratch_cleaned"] or not info["children_cleaned"]:
            raise RuntimeError("Live workload cleanup did not complete")
    if digest(script) != report["runtime_sha256"]:
        raise RuntimeError("Runtime changed during capture; rerun against a stable version")
    if fixture:
        final_fixture = {str(p.relative_to(fixture)): digest(p) for p in sorted(fixture.rglob("*")) if p.is_file()}
        if final_fixture != report["fixture_sha256"]:
            raise RuntimeError("Fixture changed during capture; rerun against stable inputs")
    (args.out / "capture-report.json").write_text(json.dumps(report, indent=2) + "\n")
    return 0


def capture_one(command: list[str], args: argparse.Namespace, report: dict, capture_spec: tuple) -> None:
    columns, rows, variant, plain, ascii_only = capture_spec
    if not (10 <= columns <= 500 and 10 <= rows <= 200):
        raise ValueError("capture dimensions outside development bounds")
    child_command = command + ["--width", str(columns)]
    if ascii_only:
        child_command += ["--ascii"]
    raw, elapsed = capture(child_command, columns, rows, plain=plain, locale="C" if ascii_only else "C.UTF-8")
    text = raw.decode("utf-8", "strict")
    uncoloured = SGR.sub("", text).replace("\r\n", "\n")
    if "\x1b" in uncoloured:
        raise RuntimeError("Runtime emitted a terminal escape other than SGR styling")
    lengths = [cells(line) for line in uncoloured.splitlines()]
    if max(lengths, default=0) > columns:
        raise RuntimeError("Output line exceeds terminal width: %d > %d" % (max(lengths), columns))
    if plain and "\x1b" in text:
        raise RuntimeError("NO_COLOR still emitted ANSI styling")
    if ascii_only and any(ord(c) > 127 for c in uncoloured):
        raise RuntimeError("ASCII fixture emitted a non-ASCII glyph")
    stem = "%s-%dx%d%s" % (args.prefix, columns, rows, variant)
    raw_path = args.out / (stem + ".ansi")
    raw_path.write_bytes(raw)
    (args.out / (stem + ".full.txt")).write_text(uncoloured, encoding="utf-8")
    rendered = render(raw_path, columns, rows)
    item = {"name": stem, "columns": columns, "rows": rows, "exit_code": 0,
            "elapsed_seconds": round(elapsed, 6), "ansi": raw_path.name, "ansi_sha256": digest(raw_path),
            "max_logical_line_cells": max(lengths, default=0), "plain": plain, "ascii": ascii_only,
            "renderer": rendered, "geometry": geometry(uncoloured)}
    if (columns, rows, variant) == (80, 50, ""):
        item["light_theme"] = render(raw_path, columns, rows, theme="light", suffix="-light")
    report["runs"].append(item)
    print("Captured %s: %s rows including cursor, %s scrolled" % (stem, rendered["total_rows_including_cursor"], rendered["scrolled_rows"]))

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        print("capture.py: " + str(exc), file=sys.stderr)
        raise SystemExit(1)
