"""Interactive terminal debugger for the LabCPU Icarus simulation (make tui)."""

import curses
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from cu_states import read_states

CONTROL_UNIT = sys.argv[1]

HERE = Path(__file__).resolve().parent
TEMPLATE = (HERE / "cd.txt").read_text(encoding="utf-8")
SOURCE = (HERE / CONTROL_UNIT).read_text()
VALUES, BLOCKS = read_states(SOURCE)
STATES = {value: name for name, value in VALUES.items()}
STATE_NAMES = {f"{value:04X}": name for value, name in STATES.items()}
SESSION = os.environ.get("LABCPU_SESSION") == str(Path.cwd())
SNAPSHOT = Path("fetch.snapshot")
REGS = "RA RB RC SP XA XB BA BB".split()
OPS = "ADC SBB1 SBB2 NOT AND OR XOR SHL SHR SAR".split()
FIELDS = [r.lower() for r in REGS] + (
    "t1 t2 adr pc ir bus state aio io_out io_in flag fr res opcode carry reg enables cop d mod rg rm".split()
)
ENABLES = "t1w$ t1o$ t2w$ t2o$ maw$ raw$ ma_oe rgo$ $rgw $rao $pcw pco$ irw$ $ri $fra fro$ $frb ao$ ioa$ iow$ $ior ioa_oe".split()


def read_frame(sim, previous=None):
    ram = previous[1] if previous else None
    ram_bits = previous[0].get("ram_bits") if previous else None
    reg_bits = None
    for line in sim.stdout:
        tag, _, data = line.strip().partition(" ")
        if tag == "RAM_BITS":
            ram_bits = data
        elif tag == "REG_BITS":
            reg_bits = data
        elif tag == "RAM":
            ram = tuple(data.upper().split())
            if len(ram) != 1024:
                raise ValueError("incomplete RAM snapshot")
        elif tag == "FRAME" and ram is not None:
            frame = dict(zip(FIELDS, data.upper().split(), strict=True))
            frame.update(zip(ENABLES, frame.pop("enables"), strict=True))
            if SESSION:
                frame["ram_bits"] = ram_bits
                frame["fetch"] = previous[0]["fetch"] if previous else None
                if reg_bits is not None:
                    frame["fetch"] = (reg_bits, ram_bits)
            return frame, ram
        elif tag in ("ERROR:", "FATAL:"):
            raise RuntimeError(line.strip())
        else:
            print(line.rstrip(), file=sys.stderr)
    raise RuntimeError("Verilog simulator exited before sending a frame")


def decoded(f):
    cop, mode, rg, rm = (f[key] for key in ("cop", "mod", "rg", "rm"))
    fields = f"COP={cop} D={f['d']} MOD={mode} RG={rg} RM={rm}"
    if any(c not in "01" for c in cop + rg + rm + mode + f["d"]):
        return fields
    src = REGS[int(rg, 2)]
    dst = REGS[int(rm, 2)]
    if cop[:6] == "100000":
        port = int(f["ir"][:2], 16)
        return ("IN" if cop[-1] == "0" else "OUT") + f" {int(f'{port:08b}'[::-1], 2):02X}"
    if mode == "00":
        if rm[0] == "0":
            dst = ("BB" if rm[1] == "1" else "BA") + "+" + ("XB" if rm[2] == "1" else "XA")
        dst = f"[{dst}]"
    elif mode != "11":
        return fields
    op = int(cop[-3:], 2)
    if cop.startswith("0001") and op < 7:
        return f"{('INC', 'DEC', 'NEG', 'NOT', 'SHL', 'SHR', 'SAR')[op]} {dst}"
    if cop.startswith("010") and op < 7:
        mnemonic = ("ADD", "ADC", "SUB", "SBB", "AND", "OR", "XOR")[op]
        if cop[3] == "0":
            mnemonic = {2: "CMP", 4: "TEST"}.get(op, mnemonic)
        if f["d"] == "1":
            dst, src = src, dst
        return f"{mnemonic} {dst}, {src}"
    return fields


def state_name(raw):
    if re.fullmatch("[0-9A-F]{4}", raw):
        state = int(raw, 16)
        base = max((value for value in STATES if value <= state), default=None)
        if base is not None:
            return STATES[base] + (f"+{state-base}" if state != base else "")
    return raw


