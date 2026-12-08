#!/usr/bin/env python3
"""Watch ./mem.dump. Press g, type a hex range, and press Enter to focus.
Press g then Enter for all memory, or Esc to cancel. Use /<hex address> and Enter to toggle yellow text.

Stop with Ctrl+C.
"""

import argparse
from pathlib import Path
from itertools import zip_longest
import os
import re
import select
import shutil
import sys
import time


COLORS = dict(zip(("black", "red", "green", "yellow", "blue", "magenta", "cyan", "white"), range(30, 38)))
STACK_REGION = "0F0-0FF"
DATA_REGION = "100-FFF"


def hex_region(text):
    match = re.fullmatch(r"(?:0x)?([0-9a-f]{1,3})-(?:0x)?([0-9a-f]{1,3})", text, re.IGNORECASE)
    if match:
        first, last = (int(n, 16) for n in match.groups())
        if first <= last:
            return range(first, last + 1)
    raise argparse.ArgumentTypeError("expected an inclusive hex range such as 0F0-0FF (000 through FFF)")


def add_region_options(parser):
    parser.add_argument("--focus", type=hex_region, metavar="HEX-HEX", default="000-FFF",
                        help="show this inclusive address range (default 000-FFF); press g in the memory pane to change it")
    group = parser.add_argument_group("memory highlighting while cd.traps exists")
    for name, region, color in (("stack", STACK_REGION, "yellow"), ("data", DATA_REGION, "cyan")):
        group.add_argument(f"--{name}-region", type=hex_region, metavar="HEX-HEX", default=region,
                           help=f"inclusive {name} addresses (default {region})")
        group.add_argument(f"--{name}-color", choices=COLORS, default=color,
                           help=f"{name} foreground color (default {color})")


