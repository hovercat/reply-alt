#!/usr/bin/env python3
"""What changed from draft to draft of a chat reply, up to the version that was sent. Prints the newest page.

reader.py notes every checked draft. The sent version comes from the session file, so it is only there once the reply is.
"""

import difflib
import json
import pathlib
import re
from itertools import groupby

import chat

REPLIES = pathlib.Path.home() / "aiprojects/readme-human-reader/replies"
NOTES = "drafts.jsonl"


def note(log, text, score, session, turn):
    """Remember a draft and which message of which session it answers."""
    with (log.parent / NOTES).open("a") as notes:
        notes.write(json.dumps({"session": str(session), "turn": turn, "log": log.name, "score": score, "text": text}, ensure_ascii=False) + "\n")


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


def page(drafts, turn):
    names = [f"Draft {i} ({d['score']:.0%})" for i, d in enumerate(drafts, 1)]
    texts = [d["text"] for d in drafts]
    sent = sent_version(turn, texts[-1]) if turn else None
    if sent:
        same = [name for name, text in zip(names, texts) if sentences(text) == sentences(sent)]
        names.append(f"Sent (same as {same[-1]})" if same else "Sent (not checked in this form)")
        texts.append(sent)
    wrote = " ".join(turn["reader_wrote"].split())[:300] if turn else "?"
    out = [f"# {' → '.join(names)}", f"You wrote: *{wrote}*", "Lines with - were taken out, lines with + are new."]
    if not sent:
        out.append("Not sent yet when this page was written. Run `drafts.py` to update it.")
    for i in range(1, len(texts)):
        out += [f"## {names[i - 1]} → {names[i]}", changes(texts[i - 1], texts[i])]
    out += ["## Notes on each draft", "\n".join(f"- [{name}]({d['log']})" for name, d in zip(names, drafts))]
    out += [f"## {names[-1]}, whole text", texts[-1].strip()]
    return "\n\n".join(out) + "\n"


def write_pages(folder=REPLIES, session=None):
    """One page per reply, named after its first draft. Returns them, newest last. session: only the replies of this one."""
    notes = [json.loads(line) for line in (folder / NOTES).read_text().splitlines()] if (folder / NOTES).exists() else []
    key = lambda n: (n["session"], n["turn"])
    pages = []
    for file, of_session in groupby(sorted(notes, key=key), key=lambda n: n["session"]):
        path = pathlib.Path(file)
        if (session and path != session) or not path.exists():  # Claude Code deletes old sessions, their pages stay
            continue
        turns = chat.exchanges(path)
        for number, drafts in groupby(of_session, key=lambda n: n["turn"]):
            drafts = list(drafts)
            target = folder / f"{drafts[0]['log'][:19]}_compare.md"
            target.write_text(page(drafts, turns[number] if number < len(turns) else None))
            pages.append(target)
    return sorted(pages)


if __name__ == "__main__":
    pages = write_pages()
    print(f"{pages[-1].read_text()}\n{pages[-1]}" if pages else f"No drafts in {REPLIES} yet")
