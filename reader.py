#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx>=0.27", "wordfreq>=3.1", "github-copilot-sdk>=1.0"]
# ///
"""Read a Markdown text bit by bit like a human, and report where a reader gets bored, lost or leaves.

Eyes  - code: word by word, short common words get skipped, long rare ones take longer (after E-Z Reader).
Mind  - Jev: judges each bit from only what was read so far, never what comes next.
Mouth - a cheap Copilot model: says in words what went wrong at the weak spots.

The timing constants are plausible round numbers, not fitted to eye-tracking data.
Needs TYPESAFE_API_KEY, and a GitHub login with Copilot (skip that with --no-voice).
"""

import argparse
import asyncio
import json
import math
import os
import pathlib
import random
import re
import tempfile
from collections import Counter
from dataclasses import asdict, dataclass, field

import httpx
from wordfreq import zipf_frequency

READERS = {
    "newcomer": "Developer who followed a link and has never heard of this. Wants to know fast: what is it, is it for me?",
    "skimmer": "Developer with ADHD and ten open tabs. Curious, but gone the moment a line gives nothing.",
    "non-native": "Developer whose English is a second language. Knows technical words, stumbles over idioms and long sentences.",
}
INTEREST = [
    "wants to leave", "bored, eyes slide off", "neutral, keeps going out of habit",
    "curious, wants the next line", "hooked",
]
TROUBLE = {
    "none": "Reads fine, earns its place",
    "unknown_term": "Uses a word or name this reader doesn't know and that wasn't explained",
    "vague": "Sounds nice but says nothing concrete",
    "too_dense": "Too much packed into one bit",
    "repeats": "Says something the reader already knows from earlier",
    "irrelevant": "True, but this reader doesn't care",
    "too_early": "Matters, but the reader isn't ready for it yet",
}
SKIM_BELOW, LEAVE_BELOW, LOST_BELOW = 0.35, 0.08, 0.45
MEMORY = 8  # bits still in mind word for word; before that only headings stay


@dataclass
class Bit:
    line: int
    kind: str  # heading | text | list item | table row | code
    text: str
    reactions: dict = field(default_factory=dict)


def split_bits(markdown):
    """Headings, code blocks and single sentences, in reading order."""
    bits, code, code_line = [], None, 0
    for number, line in enumerate(markdown.splitlines(), 1):
        if line.lstrip().startswith("```"):
            if code is None:
                code, code_line = [], number
            else:
                bits.append(Bit(code_line, "code", "\n".join(code)))
                code = None
        elif code is not None:
            code.append(line)
        elif line.startswith("#"):
            bits.append(Bit(number, "heading", line.lstrip("# ")))
        elif line.strip() and not re.fullmatch(r"[\s|:-]+", line):
            start = line.lstrip()
            kind = "table row" if start[0] == "|" else "list item" if re.match(r"([-*]|\d+\.)\s", start) else "text"
            sentences = [start.rstrip()] if kind == "table row" else re.split(r"(?<=[.!?])\s+(?=[A-Z`*\"(])", line.strip())
            bits += [Bit(number, kind, sentence) for sentence in sentences]
    return bits


def move_eyes(bit, skimming, rng):
    """Jump from word to word. Returns (what the mind gets, milliseconds)."""
    seen, ms = [], 0
    for word in bit.text.split():
        bare = re.sub(r"\W", "", word)
        zipf = zipf_frequency(bare, "en") if bare else 7  # 7 = "the", 0 = never seen
        skip = 0.9 * math.exp(-0.22 * len(bare)) * zipf / 7
        if skimming and bit.kind not in ("heading", "code") and "**" not in word:
            skip = 1 - (1 - skip) * 0.45
        if rng.random() < skip:
            # Reading normally, a skipped short word is still caught from the corner of the eye.
            seen.append("…" if skimming else word)
            continue
        seen.append(word)
        ms += 170 + 15 * (7 - zipf) + 12 * max(0, len(bare) - 6)
    return re.sub(r"…( …)+", "…", " ".join(seen)), ms


class Mind:
    def __init__(self, client, model):
        self.client, self.model, self.tokens = client, model, 0

    async def judge(self, state):
        body = {
            "model": self.model,
            "state": state,
            "questions": {
                "clear": {"type": "noul", "instructions": "Does this reader understand `just_read`, given only `in_mind`?"},
                "interest": {"type": "score", "criteria": INTEREST,
                             "instructions": "How does this reader feel right after `just_read`? '…' marks words they skipped."},
                "trouble": {"type": "choice", "criteria": TROUBLE,
                            "instructions": "What is the main problem with `just_read` for this reader at this point?"},
            },
        }
        for attempt in range(4):
            r = await self.client.post("/v1/systemone", json=body)
            if r.status_code != 429 and r.status_code < 500:
                break
            await asyncio.sleep(2**attempt)
        r.raise_for_status()
        data = r.json()
        self.tokens += data["usage"]["input_tokens"] + data["usage"]["output_tokens"]
        a = data["answers"]
        return a["clear"]["noul"], a["interest"]["score"], a["trouble"]["choice"]