def format_dump(data, width=80, focus=range(0x1000)):
    words = data.split()
    if len(words) > 0x1000 or any(
        re.fullmatch(r"[0-9a-fA-FxXzZ]{4}", word) is None for word in words
    ):
        raise ValueError("expected up to 4096 four-digit hex words (including Verilog X/Z)")
    if words and focus.start >= len(words):
        return f"No dumped words in {focus.start:03X}-{focus[-1]:03X}"
    entries = [f"{address:03X}: {word.upper()}"
               for address, word in enumerate(words[focus.start:focus.stop], focus.start)]
    columns = max(1, (width + 2) // 11)
    return "\n".join("  ".join(entries[i:i + columns]) for i in range(0, len(entries), columns))


def instruction_colors():
    """None disables debugger colors. An empty map leaves just the memory regions."""
    if not Path("cd.traps").is_file():
        return None
    try:
        with open("cd.state", "rb") as state:
            pc = state.readline().strip()
    except OSError:
        return {}
    if not re.fullmatch(rb"[0-9A-Fa-f]{4}", pc):
        return {}
    address = int(pc, 16)
    try:
        with open("cram.data", "rb") as cram:
            for line in cram:
                marker = re.match(rb"^// \\M([0-9A-Fa-f]+)L[1-9][0-9]*:", line)
                if marker and int(marker[1], 16) == address:
                    words = next(cram, b"").split()
                    if words and all(re.fullmatch(rb"[0-9A-Fa-f]{4}", word) for word in words):
                        return dict.fromkeys(range(address, address + len(words)), 32)
                    break
    except OSError:
        pass
    return {address: 31}


def highlight_line(line, highlighted, instruction=None, stack_region=hex_region(STACK_REGION),
                   data_region=hex_region(DATA_REGION), stack_color="yellow", data_color="cyan"):
    def color_word(entry):
        address = int(entry[2][:3], 16)
        if instruction is not None and address in instruction:
            color = instruction[address]
        elif address in highlighted:
            color = 33
        elif instruction is not None and address in stack_region:
            color = COLORS[stack_color]
        elif instruction is not None and address in data_region:
            color = COLORS[data_color]
        else:
            return entry[0]
        return f"{entry[1]}{entry[2]}\033[{color}m{entry[3]}\033[39m"

    return re.sub(
        r"(^|  )([0-9A-F]{3}: )([0-9A-FXZ]{4})(?=  |$)",
        color_word,
        line,
    )


def screen_updates(previous, current):
    updates = []
    for row, (old, new) in enumerate(zip_longest(previous, current, fillvalue=""), 1):
        if old == new:
            continue
        full_row = f"\033[{row};1H{new}"
        if old and len(re.sub(r"\033\[\d+m", "", old)) > len(re.sub(r"\033\[\d+m", "", new)):
            full_row += "\033[K"
        elif old and old[:5] == new[:5] and new[3:5] == ": ":
            # Each cell is "AAA: WWWW" with two spaces between cells.
            before, after = old.split("  "), new.split("  ")
            if len(before) == len(after):
                words = "".join(
                    f"\033[{row};{6 + 11 * i}H{cell[5:]}"
                    for i, cell in enumerate(after) if cell != before[i]
                )
                if len(words) < len(full_row):
                    updates.append(words)
                    continue
        updates.append(full_row)
    return "".join(updates)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_region_options(parser)
    regions = vars(parser.parse_args())
    focus = regions.pop("focus")
    path = Path("mem.dump")
    previous = []
    previous_size = None
    last_data = ""
    empty_since = None
    error_since = None
    terminal = sys.stdout.isatty()
    input_fd = None
    original_termios = None
    highlighted = set()
    command = ""
    input_error = ""
    try:
        if terminal and sys.stdin.isatty() and os.name == "posix":
            import termios

            input_fd = sys.stdin.fileno()
            original_termios = termios.tcgetattr(input_fd)
            settings = original_termios.copy()
            settings[3] &= ~(termios.ICANON | termios.ECHO | termios.ECHONL)
            termios.tcsetattr(input_fd, termios.TCSANOW, settings)
        if terminal:
            print("\033[?1049h\033[?25l", end="", flush=True)
        while True:
            size = shutil.get_terminal_size()
            try:
                data = path.read_text(encoding="ascii")
                if data.strip():
                    output = format_dump(data, size.columns, focus)
                    last_data = data
                    empty_since = None
                else:
                    now = time.monotonic()
                    if empty_since is None:
                        empty_since = now
                    output = (
                        "Memory is empty" if now - empty_since >= 2
                        else format_dump(last_data, size.columns, focus)
                    )
            except (OSError, UnicodeError, ValueError) as error:
                empty_since = None
                now = time.monotonic()
                if error_since is None:
                    error_since = now
                output = (
                    f"mem.dump: {error}" if now - error_since >= 2
                    else format_dump(last_data, size.columns, focus)
                )
            else:
                error_since = None
            lines = output.splitlines()
            if terminal:
                # ponytail: show the first screen only; add paging for later addresses.
                lines = [line[:size.columns] for line in lines[:size.lines]]
                instruction = instruction_colors()
                if highlighted or instruction is not None:
                    lines = [highlight_line(line, highlighted, instruction, **regions) for line in lines]
                if command:
                    label = "Focus (HEX-HEX, empty for all)" if command[0] == "g" else "Highlight address"
                    prompt = f"{input_error}{label}: {command[1:]}"
                    lines = lines[:size.lines - 1] + [prompt[:size.columns]]
                if size != previous_size:
                    update = "\033[H\033[J" + screen_updates([], lines)
                else:
                    update = screen_updates(previous, lines)
            else:
                update = output + "\n" if lines != previous else ""
            if update:
                print(update, end="", flush=True)
            previous, previous_size = lines, size
            if input_fd is None:
                time.sleep(0.1)
            elif select.select([input_fd], [], [], 0.1)[0]:
                keys = os.read(input_fd, 4096)
                if not keys:
                    input_fd = None
                for key in keys.decode("ascii", errors="ignore"):
                    input_error = ""
                    if not command:
                        if key in "g/":
                            command = key
                    elif key == "\x1b":
                        command = ""
                    elif key in "\x7f\b":
                        command = command[:-1]
                    elif key in "\r\n":
                        value = command[1:].strip()
                        if command[0] == "g":
                            try:
                                focus = hex_region(value or "000-FFF")
                            except argparse.ArgumentTypeError:
                                input_error = "Invalid range. "
                                continue
                        elif re.fullmatch(r"(?:0[xX])?[0-9a-fA-F]{1,3}", value):
                            highlighted.symmetric_difference_update({int(value, 16)})
                        command = ""
                    elif key.isprintable() and len(command) < 32:
                        command += key
    finally:
        if original_termios is not None:
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSANOW, original_termios)
        if terminal:
            print("\033[?25h\033[?1049l", end="", flush=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
