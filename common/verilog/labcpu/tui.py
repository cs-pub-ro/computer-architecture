"""Interactive terminal debugger for the LabCPU Icarus simulation (make tui)."""

import curses
from pathlib import Path
import re
import subprocess
import sys
import tempfile

CONTROL_UNIT = sys.argv[1]

HERE = Path(__file__).resolve().parent
TEMPLATE = (HERE / "cd.txt").read_text(encoding="utf-8")
STATES = {int(value, 16): name for name, value in re.findall(
    r"localparam l_p_state_(\w+)\s*=\s*16'h([0-9a-fA-F]+)",
    (HERE / CONTROL_UNIT).read_text(),
)}
REGS = "RA RB RC SP XA XB BA BB".split()
OPS = "ADC SBB1 SBB2 NOT AND OR XOR SHL SHR SAR".split()
FIELDS = [r.lower() for r in REGS] + (
    "t1 t2 adr pc ir bus state aio io_out io_in flag fr res opcode carry reg enables cop d mod rg rm".split()
)
ENABLES = "t1w$ t1o$ t2w$ t2o$ maw$ raw$ ma_oe rgo$ $rgw $rao $pcw pco$ irw$ $ri $fra fro$ $frb ao$ ioa$ iow$ $ior ioa_oe".split()


def read_frame(sim, ram=None):
    for line in sim.stdout:
        tag, _, data = line.strip().partition(" ")
        if tag == "RAM":
            ram = tuple(data.upper().split())
            if len(ram) != 1024:
                raise ValueError("incomplete RAM snapshot")
        elif tag == "FRAME" and ram is not None:
            frame = dict(zip(FIELDS, data.upper().split(), strict=True))
            frame.update(zip(ENABLES, frame.pop("enables"), strict=True))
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
    state = int(f["state"], 16)
    base = max(value for value in STATES if value <= state)
    state_name = STATES[base] + (f"+{state-base}" if state != base else "")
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
        ("$state", 26, state_name), ("$decoded", 83, decoded(f)),
    ]:
        diagram = diagram.replace(token.ljust(width), value.center(width))
    return diagram


def dump_ram(path, ram):
    # Publish a whole frame at once for watch_mem.py.
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write("\n".join(ram) + "\n")
            out.flush()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def debug(screen, sim):
    # ponytail: keep visited cycles for exact rewind; page history to disk for long runs.
    history = [read_frame(sim)]
    index = scroll = column = 0
    peek = entering = None
    continuous = False
    dump = Path("mem.dump")
    dump_ram(dump, history[0][1])
    screen.keypad(True)
    while True:
        frame, ram = history[index]
        lookup = "????" if peek is None else f"{peek:03X}"
        status = f"step {index}  lookup {lookup}  continuous dump {'on' if continuous else 'off'}"
        if entering is not None:
            status += f"  /{entering:03X}  Enter to peek"
        previous = history[index - 1][0] if index > 0 else None
        lines = render(frame, ram, peek, previous).splitlines()
        height, width = screen.getmaxyx()
        rows = max(1, height - 2)
        scroll = min(scroll, max(0, len(lines) - rows))
        screen.erase()
        help_line = "← → cycle  p n instruction  /hex RAM  d dump  c continuous  q quit"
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
        if key == ord("q"):
            return
        if key == ord("/"):
            entering = 0
        elif entering is not None and 0 <= key < 128 and chr(key) in "0123456789abcdefABCDEF":
            entering = (entering * 16 + int(chr(key), 16)) & 0x3ff
        elif key in (10, 13, curses.KEY_ENTER) and entering is not None:
            peek, entering = entering, None
        elif key in (curses.KEY_LEFT, curses.KEY_RIGHT, ord("p"), ord("n")):
            entering = None
            forward = key in (curses.KEY_RIGHT, ord("n"))
            for _ in range(10000 if key in (ord("p"), ord("n")) else 1):
                if forward and index + 1 == len(history):
                    sim.stdin.write("s")
                    sim.stdin.flush()
                    history.append(read_frame(sim, history[-1][1]))
                index = index + 1 if forward else max(index - 1, 0)
                if index == 0 or history[index][0]["state"] in ("0020", "0000"):
                    break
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
            dump_ram(dump, history[index][1])


if __name__ == "__main__":
    with subprocess.Popen(sys.argv[2:], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True) as sim:
        try:
            curses.wrapper(debug, sim)
        finally:
            sim.stdin.close()
