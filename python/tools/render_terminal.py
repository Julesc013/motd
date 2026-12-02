#!/usr/bin/env python3
"""Render captured terminal output to an exact-cell PNG, using Python stdlib only.

Example:
    python3 render_terminal.py capture.ansi -c 80 -r 25 -o capture-80x25.png
    python3 render_terminal.py capture.ansi -c 40 -r 25 --full -o scrollback.png

The input is UTF-8 output captured from a PTY (normally CRLF line endings).
The default image is the final viewport after the entire input has printed;
--full includes earlier scrollback. This is a deterministic terminal rendering,
not a photograph or evidence of execution on the user's own machine.

The bundled font atlas is DejaVu Sans Mono, regular and bold, rasterised at
20px into 12x24px terminal cells. Its licence is in FONT-LICENSE.txt. No installed
fonts, Pillow, browser, package installation or network connection is needed.

Supported: CR, LF, TAB, BS, UTF-8, delayed autowrap, SGR colours/style, and
common CSI cursor/erase commands. Unknown escapes are rejected. Unknown
glyphs use a visible replacement and are reported. East Asian full-width
characters occupy two cells; an unavailable glyph is still visibly marked.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import sys
import unicodedata
import zlib
from dataclasses import dataclass, replace
from pathlib import Path

CELL_WIDTH = 12
CELL_HEIGHT = 24
DEFAULT_FG = (216, 222, 233)
DEFAULT_BG = (15, 18, 24)
# A fixed, readable ANSI palette; actual terminal applications can map these
# same SGR colours differently. This palette is also used by local reproductions.
PALETTE = (
    (46, 52, 64), (191, 97, 106), (163, 190, 140), (235, 203, 139),
    (129, 161, 193), (180, 142, 173), (136, 192, 208), (216, 222, 233),
    (76, 86, 106), (208, 135, 145), (180, 213, 157), (250, 224, 165),
    (154, 187, 217), (204, 166, 197), (156, 215, 230), (236, 239, 244),
)
LIGHT_FG = (36, 41, 48)
LIGHT_BG = (250, 250, 248)
LIGHT_PALETTE = (
    (44, 49, 55), (164, 34, 45), (40, 108, 40), (136, 96, 0),
    (30, 89, 165), (123, 50, 138), (0, 103, 119), LIGHT_FG,
    (79, 86, 94), (182, 40, 53), (47, 120, 47), (151, 106, 0),
    (41, 103, 178), (137, 65, 150), (0, 117, 134), (62, 70, 79),
)


@dataclass(frozen=True)
class Style:
    fg: tuple[int, int, int] = DEFAULT_FG
    bg: tuple[int, int, int] = DEFAULT_BG
    bold: bool = False
    dim: bool = False
    reverse: bool = False


@dataclass(frozen=True)
class Cell:
    char: str = " "
    style: Style = Style()


class Terminal:
    """A scrolling screen retaining history, for the upstream SGR output."""

    def __init__(self, columns: int, rows: int):
        self.columns = columns
        self.rows = rows
        self.lines: list[list[Cell]] = []
        self.x = 0
        self.y = 0
        self.origin = 0
        self.style = Style()
        self.wrap_pending = False
        self.saved_cursor = (0, 0)
        self._ensure()

    def _blank(self) -> list[Cell]:
        return [Cell(" ", self.style) for _ in range(self.columns)]

    def _ensure(self) -> None:
        while len(self.lines) <= self.y:
            self.lines.append(self._blank())

    def _newline(self) -> None:
        self.y += 1
        if self.y >= self.origin + self.rows:
            self.origin = self.y - self.rows + 1
        self.wrap_pending = False
        self._ensure()

    def put(self, char: str) -> None:
        if unicodedata.combining(char):
            previous = self.x if self.wrap_pending else self.x - 1
            if previous >= 0:
                old = self.lines[self.y][previous]
                combined = unicodedata.normalize("NFC", old.char + char)
                self.lines[self.y][previous] = Cell(combined, old.style)
            return
        width = 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
        if self.wrap_pending or (width == 2 and self.x == self.columns - 1):
            self.x = 0
            self._newline()
        self._ensure()
        self.lines[self.y][self.x] = Cell(char, self.style)
        if width == 2 and self.x + 1 < self.columns:
            self.lines[self.y][self.x + 1] = Cell("", self.style)
        self.x += width
        if self.x >= self.columns:
            self.x = self.columns - 1
            self.wrap_pending = True

    def _colour(self, index: int) -> tuple[int, int, int]:
        if index < 16:
            return PALETTE[max(0, index)]
        if index < 232:
            level = (0, 95, 135, 175, 215, 255)
            value = index - 16
            return (level[value // 36], level[(value // 6) % 6], level[value % 6])
        gray = min(255, 8 + 10 * (index - 232))
        return (gray, gray, gray)

    def _sgr(self, args: list[int]) -> None:
        i = 0
        while i < len(args):
            n = args[i]
            if n == 0:
                self.style = Style()
            elif n == 1:
                self.style = replace(self.style, bold=True)
            elif n == 2:
                self.style = replace(self.style, dim=True)
            elif n == 22:
                self.style = replace(self.style, bold=False, dim=False)
            elif n in (7, 27):
                self.style = replace(self.style, reverse=(n == 7))
            elif n == 39:
                self.style = replace(self.style, fg=DEFAULT_FG)
            elif n == 49:
                self.style = replace(self.style, bg=DEFAULT_BG)
            elif 30 <= n <= 37 or 90 <= n <= 97:
                index = n - 30 if n < 90 else n - 90 + 8
                self.style = replace(self.style, fg=PALETTE[index])
            elif 40 <= n <= 47 or 100 <= n <= 107:
                index = n - 40 if n < 100 else n - 100 + 8
                self.style = replace(self.style, bg=PALETTE[index])
            elif n in (38, 48) and i + 2 < len(args):
                name = "fg" if n == 38 else "bg"
                if args[i + 1] == 5:
                    colour = self._colour(args[i + 2])
                    i += 2
                elif args[i + 1] == 2 and i + 4 < len(args):
                    colour = tuple(max(0, min(255, v)) for v in args[i + 2:i + 5])
                    i += 4
                else:
                    raise ValueError("Unsupported extended SGR colour")
                self.style = replace(self.style, **{name: colour})
            else:
                raise ValueError(f"Unsupported SGR attribute: {n}")
            i += 1

    def _csi(self, parameters: str, command: str) -> None:
        if parameters.startswith("?") and command in ("h", "l"):
            if parameters not in ("?25", "?2004"):
                raise ValueError(f"Unsupported terminal mode: {parameters}{command}")
            return  # Cursor visibility and bracketed paste do not change cells.
        if not re.fullmatch(r"[0-9;]*", parameters):
            raise ValueError(f"Unsupported CSI parameters: {parameters!r}")
        args = [int(value or 0) for value in parameters.split(";")]
        n = args[0] or 1
        if command == "m":
            self._sgr(args)
            return  # SGR does not cancel delayed autowrap.
        self.wrap_pending = False
        if command in ("H", "f"):
            self.y = self.origin + min(self.rows - 1, n - 1)
            self.x = min(self.columns - 1, (args[1] or 1) - 1 if len(args) > 1 else 0)
        elif command == "A":
            self.y = max(self.origin, self.y - n)
        elif command == "B":
            self.y = min(self.origin + self.rows - 1, self.y + n)
        elif command == "C":
            self.x = min(self.columns - 1, self.x + n)
        elif command == "D":
            self.x = max(0, self.x - n)
        elif command == "G":
            self.x = min(self.columns - 1, n - 1)
        elif command == "K":
            self._ensure()
            start = 0 if args[0] in (1, 2) else self.x
            end = self.columns if args[0] in (0, 2) else self.x + 1
            self.lines[self.y][start:end] = [Cell(" ", self.style)] * (end - start)
        elif command == "J" and args[0] in (0, 2):
            end = self.origin + self.rows
            while len(self.lines) < end:
                self.lines.append(self._blank())
            start = self.origin if args[0] == 2 else self.y
            for row in range(start, end):
                col = self.x if args[0] == 0 and row == self.y else 0
                self.lines[row][col:] = [Cell(" ", self.style)] * (self.columns - col)
        elif command == "s":
            self.saved_cursor = (self.x, self.y)
        elif command == "u":
            self.x, self.y = self.saved_cursor
        else:
            raise ValueError(f"Unsupported CSI command: {parameters}{command}")
        self._ensure()

    def feed(self, content: str) -> None:
        offset = 0
        while offset < len(content):
            char = content[offset]
            if char == "\x1b":
                match = re.match(r"\x1b\[([0-9;?]*)([@-~])", content[offset:])
                if not match:
                    raise ValueError(f"Unsupported escape at character {offset}: {content[offset:offset + 20]!r}")
                self._csi(match[1], match[2])
                offset += len(match[0])
                continue
            if char == "\r":
                self.x = 0
                self.wrap_pending = False
            elif char == "\n":
                self._newline()
            elif char == "\t":
                self.x = min(self.columns - 1, ((self.x // 8) + 1) * 8)
                self.wrap_pending = False
            elif char == "\b":
                self.x = max(0, self.x - 1)
                self.wrap_pending = False
            elif char in ("\x07", "\x00"):
                pass
            elif ord(char) < 32 or ord(char) == 127:
                raise ValueError(f"Unsupported control character U+{ord(char):04X}")
            else:
                self.put(char)
            offset += 1

    def view(self, full: bool = False) -> list[list[Cell]]:
        start = 0 if full else self.origin
        count = max(self.rows, self.y + 1) if full else self.rows
        available = self.lines[start:start + count]
        return available + [[Cell() for _ in range(self.columns)] for _ in range(count - len(available))]


def load_atlas(path: Path) -> dict[str, tuple[bytes, bytes]]:
    data = zlib.decompress(path.read_bytes())
    if data[:8] != b"MOTDFNT1":
        raise ValueError("Invalid terminal font atlas")
    width, height, count = struct.unpack_from(">HHI", data, 8)
    if (width, height) != (CELL_WIDTH, CELL_HEIGHT):
        raise ValueError("Font atlas cell dimensions do not match renderer")
    offset = 16
    atlas = {}
    size = width * height
    for _ in range(count):
        codepoint = struct.unpack_from(">I", data, offset)[0]
        offset += 4
        atlas[chr(codepoint)] = (data[offset:offset + size], data[offset + size:offset + 2 * size])
        offset += 2 * size
    if offset != len(data):
        raise ValueError("Trailing or truncated font atlas data")
    return atlas


def _chunk(name: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data) & 0xFFFFFFFF)


def render_png(lines: list[list[Cell]], output: Path, atlas: dict, metadata: dict, theme: str = "dark") -> list[str]:
    width, height = len(lines[0]) * CELL_WIDTH, len(lines) * CELL_HEIGHT
    background = LIGHT_BG if theme == "light" else DEFAULT_BG
    colour_map = dict(zip(PALETTE, LIGHT_PALETTE)) if theme == "light" else {}
    if theme == "light":
        colour_map.update({DEFAULT_FG: LIGHT_FG, DEFAULT_BG: LIGHT_BG})
    pixels = bytearray(bytes(background) * (width * height))
    unsupported = set()
    rendered_cells = {}
    for row, cells in enumerate(lines):
        for col, cell in enumerate(cells):
            if cell not in rendered_cells:
                char, style = cell.char, cell.style
                fg, bg = (style.bg, style.fg) if style.reverse else (style.fg, style.bg)
                fg, bg = colour_map.get(fg, fg), colour_map.get(bg, bg)
                if style.dim:
                    fg = tuple((f * 2 + b) // 3 for f, b in zip(fg, bg))
                if char and char not in atlas:
                    unsupported.add(char)
                    char = "\ufffd"
                mask = atlas.get(char or " ", atlas["\ufffd"])[int(style.bold)]
                rendered = bytearray()
                for alpha in mask:
                    rendered.extend((f * alpha + b * (255 - alpha) + 127) // 255 for f, b in zip(fg, bg))
                rendered_cells[cell] = bytes(rendered)
            rendered = rendered_cells[cell]
            for y in range(CELL_HEIGHT):
                source = y * CELL_WIDTH * 3
                target = ((row * CELL_HEIGHT + y) * width + col * CELL_WIDTH) * 3
                pixels[target:target + CELL_WIDTH * 3] = rendered[source:source + CELL_WIDTH * 3]
    raw = b"".join(b"\0" + pixels[row * width * 3:(row + 1) * width * 3] for row in range(height))
    png = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    png += _chunk(b"tEXt", b"Description\0Deterministic rendering of captured ANSI terminal output; 12x24 pixel cells")
    png += _chunk(b"tEXt", b"SourceSHA256\0" + metadata["source_sha256"].encode("ascii"))
    png += _chunk(b"IDAT", zlib.compress(raw, 9)) + _chunk(b"IEND", b"")
    output.write_bytes(png)
    return sorted(unsupported)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", type=Path, help="UTF-8 ANSI transcript captured from a PTY")
    parser.add_argument("-c", "--columns", type=int, required=True)
    parser.add_argument("-r", "--rows", type=int, required=True)
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--full", action="store_true", help="include scrollback above the final viewport")
    parser.add_argument("--lf-is-crlf", action="store_true", help="convert bare LF to CRLF (only for non-PTY text)")
    parser.add_argument("--metadata", type=Path, help="also write JSON dimensions, scrollback and source hash")
    parser.add_argument("--screen-text", "--text-output", dest="screen_text", type=Path, help="also write the displayed character grid")
    parser.add_argument("--atlas", type=Path, default=Path(__file__).with_name("terminal-font.bin.zlib"))
    parser.add_argument("--theme", choices=("dark", "light"), default="dark")
    args = parser.parse_args()
    if not (1 <= args.columns <= 1000 and 1 <= args.rows <= 1000):
        parser.error("columns and rows must each be between 1 and 1000")
    raw = args.input.read_bytes()
    content = raw.decode("utf-8", errors="strict")
    if args.lf_is_crlf:
        content = content.replace("\r\n", "\n").replace("\n", "\r\n")
    terminal = Terminal(args.columns, args.rows)
    terminal.feed(content)
    lines = terminal.view(args.full)
    metadata = {
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "columns": args.columns, "terminal_rows": args.rows, "image_rows": len(lines),
        "cell_width_px": CELL_WIDTH, "cell_height_px": CELL_HEIGHT,
        "image_width_px": args.columns * CELL_WIDTH, "image_height_px": len(lines) * CELL_HEIGHT,
        "full_scrollback": args.full, "scrolled_rows": terminal.origin,
        "total_rows_including_cursor": terminal.y + 1,
        "cursor_column_0_based": terminal.x, "cursor_row_0_based": terminal.y - terminal.origin,
        "palette": f"fixed bundled {args.theme} ANSI palette; terminal theme may differ",
        "font": "DejaVu Sans Mono 20px, normal/bold",
    }
    metadata["unsupported_glyphs"] = render_png(lines, args.output, load_atlas(args.atlas), metadata, args.theme)
    if args.screen_text:
        args.screen_text.write_text("\n".join("".join(cell.char or " " for cell in line) for line in lines) + "\n", encoding="utf-8")
    if args.metadata:
        args.metadata.write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(metadata, ensure_ascii=False))
    if metadata["unsupported_glyphs"]:
        print("Warning: unsupported glyphs were rendered as replacement symbols.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, UnicodeError) as error:
        print(f"render_terminal.py: {error}", file=sys.stderr)
        raise SystemExit(1)
