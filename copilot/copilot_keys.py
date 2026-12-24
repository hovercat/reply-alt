#!/usr/bin/env python3
"""Own keys for GitHub Copilot CLI. Its keys can't be changed, so this sits between the terminal and Copilot.

  copilot_keys.py install FOLDER...   add the keys of a mod (a folder with a mod.json) and set up the status line
  copilot_keys.py statusline          what Copilot runs to draw its status line
  copilot ...                         (installed under this name) Copilot itself, with the keys

mod.json: {"name": "alt-c", "keys": {"c": ["copy.py"]}, "status": "status.py"}. A key is Alt+letter and starts a program,
which gets COPILOT_ALT, a folder with status.json (the open chat) and args; what it writes to `message` there is shown
for a few seconds. `status` is optional: a Python file with text(status), shown all the time.
The same file is in every repo that has keys for Copilot; ~/uliuli/copilot/ has the original.
"""

import fcntl
import importlib.util
import json
import os
import pathlib
import pty
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import termios
import time
import tty

ME = pathlib.Path(__file__).resolve()
HOME = pathlib.Path.home()
MODS = HOME / ".config/copilot-alt/mods"
COMMAND = HOME / ".local/bin/copilot"
SUBCOMMANDS = {"init", "plugin", "mcp", "skill", "instruction", "login", "logout", "update", "help", "version", "completion", "config"}
NOT_A_CHAT = {"-p", "--prompt", "-h", "--help", "-v", "--version", "--acp", "--server", "--headless"}
SHOWN_SECONDS = 8


def mods():
    """(folder, mod.json) of every installed mod."""
    return [(file.parent.resolve(), json.loads(file.read_text())) for file in sorted(MODS.glob("*/mod.json"))]


def real_copilot():
    folders = os.environ.get("PATH", "").split(os.pathsep) + [str(HOME / ".local/share/pnpm/bin")]
    places = [os.environ.get("COPILOT_REAL"), COMMAND.with_name("copilot-real"), *(pathlib.Path(f, "copilot") for f in folders if f)]
    for place in places:
        if place and os.access(place, os.X_OK) and pathlib.Path(place).resolve().name != ME.name:
            return str(place)
    sys.exit("Copilot itself is not installed. See https://github.com/github/copilot-cli")


# --- the keys

def is_chat(args):
    return sys.stdin.isatty() and sys.stdout.isatty() and not (args and args[0] in SUBCOMMANDS) and \
        not any(a.split("=")[0] in NOT_A_CHAT for a in args)


def keys():
    """What the terminal sends for Alt+letter -> the program to start."""
    found = {}
    for folder, mod in mods():
        for key, (program, *args) in mod.get("keys", {}).items():
            # Escape and the letter, or the newer "kitty" way.
            for code in (f"\x1b{key}", f"\x1b[{ord(key)};3u"):
                found[code.encode()] = [str(folder / program), *args]
    return found


def same_size(terminal):
    fcntl.ioctl(terminal, termios.TIOCSWINSZ, fcntl.ioctl(0, termios.TIOCGWINSZ, b"\0" * 8))


def write_all(fd, data):
    while data:
        data = data[os.write(fd, data):]


def talk(terminal, environment):
    """Passes keys and output on, until Copilot ends."""
    programs, running = keys(), None
    while True:
        ready, _, _ = select.select([0, terminal], [], [])
        if terminal in ready:
            try:
                output = os.read(terminal, 65536)
            except OSError:  # Linux says so when the other side closed
                return
            if not output:
                return
            write_all(1, output)
        if 0 in ready:
            typed = os.read(0, 65536)
            if not typed:
                return
            if typed not in programs:
                write_all(terminal, typed)
            elif not running or running.poll() is not None:  # one at a time
                running = subprocess.Popen(programs[typed], env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                           stderr=subprocess.DEVNULL, start_new_session=True)


def run(args):
    real = real_copilot()
    if not is_chat(args):
        os.execv(real, [real, *args])
    shared = tempfile.mkdtemp(prefix="copilot-alt-", dir=os.environ.get("XDG_RUNTIME_DIR"))
    environment = {**os.environ, "COPILOT_ALT": shared, "COPILOT_REAL": real}
    pathlib.Path(shared, "args").write_text("\0".join(args))
    child, terminal = pty.fork()
    if child == 0:
        os.execve(real, [real, *args], environment)
    before = termios.tcgetattr(0)
    try:
        same_size(terminal)
        signal.signal(signal.SIGWINCH, lambda *_: same_size(terminal))
        for stop in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(stop, lambda number, _: os.kill(child, number))
        tty.setraw(0)
        talk(terminal, environment)
    finally:
        try:
            termios.tcsetattr(0, termios.TCSAFLUSH, before)
        except termios.error:  # the terminal itself is gone
            pass
        os.close(terminal)
        _, status = os.waitpid(child, 0)
        shutil.rmtree(shared, ignore_errors=True)
    sys.exit(os.waitstatus_to_exitcode(status) if os.WIFEXITED(status) else 1)


# --- the status line

def statusline():
    status = json.load(sys.stdin)
    parts = []
    if shared := os.environ.get("COPILOT_ALT"):
        shared = pathlib.Path(shared)
        fresh = shared / "status.new"
        fresh.write_text(json.dumps(status))
        fresh.replace(shared / "status.json")
        message = shared / "message"
        if message.exists() and time.time() - message.stat().st_mtime < SHOWN_SECONDS:
            parts.append(message.read_text())
    for folder, mod in mods():
        if mod.get("status"):
            spec = importlib.util.spec_from_file_location(mod["name"].replace("-", "_"), folder / mod["status"])
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            parts.append(module.text(status))
    print(" · ".join(p for p in parts if p))


# --- installing

def link(at, to):
    if at.is_symlink() and (at != COMMAND or at.resolve().name == ME.name):
        at.unlink()
    elif at.is_symlink() or at.exists():
        if at != COMMAND:
            sys.exit(f"{at} is in the way")
        at.rename(at.with_name("copilot-real"))
        print(f"moved your Copilot to {at.with_name('copilot-real')}")
    at.parent.mkdir(parents=True, exist_ok=True)
    at.symlink_to(to)


def install(folders):
    for folder in map(pathlib.Path, folders):
        name = json.loads((folder / "mod.json").read_text())["name"]
        link(MODS / name, folder.resolve())
        print(f"installed the keys of {name}")
    link(COMMAND, ME)
    if str(COMMAND.parent) not in os.environ["PATH"].split(os.pathsep):
        print(f"put {COMMAND.parent} at the front of your PATH, so that `copilot` starts with the keys")
    file = pathlib.Path(os.environ.get("COPILOT_HOME") or HOME / ".copilot") / "settings.json"
    settings = json.loads(file.read_text()) if file.exists() else {}
    line = {"type": "command", "command": f"{sys.executable} {ME} statusline", "refreshInterval": 2}
    if "statusLine" in settings and "copilot_keys.py" not in settings["statusLine"].get("command", ""):
        print("you have your own status line, so it stays: the keys can't show messages, and they need it to know the open chat")
    elif settings.get("statusLine") != line:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps({**settings, "statusLine": line}, indent=2) + "\n")
    print(f"real Copilot: {real_copilot()}")


if __name__ == "__main__":
    if pathlib.Path(sys.argv[0]).name == ME.name and sys.argv[1:2] == ["install"]:
        install(sys.argv[2:] or [ME.parent])
    elif pathlib.Path(sys.argv[0]).name == ME.name and sys.argv[1:2] == ["statusline"]:
        statusline()
    else:
        run(sys.argv[1:])
