#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx>=0.27"]
# ///
"""Go through a Claude Code chat like someone who lived it, forget most of it, print what sticks.

Use the result as raw material for a README: write from what is worth remembering, not from a feature list.
A moment sticks if it was striking (judged by Jev), recent, or said by the person themselves (own words
are remembered better). The forgetting curve is a power law with a made-up exponent, not fitted to data.
Only the visible chat text is sent to Jev: no tool output, email addresses removed. Needs TYPESAFE_API_KEY.
"""

import argparse
import asyncio
import json
import os
import pathlib
import re

import httpx

STRIKING = [
    "Forgotten at once: routine, status, housekeeping",
    "Fades within the day",
    "Vaguely remembered: the gist, not the words",
    "Remembered for days: a surprise, an annoyance, a clear win, a good example",
    "Told to friends later",
]
FORGETTING, OWN_WORDS, BATCH = 0.15, 1.3, 15


def moments(transcript):
    """Visible paragraphs of the chat as (speaker, text), oldest first."""
    for line in transcript.read_text().splitlines():
        row = json.loads(line)
        if row.get("type") not in ("user", "assistant") or row.get("isMeta") or row.get("isSidechain"):
            continue
        content = row["message"]["content"]
        texts = [content] if isinstance(content, str) else [b["text"] for b in content if b.get("type") == "text"]
        for text in texts:
            text = re.sub(r"<([\w-]+)[^>]*>.*?</\1>", "", text, flags=re.S)  # reminders, command records
            text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[email]", text)
            for paragraph in re.split(r"\n\s*\n", text):
                if len(paragraph.strip()) > 3:
                    yield row["type"], paragraph.strip()[:600]


async def judge(client, about, batch, gate):
    questions = {}
    for i in range(len(batch)):
        questions[f"striking{i}"] = {"type": "score", "criteria": STRIKING,
            "instructions": f"A person had this chat. How well do they still remember moment {i} a few days later?"}
        questions[f"about{i}"] = {"type": "noul", "instructions": f"Is moment {i} about this: {about}?"}
    state = {"moments": {str(i): {"speaker": who, "text": text} for i, (who, text) in enumerate(batch)}}
    async with gate:
        r = await client.post("/v1/systemone", json={"model": "jev-latest", "state": state, "questions": questions})
    r.raise_for_status()
    a = r.json()["answers"]
    return [(a[f"striking{i}"]["score"], a[f"about{i}"]["noul"]) for i in range(len(batch))]


async def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("transcript", type=pathlib.Path, help="~/.claude/projects/<project>/<session>.jsonl")
    ap.add_argument("--about", required=True, help="what the README is about, in one sentence")
    ap.add_argument("--keep", type=int, default=15)
    args = ap.parse_args()

    chat = list(moments(args.transcript))
    batches = [chat[i:i + BATCH] for i in range(0, len(chat), BATCH)]
    headers = {"Authorization": f"Bearer {os.environ['TYPESAFE_API_KEY']}"}
    gate = asyncio.Semaphore(6)
    async with httpx.AsyncClient(base_url="https://api.typesafe.ai", headers=headers, timeout=60) as client:
        judged = await asyncio.gather(*(judge(client, args.about, b, gate) for b in batches))

    memories = []
    for age, ((who, text), (striking, about)) in enumerate(reversed(list(zip(chat, sum(judged, []))))):
        if about > 0.5:
            strength = striking * (1 + age) ** -FORGETTING * (OWN_WORDS if who == "user" else 1)
            memories.append((strength, -age, who, text))
    kept = sorted(sorted(memories, reverse=True)[:args.keep], key=lambda m: m[1])
    print(f"{len(chat)} moments, {len(memories)} on topic, {len(kept)} remembered (oldest first)\n")
    for strength, _, who, text in kept:
        print(f"[{strength:.1f}] {'me' if who == 'user' else 'claude'}: {text}\n")


if __name__ == "__main__":
    asyncio.run(main())
