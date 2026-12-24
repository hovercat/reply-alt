#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx>=0.27", "wordfreq>=3.1", "github-copilot-sdk>=1.0.35", "markdown-it-py>=3"]
# ///
"""Go through all Claude Code and Copilot chats of a project like someone who lived them, forget most of it, print what sticks.

Use the result as raw material for a README: write from what is worth remembering, not from a feature list.
A moment sticks if it was striking (judged by the model chosen with Alt+M), recent, or said by the person themselves (own words
are remembered better). The forgetting curve is a power law with a made-up exponent, not fitted to data.
Only the visible chat text is sent to that model: no tool output, no pasted text, email addresses removed.
"""

import argparse
import asyncio
import json
import pathlib
import re

import chat as chats
import reader

STRIKING = [
    "Forgotten at once: routine, status, housekeeping",
    "Fades within the day",
    "Vaguely remembered: the gist, not the words",
    "Remembered for days: a surprise, an annoyance, a clear win, a good example",
    "Told to friends later",
]
FORGETTING, OWN_WORDS, BATCH = 0.15, 1.3, 15


def sessions(folder):
    """All chats that were held in this folder."""
    name = re.sub(r"[^A-Za-z0-9]", "-", str(folder.resolve()))
    copilot = [f.with_name("events.jsonl") for f in chats.COPILOT.glob("*/workspace.yaml") if f"\ncwd: {folder.resolve()}\n" in "\n" + f.read_text()]
    return [*(pathlib.Path.home() / ".claude/projects" / name).glob("*.jsonl"), *(f for f in copilot if f.exists())]


def as_claude(row):
    """A Copilot event in the shape of a Claude Code one."""
    kind = {"user.message": "user", "assistant.message": "assistant"}.get(row.get("type"))
    if not kind or row.get("agentId") or row["data"].get("parentToolCallId") or row["data"].get("source", "user") != "user":
        return {}
    return {"type": kind, "uuid": row["id"], "timestamp": row["timestamp"], "message": {"content": row["data"].get("content") or ""}}


def moments(transcripts):
    """Visible paragraphs of the chats as (speaker, text), oldest first. A fork repeats its parent: that counts once."""
    rows, seen = {}, set()
    for transcript in transcripts:
        for line in transcript.read_text().splitlines():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:  # a chat in use: the last line may be half written
                continue
            if transcript.name == "events.jsonl":
                row = as_claude(row)
            if row.get("attachment", {}).get("type") == "queued_command" and (row["attachment"].get("origin") or {}).get("kind") == "human":
                row = {**row, "type": "user", "message": {"content": row["attachment"]["prompt"]}}  # sent while Claude was working
            if row.get("type") in ("user", "assistant") and not (row.get("isMeta") or row.get("isSidechain") or row.get("isCompactSummary")):
                rows.setdefault(row.get("uuid"), row)
    for row in sorted(rows.values(), key=lambda row: row["timestamp"]):
        content = row["message"]["content"]
        for text in [content] if isinstance(content, str) else [b["text"] for b in content if b.get("type") == "text"]:
            text = re.sub(r"<([\w-]+)[^>]*>.*?</\1>", "", text, flags=re.S)  # reminders, command records
            text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[email]", text)
            for paragraph in re.split(r"\n\s*\n", text):
                if len(paragraph.strip()) > 3 and (row["type"], paragraph) not in seen:
                    seen.add((row["type"], paragraph))
                    yield row["type"], paragraph.strip()[:600]


async def judge(mind, about, batch, gate):
    questions = {}
    for i in range(len(batch)):
        questions[f"striking{i}"] = {"type": "score", "criteria": STRIKING,
            "instructions": f"A person had this chat. How well do they still remember moment {i} a few days later?"}
        questions[f"about{i}"] = {"type": "noul", "instructions": f"Is moment {i} about this: {about}?"}
    state = {"moments": {str(i): {"speaker": who, "text": text} for i, (who, text) in enumerate(batch)}}
    async with gate:
        a = await mind.ask(state, questions)
    return [(a[f"striking{i}"], a[f"about{i}"]) for i in range(len(batch))]


async def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("transcripts", type=pathlib.Path, nargs="*", help="session files. Default: all chats held in --folder")
    ap.add_argument("--folder", type=pathlib.Path, default=pathlib.Path.cwd(), help="the project, default: here")
    ap.add_argument("--about", required=True, help="what the README is about, in one sentence")
    ap.add_argument("--keep", type=int, default=15)
    ap.add_argument("--model", choices=reader.MINDS, default=reader.chosen_mind())
    args = ap.parse_args()

    transcripts = args.transcripts or sessions(args.folder)
    chat = list(moments(transcripts))
    if not chat:
        ap.error(f"no chats found for {args.folder.resolve()}")
    batches = [chat[i:i + BATCH] for i in range(0, len(chat), BATCH)]
    gate = asyncio.Semaphore(6)
    async with reader.Mind(args.model) as mind:
        judged = await asyncio.gather(*(judge(mind, args.about, b, gate) for b in batches))

    memories = []
    for age, ((who, text), (striking, about)) in enumerate(reversed(list(zip(chat, sum(judged, []))))):
        if about > 0.5:
            strength = striking * (1 + age) ** -FORGETTING * (OWN_WORDS if who == "user" else 1)
            memories.append((strength, -age, who, text))
    kept = sorted(sorted(memories, reverse=True)[:args.keep], key=lambda m: m[1])
    print(f"{len(transcripts)} chats, {len(chat)} moments, {len(memories)} on topic, {len(kept)} remembered (oldest first)\n")
    for strength, _, who, text in kept:
        print(f"[{strength:.1f}] {'me' if who == 'user' else 'claude'}: {text}\n")


if __name__ == "__main__":
    asyncio.run(main())
