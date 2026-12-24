#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx>=0.27", "wordfreq>=3.1", "github-copilot-sdk>=1.0", "markdown-it-py>=3"]
# ///
"""Talk with the simulated readers about a README.

  talk.py FILE titles                       invent titles, let every reader judge them cold
  talk.py FILE titles "A title" "Another"   judge these as well
  talk.py FILE comment "the table confuses" readers agree or push back, and remember the comment

Comments are kept in FILE.comments.jsonl and taken into account by later titles and replies.
"""

import argparse
import asyncio
import json
import os
import pathlib
import re
import statistics
import tempfile

import httpx

from reader import READERS, Mind, split_bits


async def write(system, payload, model):
    from copilot import CopilotClient

    os.environ.pop("COPILOT_CLI_PATH", None)  # see copilot_mind.py
    client = CopilotClient(working_directory=tempfile.mkdtemp())
    await client.start()
    try:
        session = await client.create_session(model=model, available_tools=[],
                                              system_message={"mode": "replace", "content": system})
        reply = await session.send_and_wait(json.dumps(payload, ensure_ascii=False), timeout=45)
        return reply.data.content if reply else ""
    finally:
        await client.stop()


async def titles(mind, text, comments, own, voice):
    current = re.search(r"^# (.+)", text, re.M).group(1)
    answer = await write(
        "Invent 12 titles for this README, each at most 9 words, format `name: what you get`, keeping the product name. "
        "Vary them: the moment of annoyance, the result, the key press, plain description. Concrete words, no hype, nothing the README "
        "doesn't back up. Respect the author's comments. Reply with a JSON list of strings only.",
        {"readme": text, "author_comments": comments}, voice)
    invented = json.loads(re.search(r"\[.*\]", answer, re.S).group(0))
    candidates = list(dict.fromkeys([current, *own, *invented]))

    async def cold(reader):
        """The reader sees one title in a list of repositories and nothing else."""
        async def one(title):
            return await mind.ask({"reader": READERS[reader], "sees_only_this_title": title}, {
                "get": {"type": "noul", "instructions": "Can this reader tell what the tool does for them, from the title alone?"},
                "open": {"type": "noul", "instructions": "Does this reader open it to read more?"},
            })
        return await asyncio.gather(*(one(t) for t in candidates))

    async def true(title):
        a = await mind.ask({"readme": text, "title": title},
                           {"true": {"type": "noul", "instructions": "Is everything the title promises backed up by the README?"}})
        return a["true"]

    by_reader = await asyncio.gather(*(cold(r) for r in READERS))
    honest = await asyncio.gather(*(true(t) for t in candidates))
    rows = []
    for i, title in enumerate(candidates):
        get = statistics.mean(r[i]["get"] for r in by_reader)
        opens = [r[i]["open"] for r in by_reader]
        rows.append((statistics.mean(opens) * get * honest[i], title, statistics.mean(opens), get, honest[i], opens))
    print(f"{'score':>5} {'open':>5} {'get':>5} {'true':>5}  " + " ".join(f"{r[:8]:>8}" for r in READERS))
    for score, title, opens, get, truth, each in sorted(rows, reverse=True):
        print(f"{score:5.2f} {opens:5.2f} {get:5.2f} {truth:5.2f}  " + " ".join(f"{o:8.2f}" for o in each)
              + f"  {title}{'   <- current' if title == current else ''}")


async def comment(mind, text, comments, said, voice, store):
    lines = {f"L{b.line}": b.text[:200] for b in split_bits(text)}

    async def check(reader):
        a = await mind.ask({"reader": READERS[reader], "readme": text, "author_says": said}, {
            "agrees": {"type": "noul", "instructions": "Reading the README, does this reader feel the same as `author_says`?"},
            "line": {"type": "choice", "criteria": {**lines, "none": "No single line"},
                     "instructions": "Which line of the README is `author_says` about?"},
        })
        return {"reader": reader, "agrees": round(a["agrees"], 2), "line": a["line"]}

    votes = await asyncio.gather(*(check(r) for r in READERS))
    for v in votes:
        print(f"{v['reader']:11} agrees {v['agrees']:.0%}, thinks of {v['line']}: {lines.get(v['line'], '')[:60]}")
    print("\n" + await write(
        "You are the group of test readers of this README and the author talks to you. Answer the author directly in at most 5 short, "
        "plain sentences. Say who among you agrees and who doesn't, going by the votes (above 0.5 is agreement). Push back honestly "
        "when the votes or the text say otherwise. End with one concrete change to a line, or say that nothing should change. "
        "Never invent facts about the product.",
        {"readme": text, "readers": READERS, "votes": votes, "earlier_comments": comments, "author_says": said}, voice))
    with open(store, "a") as f:
        f.write(json.dumps({"comment": said, "votes": votes}, ensure_ascii=False) + "\n")


async def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", type=pathlib.Path)
    ap.add_argument("about", choices=["titles", "comment"])
    ap.add_argument("words", nargs="*")
    ap.add_argument("--voice", default="gpt-6-luna")
    args = ap.parse_args()
    if args.about == "comment" and not args.words:
        ap.error("say something")

    text = args.file.read_text()
    store = args.file.with_name(args.file.name + ".comments.jsonl")
    comments = [json.loads(line)["comment"] for line in store.read_text().splitlines()] if store.exists() else []
    headers = {"Authorization": f"Bearer {os.environ['TYPESAFE_API_KEY']}"}
    async with httpx.AsyncClient(base_url="https://api.typesafe.ai", headers=headers, timeout=60) as client:
        mind = Mind(client, "jev-latest")
        if args.about == "titles":
            await titles(mind, text, comments, args.words, args.voice)
        else:
            await comment(mind, text, comments, " ".join(args.words), args.voice, store)


if __name__ == "__main__":
    asyncio.run(main())
