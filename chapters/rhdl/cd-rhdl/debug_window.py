"""Shared tmux layout for the Didactic Computer debuggers."""

import argparse
import os
from pathlib import Path
import subprocess
import sys

from watch_mem import add_region_options


def readable_file(value):
    path = Path(value).resolve()
    if not path.is_file() or not os.access(path, os.R_OK):
        raise argparse.ArgumentTypeError(f"cannot read {value}")
    return path


def debug_args(description, default_control_unit=None):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("asm", type=readable_file, help="assembly source file")
    if default_control_unit is not None:
        parser.add_argument("--control-unit", type=readable_file, default=str(default_control_unit),
                            metavar="FILE", help="Verilog control unit (default: %(default)s)")
    add_region_options(parser)
    args = parser.parse_args()
    if not os.environ.get("TMUX"):
        parser.error("run inside tmux to open a debug window")
    return args


def open_window(args, cwd, simulator, control_watch=None):
    tools = Path(__file__).resolve().parent
    sim = subprocess.check_output(["tmux", "new-window", "-P", "-F", "#{pane_id}", "-c", cwd,
                                   "-n", f"debug {args.asm.name}", *simulator], text=True).strip()
    try:
        pane_env = []
        if control_watch:
            for var, value in (("XDG_STATE_HOME", cwd / "state"), ("XDG_CACHE_HOME", cwd / "cache"),
                               ("TMPDIR", cwd), ("XDG_RUNTIME_DIR", cwd), ("NVIM_LOG_FILE", cwd / "nvim.log"),
                               ("LABCPU_SESSION", cwd), ("PYTHONDONTWRITEBYTECODE", "1")):
                pane_env.extend(["-e", f"{var}={value}"])
        height = int(subprocess.check_output(["tmux", "display-message", "-p", "-t", sim, "#{pane_height}"]))
        asm = subprocess.check_output(["tmux", "split-window", "-hdP", "-F", "#{pane_id}", "-l", "40%",
                                       "-t", sim, "-c", cwd, *pane_env, tools / "watch_asm", args.asm], text=True).strip()
        if control_watch:
            subprocess.run(["tmux", "split-window", "-vd", "-l", "50%", "-t", asm, "-c", cwd,
                            *pane_env, "-e", f"LABCPU_PANE={sim}",
                            "-e", f"LABCPU_WATCH={control_watch}", "nvim", "-c",
                            "lua dofile(vim.env.LABCPU_WATCH)", "--", args.control_unit], check=True)
        memory = [sys.executable, tools / "watch_mem.py", "--focus", f"{args.focus.start:X}-{args.focus[-1]:X}"]
        for name in ("stack", "data"):
            region = getattr(args, f"{name}_region")
            memory.extend([f"--{name}-region", f"{region[0]:X}-{region[-1]:X}",
                           f"--{name}-color", getattr(args, f"{name}_color")])
        subprocess.run(["tmux", "split-window", "-vd", "-l", str(height * 28 // 100 + 7),
                        "-t", sim, "-c", cwd, *pane_env, *memory], check=True)
    except (ValueError, OSError, subprocess.CalledProcessError):
        subprocess.run(["tmux", "kill-window", "-t", sim])
        raise