def render(f, ram, peek, previous):
    diagram = TEMPLATE
    for tag in ENABLES:
        if tag in ("ma_oe", "ioa_oe"):
            if f[tag] == "1":
                address = "$adr" if tag == "ma_oe" else "$aio"
                diagram = diagram.replace(address + " ", address + "→")
            continue
        arrow = "↓" if tag.endswith("$") or tag == "$fra" else "↑"
        marker = arrow if f[tag] == "1" else "?" if f[tag] != "0" else " "
        marker = marker.rjust(len(tag)) if tag.endswith("$") else marker.ljust(len(tag))
        diagram = diagram.replace(tag, marker)
    if "1" in (f["rgo$"], f["$rgw"]) and f["reg"] in "01234567":
        name = REGS[int(f["reg"])]
        diagram = diagram.replace(f" {name} ", f"→{name} ")
    for name in [r.lower() for r in REGS] + ["pc", "t1", "t2", "ir", "adr", "aio", "bus"]:
        diagram = diagram.replace(("$" + name).ljust(4), f[name])
    op = OPS[int(f["opcode"])] if f["opcode"] in "0123456789" else "?"
    a = "T1" if f["t1o$"] == "1" else "0"
    b = "T2" if f["t2o$"] == "1" else "0"
    io_data = ""
    address = previous["aio"][-2:] if previous is not None and previous["ioa_oe"] == "1" else "00"
    if previous is not None and previous["iow$"] == "1":
        io_data = f"W({address},{previous['io_in']})"
    elif f["$ior"] == "1":
        io_data = f"R({address})={f['io_out']}"
    for token, width, value in [
        ("   $iod", 10, io_data),
        ("$val", 4, ram[peek] if peek is not None else "????"),
        ("$OP", 18, f"{op}({a}, {b}, {f['carry']})"), ("$res", 18, f["res"]),
        ("$flag", 5, f["flag"]), ("$fr", 5, f["fr"]),
        ("$state", 26, state_name(f["state"])), ("$decoded", 83, decoded(f)),
    ]:
        diagram = diagram.replace(token.ljust(width), value.center(width))
    return diagram


def write_lines(path, lines):
    # Readers can open the previous or the next complete file at any time.
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write("\n".join(lines) + "\n")
            out.flush()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def advance(sim, history):
    sim.stdin.write("s")
    sim.stdin.flush()
    history.append(read_frame(sim, history[-1]))
    return history[-1][0]


def checkpoint(snapshot):
    if snapshot is None:  # Rewound past the first FETCH.
        SNAPSHOT.unlink(missing_ok=True)
    else:
        write_lines(SNAPSHOT, snapshot)


def cursor_target():
    cursor = Path("cu.cursor")
    if cursor.exists():
        row, col = map(int, cursor.read_text().split())
        lines = SOURCE.splitlines(keepends=True)
        if 1 <= row <= len(lines):
            line = lines[row - 1]
            pos = sum(map(len, lines[:row - 1])) + max(col - 1, len(line) - len(line.lstrip()))
            return next((f"{addr:04X}" for addr, (start, end, _) in BLOCKS.items()
                         if start <= pos < end), None)


def seek(sim, history, target):
    # Before the first checkpoint, run up to the first FETCH to establish the origin.
    frame = history[-1][0]
    for _ in range(10000):
        if frame["fetch"] is not None:
            break
        frame = advance(sim, history)
        if STATE_NAMES.get(frame["state"]) in ("HLT", "RESET"):
            return False
    if frame["fetch"] is None:
        return False
    checkpoint(frame["fetch"])
    if frame["state"] == target:
        return True
    for _ in range(10000):
        frame = advance(sim, history)
        if frame["state"] == target:
            return True
        if STATE_NAMES.get(frame["state"]) in ("FETCH", "RESET", "HLT"):
            break
    return False


