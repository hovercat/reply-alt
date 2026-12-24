"""What was said before a reply: taken from the Claude Code session file, so nobody has to pass it along."""

import json
import os
import pathlib
import re

SESSIONS = pathlib.Path.home() / ".claude/projects"


def shorten(text, start, end):
    """Keeps the beginning and the end: questions to the reader are mostly at the end."""
    return text if len(text) <= start + end else text[:start] + " […] " + text[-end:]


def written(content):
    """Only the text a person typed or read. Pasted things can be long or private, so they stay out."""
    if not isinstance(content, str):
        content = "\n".join(b["text"] for b in content or [] if b.get("type") == "text")
    content = re.sub(r"<system-reminder>.*?</system-reminder>", "", content, flags=re.S)
    return re.sub(r"<pasted_content.*?</pasted_content[^>]*>", "[pasted text]", content, flags=re.S).strip()


def exchanges(session):
    """Every turn of a session: what the assistant had said, what the reader wrote, and the reply (None while in work)."""
    turns, said = [], ""
    for line in session.read_text().splitlines():
        try:
            record = json.loads(line)
        except json.JSONDecodeError:  # the last line may be half written
            continue
        message, extra = record.get("message") or {}, record.get("attachment") or {}
        wrote = None
        if record.get("isSidechain"):
            continue
        if record["type"] == "user" and (record.get("origin") or {}).get("kind") == "human":
            wrote = written(message.get("content"))
        elif extra.get("type") == "queued_command" and (extra.get("origin") or {}).get("kind") == "human":
            wrote = written(extra.get("prompt"))
        if wrote:
            if turns and turns[-1]["reply"] is None:  # a second message while the first is in work
                turns[-1]["reader_wrote"] += "\n" + wrote
            else:
                turns.append({"assistant_had_said": said, "reader_wrote": wrote, "reply": None})
        elif record["type"] == "assistant" and message.get("stop_reason") == "end_turn" and written(message.get("content")):
            said = written(message["content"])
            if turns:
                turns[-1]["reply"] = said
    return turns


def before_reply():
    """The exchange this session is answering right now, or None outside of Claude Code."""
    found = list(SESSIONS.glob(f"*/{os.environ.get('CLAUDE_CODE_SESSION_ID') or '-'}.jsonl"))
    turns = exchanges(found[0]) if found else []
    return short(turns[-1]) if turns else None


def short(turn):
    return {"assistant_had_said": shorten(turn["assistant_had_said"], 500, 900), "reader_wrote": shorten(turn["reader_wrote"], 800, 400)}
