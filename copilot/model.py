#!/usr/bin/env python3
"""Alt+M in Copilot: the next model reads. Also shows the current one in the status line. Same file as Alt+M in Claude."""
import json
import os
import pathlib

MINDS = json.loads((pathlib.Path(__file__).resolve().parent.parent / "minds.json").read_text())
CHOSEN = pathlib.Path.home() / ".config/human-reader/model"


def current():
    name = CHOSEN.read_text().strip() if CHOSEN.exists() else ""
    return name if name in MINDS else next(iter(MINDS))


def text(status):
    return f"reader: {MINDS[current()]}"


if __name__ == "__main__":
    names = list(MINDS)
    name = names[(names.index(current()) + 1) % len(names)]
    CHOSEN.parent.mkdir(parents=True, exist_ok=True)
    CHOSEN.write_text(name + "\n")
    pathlib.Path(os.environ["COPILOT_ALT"], "message").write_text(f"Reader now uses {MINDS[name]}")