def debug(screen, sim, history, message):
    # ponytail: keep visited cycles for exact rewind; page history to disk for long runs.
    index = len(history) - 1
    scroll = column = 0
    peek = entering = None
    traps = Path("cd.traps")
    continuous = traps.is_file()
    state_file = Path("cd.state")
    dump = Path("mem.dump")
    write_lines(dump, history[index][1])
    state_file.write_text(history[index][0]["pc"] + "\n")
    published_state = None
    screen.keypad(True)
    while True:
        frame, ram = history[index]
        if SESSION and published_state != frame["state"]:
            raw = frame["state"]
            line = BLOCKS.get(int(raw, 16), (0, 0, 0))[2] if re.fullmatch("[0-9A-F]{4}", raw) else 0
            write_lines(Path("cu.state"), (state_name(raw), str(line)))
            published_state = raw
        lookup = "????" if peek is None else f"{peek:03X}"
        status = f"step {index}  lookup {lookup}  continuous dump {'on' if continuous else 'off'}"
        if message:
            status = message + "  " + status
        if entering is not None:
            status += f"  /{entering:03X}  Enter to peek"
        previous = history[index - 1][0] if index > 0 else None
        lines = render(frame, ram, peek, previous).splitlines()
        height, width = screen.getmaxyx()
        rows = max(1, height - 2)
        scroll = min(scroll, max(0, len(lines) - rows))
        screen.erase()
        help_line = "← → cycle  p n instruction  s f breakpoint  /hex RAM  d dump  c continuous  q quit"
        max_column = max(0, max(map(len, lines)) - width + 1)
        column = min(column, max_column)
        if rows < len(lines):
            help_line += "  PgUp/PgDn scroll"
        if max_column:
            status += "  Home/End pan"
        visible = [line[column:] for line in lines[scroll:scroll + rows]]
        for y, line in enumerate(([help_line, status] + visible)[:height]):
            # Leave the bottom-right cell free (curses reports a scroll error there).
            screen.addnstr(y, 0, line, max(0, width - (y == height - 1)))
        screen.refresh()
        key = screen.getch()
        if key in (ord("q"), curses.ERR) or (SESSION and Path("restart.request").exists()):
            return
        message = ""
        if key == ord("/"):
            entering = 0
        elif entering is not None and 0 <= key < 128 and chr(key) in "0123456789abcdefABCDEF":
            entering = (entering * 16 + int(chr(key), 16)) & 0x3ff
        elif key in (10, 13, curses.KEY_ENTER) and entering is not None:
            peek, entering = entering, None
        elif key in (curses.KEY_LEFT, curses.KEY_RIGHT, ord("p"), ord("n"), ord("f"), ord("s"), ord("["), ord("]")):
            entering = None
            forward = key in (curses.KEY_RIGHT, ord("n"), ord("f"), ord("]"))
            state_step = key in (ord("["), ord("]"))
            limit = 10000 if state_step or key in (ord("p"), ord("n")) else 1
            breakpoints = None
            if key in (ord("f"), ord("s")):
                limit = 50000
                try:
                    breakpoints = set(traps.read_text().upper().splitlines())
                except FileNotFoundError:
                    breakpoints = set()
            for _ in range(limit):
                previous_fetch = history[index][0].get("fetch")
                if forward and index + 1 == len(history):
                    advance(sim, history)
                index = index + 1 if forward else max(index - 1, 0)
                current = history[index][0]
                if current.get("fetch") is not previous_fetch:
                    checkpoint(current["fetch"])
                state = STATE_NAMES.get(current["state"])
                if index == 0:
                    break
                if state_step:
                    if current["state"] != frame["state"]:
                        break
                elif state in ("RESET", "HLT") or (state == "DECODE" and (breakpoints is None or current["pc"] in breakpoints)):
                    break
            else:
                if state_step:
                    message = "State held for 10,000 clocks."
            prev = history[max(0, index - 1)][0]
            peek = None
            if prev["ma_oe"] == "1" and re.fullmatch("[0-9A-F]{4}", prev["adr"]):
                peek = int(prev["adr"], 16) & 0x3ff
        elif key == ord("c"):
            continuous = not continuous
        elif key in (curses.KEY_HOME, curses.KEY_END):
            column = 0 if key == curses.KEY_HOME else max_column
        elif key == curses.KEY_NPAGE:
            scroll += rows
        elif key == curses.KEY_PPAGE:
            scroll = max(0, scroll - rows)
        elif key != ord("d"):
            continue
        if continuous or (key == ord("d") and entering is None):
            write_lines(dump, history[index][1])
            state_file.write_text(history[index][0]["pc"] + "\n")


def main():
    target = cursor_target() if SESSION and os.environ.get("LABCPU_RESTART") else None
    message = ""
    while True:
        command = sys.argv[2:]
        if SESSION:
            reset = (HERE / "cd.init").read_text().splitlines()
            if "FETCH" in VALUES:
                command.append(f"+fetch={VALUES['FETCH']:04x}")
            if SNAPSHOT.is_file():
                if "FETCH" not in VALUES:
                    raise ValueError("Restoring a checkpoint requires l_p_state_FETCH in the control unit")
                reset[15] = f"{VALUES['FETCH']:04x}"
                command.append("+resume")
            Path("cd.init").write_text("\n".join(reset) + "\n")
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as sim:
            try:
                history = [read_frame(sim)]
                first = history[0][0]
                if "+resume" in command and first["fetch"] is None:
                    raise RuntimeError("The rebuilt control unit did not enter FETCH from cd.init")
                if first.get("fetch") is not None:
                    checkpoint(first["fetch"])
                if target and not seek(sim, history, target):
                    message = f"{state_name(target)} not reached; restored " + ("FETCH" if SNAPSHOT.exists() else "reset")
                    target = None
                    continue  # Discard speculative writes and restart the underlying vvp as well.
                curses.wrapper(debug, sim, history, message)
                return
            finally:
                sim.stdin.close()
                Path("cd.state").unlink(missing_ok=True)
                if SESSION:
                    Path("cu.state").unlink(missing_ok=True)


if __name__ == "__main__":
    main()
