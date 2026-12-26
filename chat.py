"""What was said before a reply: taken from the session file of Claude Code or Copilot, so nobody has to pass it along."""

import json
import os
import pathlib
import re

SESSIONS = pathlib.Path.home() / ".claude/projects"
COPILOT = pathlib.Path(os.environ.get("COPILOT_HOME") or pathlib.Path.home() / ".copilot") / "session-state"


def shorten(text, start, end):
    """Keeps the beginning and the end: questions to the reader are mostly at the end."""
    return text if len(text) <= start + end else text[:start] + " […] " + text[-end:]


def written(content):
    """Only the text a person typed or read. Pasted things can be long or private, so they stay out."""
    if not isinstance(content, str):
        content = "\n".join(b["text"] for b in content or [] if b.get("type") == "text")
    content = re.sub(r"<system-reminder>.*?</system-reminder>", "", content, flags=re.S)
    return re.sub(r"<pasted_content.*?</pasted_content[^>]*>", "[pasted text]", content, flags=re.S).strip()


def records(session):
    for line in session.read_text().splitlines():
        try:
            yield json.loads(line)
        except json.JSONDecodeError:  # the last line may be half written
            continue


def in_claude(session):
    """What was said, as (who, text). "assistant" is only the last message of a turn."""
    for record in records(session):
        message, extra = record.get("message") or {}, record.get("attachment") or {}
        wrote = None
        if record.get("isSidechain"):
            continue
        if record["type"] == "user" and (record.get("origin") or {}).get("kind") == "human":
            wrote = written(message.get("content"))
        elif extra.get("type") == "queued_command" and (extra.get("origin") or {}).get("kind") == "human":
            wrote = written(extra.get("prompt"))
        if wrote:
            yield "reader", wrote
        elif record["type"] == "assistant" and message.get("stop_reason") == "end_turn" and written(message.get("content")):
            yield "assistant", written(message["content"])


def in_copilot(session):
    for record in records(session):
        data = record.get("data", {})
        text = written(data.get("content"))
        if not text or record.get("agentId") or data.get("parentToolCallId"):
            continue
        if record["type"] == "user.message" and data.get("source", "user") == "user":
            yield "reader", text
        elif record["type"] == "assistant.message" and not data.get("toolRequests"):
            yield "assistant", text


def exchanges(session):
    """Every turn of a session: what the assistant had said, what the reader wrote, and the reply (None while in work).

    "replies" has all of them: a background task that ends later makes the assistant write again."""
    turns, said = [], ""
    for who, text in (in_copilot if session.name == "events.jsonl" else in_claude)(session):
        if who == "assistant":
            said = text
            if turns:
                turns[-1]["reply"] = said
                turns[-1]["replies"].append(said)
        elif turns and turns[-1]["reply"] is None:  # a second message while the first is in work
            turns[-1]["reader_wrote"] += "\n" + text
        else:
            turns.append({"assistant_had_said": said, "reader_wrote": text, "reply": None, "replies": []})
    return turns


def this_session():
    """The session file this program was started from, or None. Copilot first: it can be started from inside Claude."""
    if copilot := os.environ.get("COPILOT_AGENT_SESSION_ID"):
        return next(iter(COPILOT.glob(f"{copilot}/events.jsonl")), None)
    return next(iter(SESSIONS.glob(f"*/{os.environ.get('CLAUDE_CODE_SESSION_ID') or '-'}.jsonl")), None)


def before_reply():
    """The exchange this session is answering right now, or None outside of Claude Code and Copilot."""
    session = this_session()
    turns = exchanges(session) if session else []
    return short(turns[-1]) if turns else None


def short(turn):
    return {"assistant_had_said": shorten(turn["assistant_had_said"], 500, 900), "reader_wrote": shorten(turn["reader_wrote"], 800, 400)}