async def read(name, bits, mind, seed):
    """One reader, start to end. Energy falls with boredom, confusion and effort, and rises with interest."""
    rng = random.Random(f"{seed}/{name}")
    energy, seconds, left_at, memory = 0.65, 0.0, None, []
    for bit in bits:
        skimming = energy < SKIM_BELOW
        seen, ms = move_eyes(bit, skimming, rng)
        headings = [m for m in memory[:-MEMORY] if m.startswith("#")]
        clear, interest, trouble = await mind.judge({
            "reader": READERS[name],
            "in_mind": headings + memory[-MEMORY:],
            "just_read": {"kind": bit.kind, "text": seen},
        })
        looked_back = clear < LOST_BELOW and not skimming and bit.kind != "heading"
        if looked_back:
            ms *= 2
        energy += 0.25 * (interest / 4 - 0.45) - 0.08 * (1 - clear) - 0.004 * ms / 1000
        energy = min(1.0, max(0.0, energy))
        if left_at is None:
            seconds += ms / 1000
            if energy < LEAVE_BELOW:
                left_at = bit.line  # keeps reading, as if paid to, so later lines get judged too
                energy = SKIM_BELOW
        bit.reactions[name] = {
            "clear": clear, "interest": interest, "trouble": trouble,
            "skimmed": skimming, "looked_back": looked_back, "energy": round(energy, 2),
        }
        memory.append(("# " if bit.kind == "heading" else "") + seen)
    return {"reader": name, "left_at_line": left_at, "seconds": round(seconds)}


def mean(bit, key):
    return sum(r[key] for r in bit.reactions.values()) / len(bit.reactions)


def troubles(bit):
    """Problems at least half of the readers agree on."""
    votes = Counter(r["trouble"] for r in bit.reactions.values() if r["trouble"] != "none")
    return [t for t, n in votes.most_common() if n * 2 >= len(bit.reactions)]


def weakest(bits, limit):
    """Worst first. Headings are left out: alone they are too short to judge."""
    def badness(bit):
        bored = max(0, 2.2 - mean(bit, "interest")) / 2.2
        return bored + max(0, 0.6 - mean(bit, "clear")) + 0.1 * sum(r["looked_back"] for r in bit.reactions.values())
    return [b for b in sorted(bits, key=badness, reverse=True) if b.kind != "heading" and badness(b) > 0.05][:limit]


async def speak(text, weak, trips, model):
    from copilot import CopilotClient

    notes = [{"line": b.line, "text": b.text, "problems": troubles(b),
              "interest_0_to_4": round(mean(b, "interest"), 1), "clear_0_to_1": round(mean(b, "clear"), 2)} for b in weak]
    client = CopilotClient(working_directory=tempfile.mkdtemp())
    await client.start()
    try:
        session = await client.create_session(
            model=model, available_tools=[],
            system_message={"mode": "replace", "content":
                "You are a blunt, kind human test reader. For each weak spot write one line: `L<line>: ` what it felt "
                "like to read, then ` -> ` what to change (cut, move, explain, make concrete). Name the exact words that "
                "lose you. Never invent facts about the product. If a spot is actually fine, say `keep`. "
                "End with one line `Overall: `. Plain simple words, no praise padding."})
        reply = await session.send_and_wait(
            json.dumps({"full_text": text, "readers": trips, "weak_spots": notes}, ensure_ascii=False), timeout=45)
        return reply.data.content if reply else "(no answer)"
    finally:
        await client.stop()


async def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("file", type=pathlib.Path)
    ap.add_argument("--readers", nargs="+", choices=READERS, default=list(READERS))
    ap.add_argument("--weak", type=int, default=8, help="how many weak spots to report")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--model", default="jev-latest", help="Jev model (mind)")
    ap.add_argument("--voice", default="gpt-6-luna", help="Copilot model (mouth)")
    ap.add_argument("--no-voice", action="store_true", help="scores only, no Copilot")
    ap.add_argument("--json", type=pathlib.Path, help="also write every reaction to this file")
    args = ap.parse_args()

    text = args.file.read_text()
    bits = split_bits(text)
    headers = {"Authorization": f"Bearer {os.environ['TYPESAFE_API_KEY']}"}
    async with httpx.AsyncClient(base_url="https://api.typesafe.ai", headers=headers, timeout=60) as client:
        mind = Mind(client, args.model)
        trips = await asyncio.gather(*(read(name, bits, mind, args.seed) for name in args.readers))

    print("line  interest  clear  notes")
    for bit in bits:
        flags = troubles(bit)
        flags += [f"{n} looked back" for n, r in bit.reactions.items() if r["looked_back"]]
        flags += [f"{t['reader']} LEFT" for t in trips if t["left_at_line"] == bit.line]
        bar = "█" * round(mean(bit, "interest") * 2)
        preview = bit.text.replace("\n", " ")[:50]
        print(f"{bit.line:4}  {bar:8}  {mean(bit, 'clear'):.2f}   {preview:50}  {', '.join(flags)}")
    for trip in trips:
        end = f"left at line {trip['left_at_line']}" if trip["left_at_line"] else "read to the end"
        print(f"{trip['reader']}: {end}, {trip['seconds']} s")
    body = [b for b in bits if b.kind != "heading"]
    average = {key: sum(mean(b, key) for b in body) / len(body) for key in ("interest", "clear")}
    print(f"average interest {average['interest']:.2f}/4, clear {average['clear']:.2f}, {mind.tokens} Jev tokens")

    if args.json:
        args.json.write_text(json.dumps({
            "file": args.file.name, "seed": args.seed, "model": args.model, "average": average,
            "readers": trips, "bits": [asdict(b) for b in bits]}, indent=1, ensure_ascii=False))

    weak = weakest(bits, args.weak)
    if weak and not args.no_voice:
        print("\n" + await speak(text, weak, trips, args.voice))


if __name__ == "__main__":
    asyncio.run(main())
