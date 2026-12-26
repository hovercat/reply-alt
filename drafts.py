#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["wordfreq>=3.1"]
# ///
"""What changed from draft to draft of a chat reply, up to the version that was sent. Prints the newest page.

reader.py keeps every checked draft. The sent version comes from the session file, so it is only there once the reply is.
In Claude Code, hooks/register.ts runs `drafts.py --sent SESSION` after every reply, which adds it.
"""

import argparse
import difflib
import json
import pathlib
import random
import re
import textwrap
import time
from dataclasses import replace
from itertools import groupby

import chat
from eyes import eye_stops, eye_trouble, flow, split_bits

FOLDER = pathlib.Path.home() / "aiprojects/readme-human-reader"
REPLIES = FOLDER / "replies"  # one page per reply
DRAFTS = FOLDER / "drafts.jsonl"  # what the pages are made of


def keep(written, text, score, notes, session, turn):
    """Remember a draft, its notes and which message of which session it answers. Returns the page of that reply."""
    draft = {"session": str(session or ""), "turn": turn, "written": written, "score": score, "notes": notes, "text": text}
    FOLDER.mkdir(parents=True, exist_ok=True)
    with DRAFTS.open("a") as file:
        file.write(json.dumps(draft, ensure_ascii=False) + "\n")
    if not session:  # nobody knows which drafts belong together
        return write_page([draft], None)
    return write_pages(session)[-1]


def sentences(text):
    return [s for line in text.strip().splitlines() for s in re.split(r"(?<=[.!?]) +", line) if s.strip()]


def changes(old, new):
    lines = list(difflib.unified_diff(sentences(old), sentences(new), lineterm="", n=1))[2:]
    shown = "\n".join("" if line.startswith("@@") else line for line in lines).strip("\n")
    return f"````diff\n{shown}\n````" if lines else "Nothing changed."


def sent_version(turn, draft):
    """A turn can have several replies, for example when a background task ends. Take the one that is most like the draft."""
    alike = lambda reply: difflib.SequenceMatcher(None, sentences(draft), sentences(reply)).ratio()
    return max(turn["replies"], key=alike, default=None)


def eye_view(text):
    """Where the eyes stop, sentence by sentence, and how light the text feels."""
    lines, feelings = [], []
    for bit in split_bits(text):
        if bit.kind == "code":
            continue
        glide = flow(bit)[0]
        if bit.kind != "heading":
            feelings.append(glide)
        without_links = replace(bit, text=re.sub(r"\]\([^)]*\)", "]", bit.text))
        # The same sentence always gets the same eyes, so only real changes differ between drafts.
        stops = eye_stops(without_links, False, random.Random(bit.text))
        words = " ".join(word if ms else "·" for word, ms in stops)
        lines += textwrap.wrap(words, 90, initial_indent=f"{glide:+.1f}  ", subsequent_indent=" " * 6)
        lines += [f"      ^ {trouble}" for trouble in eye_trouble(bit)]
    glides, heavy = sum(f > 0.2 for f in feelings), sum(f < 0 for f in feelings)
    return f"""The eyes glide through {glides} of {len(feelings)} lines, {heavy} feel heavy. A · is a word they jump over. The number goes from -1 (stuck) to +1 (glides).

````text
{chr(10).join(lines)}
````"""


def page(drafts, turn):
    names = [f"Draft {i} ({d['score']:.0%})" for i, d in enumerate(drafts, 1)]
    texts = [d["text"] for d in drafts]
    notes = [d["notes"] for d in drafts]
    sent = sent_version(turn, texts[-1]) if turn else None
    if sent:
        same = [name for name, text in zip(names, texts) if sentences(text) == sentences(sent)]
        names.append(f"Sent (same as {same[-1]})" if same else "Sent (not checked in this form)")
        texts.append(sent)
        notes.append("")
    out = [f"# {' → '.join(names)}"]
    if turn:
        out.append(f"You wrote: *{' '.join(turn['reader_wrote'].split())[:300]}*")
        if not sent:
            out.append("Not sent yet when this page was written. Claude Code adds the sent reply when it is out. In Copilot, run `drafts.py`.")
    for i, (name, text, note) in enumerate(zip(names, texts, notes)):
        out += ["---", f"## {name}", text.strip()]
        if i:
            out += [f"### What changed since draft {i}", "Lines with - were taken out, lines with + are new.", changes(texts[i - 1], text)]
        out += ["### Where the eyes go", eye_view(text)]
        if note:
            out += [f"### Notes on draft {i + 1}", note]
    return "\n\n".join(out) + "\n"


def write_page(drafts, turn):
    """Named after the first draft, so later drafts land in the same file."""
    REPLIES.mkdir(parents=True, exist_ok=True)
    target = REPLIES / f"{drafts[0]['written']}.md"
    target.write_text(page(drafts, turn))
    return target


def write_pages(session=None):
    """Update the page of every reply. Returns them, newest last. session: only the replies of this one."""
    kept = [json.loads(line) for line in DRAFTS.read_text().splitlines()] if DRAFTS.exists() else []
    of_replies = sorted((d for d in kept if d["session"]), key=lambda d: (d["session"], d["turn"]))
    pages = []
    for file, of_session in groupby(of_replies, key=lambda d: d["session"]):
        path = pathlib.Path(file)
        if (session and path != session) or not path.exists():  # Claude Code deletes old sessions, their pages stay
            continue
        turns = chat.exchanges(path)
        for number, drafts in groupby(of_session, key=lambda d: d["turn"]):
            pages.append(write_page(list(drafts), turns[number] if number < len(turns) else None))
    return sorted(pages)


def add_sent(session, seconds=5):
    """Called right after a reply. The session file may get the reply a moment later, so wait for it."""
    drafted = [d["turn"] for line in DRAFTS.read_text().splitlines() if (d := json.loads(line))["session"] == str(session)] if DRAFTS.exists() else []
    if not drafted:
        return
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        turns = chat.exchanges(session)
        if max(drafted) < len(turns) and turns[max(drafted)]["reply"]:
            break
        time.sleep(0.2)
    write_pages(session)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sent", metavar="SESSION", help="only add the sent replies of this Claude Code session, print nothing")
    if sent := parser.parse_args().sent:
        for file in chat.SESSIONS.glob(f"*/{sent}.jsonl"):
            add_sent(file)
        raise SystemExit
    pages = write_pages()
    print(f"{pages[-1].read_text()}\n{pages[-1]}" if pages else f"No drafts in {REPLIES} yet")
