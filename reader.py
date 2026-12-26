#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx>=0.27", "wordfreq>=3.1", "github-copilot-sdk>=1.0.35", "markdown-it-py>=3"]
# ///
"""Read a Markdown text bit by bit like a human: does it reach its goal, and where do they get bored, lost or leave?

Look  - a picture of the page, judged by Jev before reading: what is this, who talks, what stands out?
Eyes  - code: jumps from word to word like 84 real people did (Provo Corpus): 4 of 10 words are only seen in passing.
Flow  - the reader feels whether the eyes glide through a line or get stuck, and on which words.
Mind  - Jev, or a Copilot decision model with --model: judges each bit from only what was read so far, never what comes next.
Mouth - a cheap Copilot model: says in words what went wrong at the weak spots.

The eyes are fitted to eye-tracking data. What flow, boredom and energy do to the reader is a plausible guess.
Needs TYPESAFE_API_KEY (not with a Copilot --model), and a GitHub login with Copilot (skip that with --no-voice).
"""

import argparse
import asyncio
import json
import os
import pathlib
import random
import re
import tempfile
import textwrap
from collections import Counter
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime

import httpx

import chat
import copilot_mind
import drafts
import look
import scores
from eyes import eye_trouble, flow, move_eyes, split_bits

ME = pathlib.Path.home() / ".config/human-reader/me"  # who you are, in your own words
ANYONE = "In the middle of their own work, and waits for this. Has little time, wants the point first and plain words."
READERS = {
    "you": (ME.read_text().strip() if ME.exists() else "") or ANYONE,
    "beginner": "Installed Claude Code last week. Does not know what a plugin or mod is and is a bit afraid of breaking things.",
    "newcomer": "Developer who followed a link and has never heard of this. Wants to know fast: what is it, is it for me?",
    "skimmer": "Developer with ADHD and ten open tabs. Curious, but gone the moment a line gives nothing.",
    "non-native": "Developer whose English is a second language. Knows technical words, stumbles over idioms and long sentences.",
    "reviewer": "Looks after this project and knows its code, but has not seen this change. Has a few minutes to decide whether to merge it.",
    "audience": ANYONE,  # replaced by --who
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
# Thinking abilities, each can be switched off with --without to see what it is worth.
# Surprise, fading memories and lingering confusion were tried too: they made the reader notice damage less.
ABILITIES = {
    "look": "sees the rendered page before reading (needs Firefox)",
    "glance": "looks at title, headings, bold and code before reading",
    "goals": "arrives with questions and notices which stay open",
    "flow": "feels whether the eyes glide or get stuck",
    "doubt": "remembers claims it does not believe or that worry it",
    "chat": "knows what was said before a reply (only in a Claude Code session, or with --chat)",
}
# What the text is for: the questions a reader arrives with, and what counts as success.
MINDS = list(json.loads(pathlib.Path(__file__).with_name("minds.json").read_text()))
CHOSEN = pathlib.Path.home() / ".config/human-reader/model"  # written by Alt+M, see hooks/register.ts

GOALS = {
    "install": {
        "now": "If this reader had to decide right now, would they install it?",
        "end": "Does this reader install it now?",
        "questions": {
            "what": "What is this?",
            "benefit": "What do I get from it?",
            "fit": "Does it work on my system?",
            "how": "How do I install or start it?",
            "risk": "What does it cost me, and is it safe?",
        },
        "against": {
            "nothing": "Nothing speaks against it",
            "unclear": "Doesn't really get what it is or does",
            "no_need": "Gets it, but doesn't need it",
            "distrust": "Doesn't believe it or is worried about safety, privacy or cost",
            "effort": "Too much work or doesn't know how to install it",
            "fit": "Not sure it works on their system",
        },
        "readers": ["you", "beginner", "newcomer", "skimmer", "non-native"],
    },
    "reply": {  # a chat reply from an assistant that did some work
        "now": "If the message stopped here, would this reader know what happened and what to do next?",
        "end": "Does this reader know what happened and what to do next?",
        "questions": {
            "result": "What came out of it?",
            "problem": "Did anything go wrong or is anything still open?",
            "next": "What do I have to do or decide now?",
        },
        "against": {
            "nothing": "Everything needed is clear",
            "no_result": "The result is missing or buried",
            "no_next": "Unclear what to do or decide now",
            "too_long": "Too much text around the point",
            "terms": "Words or names this reader can't place",
        },
        "readers": ["you"],
    },
    "pr": {
        "now": "If the pull request text stopped here, would this reader know enough to review the change?",
        "end": "Does this reader know what changes, why, and what to look at, so they can review it now?",
        "questions": {
            "why": "Why is this change needed?",
            "what": "What is different afterwards?",
            "tested": "How do I know that it works?",
            "risk": "What could break, and what should I look at closely?",
        },
        "against": {
            "nothing": "Everything needed is clear",
            "no_why": "The reason for the change is missing",
            "no_what": "Unclear what is different afterwards",
            "distrust": "No sign that it was tested, or a risk is left out",
            "too_long": "Too much text around the point",
            "terms": "Words or names this reader can't place",
        },
        "readers": ["reviewer"],
    },
    "text": {  # anything else: {should} comes from --should
        "now": "If the text stopped here, would it make this reader want to, and know how to, so that {should}?",
        "end": "Does `text` make this reader want to, and know how to, so that {should}?",
        "sees_text": True,  # judged from memory alone, bad texts got more than good ones
        "questions": {
            "about": "What is this about?",
            "me": "Why does it matter to me?",
            "next": "What am I supposed to do, think or remember?",
        },
        "against": {
            "nothing": "Nothing, it works",
            "unclear": "Doesn't really get it",
            "boring": "Gets it, but it is dull",
            "no_need": "Doesn't see what it has to do with them",
            "distrust": "Doesn't believe it, or the tone puts them off",
            "effort": "Too long, or too much work",
        },
        "readers": ["audience"],
    },
}
SHOULD = "they read it with pleasure and remember the main point"


def goal_for(name, should):
    goal = GOALS[name]
    return {**goal, "now": goal["now"].format(should=should), "end": goal["end"].format(should=should)} if name == "text" else goal


SKIM_BELOW, LEAVE_BELOW, LOST_BELOW = 0.35, 0.08, 0.45
MEMORY = 8  # bits still in mind word for word; before that only headings stay


@dataclass
class Head:
    """Everything one reader has in mind."""

    reader: str
    abilities: set
    goal: dict
    memories: list = field(default_factory=list)  # headings start with '# '
    answered: dict = field(default_factory=dict)  # question -> line
    doubts: list = field(default_factory=list)
    first_glance: list = field(default_factory=list)
    first_look: dict = field(default_factory=dict)  # see look.AT_A_GLANCE
    chat: dict | None = None  # see chat.before_reply
    success: float | None = None  # after the last line
    read: list = field(default_factory=list)  # every line so far, word for word

    def __post_init__(self):
        self.open_questions = dict(self.goal["questions"])

    def in_mind(self):
        return [m for m in self.memories[:-MEMORY] if m.startswith("# ")] + self.memories[-MEMORY:]

    def state(self, deciding=False):
        state = {"reader": READERS[self.reader], "in_mind": self.in_mind()}
        if self.chat:
            state["chat_before_this_reply"] = self.chat
        if "glance" in self.abilities and not deciding:
            state["saw_at_first_glance"] = self.first_glance
        if self.first_look:
            missed = [no for name, (_, no) in look.AT_A_GLANCE.items() if self.first_look[name] < 0.6]
            state["first_look_at_the_page"] = missed or ["the example explained itself at a glance"]
        if "goals" in self.abilities:
            state["questions_still_open"] = list(self.open_questions.values())
        if "doubt" in self.abilities:
            state["doubts_or_worries_about"] = self.doubts[-3:]
        return state


def chosen_mind():
    chosen = CHOSEN.read_text().strip() if CHOSEN.exists() else ""
    return chosen if chosen in MINDS else MINDS[0]


class Jev:
    def __init__(self, model):
        self.model, self.tokens = model, 0

    async def __aenter__(self):
        headers = {"Authorization": f"Bearer {os.environ['TYPESAFE_API_KEY']}"}
        self.client = httpx.AsyncClient(base_url="https://api.typesafe.ai", headers=headers, timeout=60)
        return self

    async def __aexit__(self, *_):
        await self.client.aclose()

    async def ask(self, state, questions, picture=None):
        body = {"model": self.model, "state": state, "questions": questions}
        headers = {}
        if picture:
            body["assets"] = {"PAGE_PICTURE": {"type": "image", "format": "png", "data_base64": picture}}
            headers["TypeSafe-Danger-Zone-Images"] = "true"
        for attempt in range(5):
            r = await self.client.post("/v1/systemone", json=body, headers=headers)
            if r.status_code != 429 and r.status_code < 500:
                break
            await asyncio.sleep(2**attempt)
        r.raise_for_status()
        data = r.json()
        self.tokens += data["usage"]["input_tokens"] + data["usage"]["output_tokens"]
        return {name: a.get("noul", a.get("score", a.get("choice"))) for name, a in data["answers"].items()}


class Mind:
    """The questions a reader answers. Who answers them (Jev or a Copilot decision model) is exchangeable."""

    def __init__(self, model):
        self.model = model
        self.backend = Jev(model) if model.startswith("jev") else copilot_mind.CopilotMind(model)
        self.ask = self.backend.ask

    async def __aenter__(self):
        await self.backend.__aenter__()
        return self

    async def __aexit__(self, *problem):
        await self.backend.__aexit__(*problem)

    @property
    def tokens(self):
        return self.backend.tokens

    async def look_at(self, reader, picture):
        return await self.ask({"reader": READERS[reader], "page_as_seen": "PAGE_PICTURE"},
                              {name: {"type": "noul", "instructions": ask} for name, (ask, _) in look.AT_A_GLANCE.items()}, picture)

    async def answered(self, reader, text, before):
        """Asked once about the whole reply. Asked line by line, good replies seemed to answer nothing."""
        got = await self.ask({"reader": READERS[reader], **before, "reply": text},
                             {"does": {"type": "noul", "instructions": "Does `reply` answer or do what the reader wrote in `reader_wrote`?"}})
        return got["does"]

    async def judge(self, head, bit, seen):
        just_read = {"kind": bit.kind, "text": seen}
        if "flow" in head.abilities:
            # Only said when heavy: told that a line felt light, Jev found good lines less interesting.
            glide, stuck = flow(bit)
            if stuck and glide < 0:
                just_read["how_it_felt_to_the_eyes"] = "heavy, got stuck on: " + ", ".join(stuck)
        questions = {
            "clear": {"type": "noul", "instructions": "Does this reader understand `just_read`, given only what is in their mind?"},
            "interest": {"type": "score", "criteria": INTEREST,
                         "instructions": "How does this reader feel right after `just_read`? '…' marks words they skipped."},
            "trouble": {"type": "choice", "criteria": TROUBLE,
                        "instructions": "What is the main problem with `just_read` for this reader at this point?"},
            "success": {"type": "noul", "instructions": head.goal["now"]},
        }
        if "goals" in head.abilities and head.open_questions:
            questions["answers"] = {"type": "choice", "criteria": {**head.open_questions, "none": "Answers none of these"},
                                    "instructions": "Which open question of this reader does `just_read` really answer?"}
        if "doubt" in head.abilities:
            questions["doubt"] = {"type": "noul", "instructions":
                "Does `just_read` make this reader doubt the claim or worry about safety, privacy or cost?"}
        same_if = {"reader": READERS[head.reader], "just_read": just_read, "line_before": head.memories[-1:], "chat": head.chat}
        return await self.ask({**head.state(), "just_read": just_read}, questions, same_if=same_if, keep={"success_before": head.success})

    async def decide(self, head):
        """The decision uses only what is left in the head, not the text. Only goals with `sees_text` also get what was read."""
        text = {"text": "\n\n".join(head.read)} if head.goal.get("sees_text") else {}
        return await self.ask({**head.state(deciding=True), **text}, {
            "success": {"type": "noul", "instructions": head.goal["end"]},
            "against": {"type": "choice", "criteria": head.goal["against"], "instructions": "What stands most in the way of that, for this reader?"},
        })


def glance(bits):
    """What jumps out of the page before reading: headings, bold words, first lines of code."""
    seen = []
    for bit in bits:
        if bit.kind == "heading":
            seen.append("# " + bit.text)
        elif bit.kind == "code":
            seen.append(bit.text.strip().split("\n")[0][:80])
        else:
            seen += re.findall(r"\*\*(.+?)\*\*", bit.text)
    return seen


class AllAtOnce:
    """Asks about every line at the same time instead of one after the other: 5 times faster.

    A line still never sees what comes next. It only doesn't know which questions and doubts earlier lines settled.
    For chat replies the scores stay the same. For READMEs they drift, so those are read line by line."""

    def __init__(self, mind, head, bits, eyes):
        self.mind, self.decide, self.asked = mind, mind.decide, {}
        for bit in bits:
            seen, _ = eyes(bit, False)
            before = replace(head, memories=list(head.memories))
            self.asked[id(bit)] = seen, asyncio.create_task(mind.judge(before, bit, seen))
            head.memories.append(("# " if bit.kind == "heading" else "") + seen)

    async def judge(self, head, bit, seen):
        guess, answer = self.asked[id(bit)]
        if seen != guess:  # bored by now, so the eyes skip more
            return await self.mind.judge(head, bit, seen)
        r = dict(await answer)
        if r.get("answers") not in head.open_questions:
            r["answers"] = "none"
        return {**r, "success_before": head.success}


async def read(name, bits, mind, seed, abilities, goal, picture=None, before=None):
    """One reader, start to end. Energy falls with boredom, confusion and effort, and rises with interest."""
    head = Head(name, abilities, goal, first_glance=glance(bits), chat=before)
    if picture:
        head.first_look = await mind.look_at(name, picture)
    # The eyes land on the same words of a line, wherever it stands: else its old scores would never fit.
    eyes = lambda bit, skimming: move_eyes(bit, skimming, random.Random(f"{seed}/{name}/{bit.text}"))
    if goal is GOALS["reply"]:
        mind = AllAtOnce(mind, replace(head, memories=[]), bits, eyes)
    energy, seconds, left_at, decision = 0.65, 0.0, None, None
    for bit in bits:
        skimming = energy < SKIM_BELOW
        seen, ms = eyes(bit, skimming)
        head.read.append(bit.text)
        r = await mind.judge(head, bit, seen)
        head.success = r["success"]
        looked_back = r["clear"] < LOST_BELOW and not skimming and bit.kind != "heading"
        if looked_back:
            ms *= 2
        energy += 0.25 * (r["interest"] / 4 - 0.45) - 0.08 * (1 - r["clear"]) - 0.004 * ms / 1000
        if "flow" in abilities:
            energy += 0.04 * flow(bit)[0]
        energy = min(1.0, max(0.0, energy))

        if r.get("answers", "none") != "none":
            head.answered[r["answers"]] = bit.line
            del head.open_questions[r["answers"]]
        if r.get("doubt", 0) > 0.5:
            head.doubts.append(seen)
        head.memories.append(("# " if bit.kind == "heading" else "") + seen)

        if left_at is None:
            seconds += ms / 1000
            if energy < LEAVE_BELOW:
                left_at, decision = bit.line, await mind.decide(head)
                energy = SKIM_BELOW  # keeps reading, as if paid to, so later lines get judged too
        bit.reactions[name] = {**r, "skimmed": skimming, "looked_back": looked_back, "energy": round(energy, 2)}
    decision = decision or await mind.decide(head)
    return {"reader": name, "left_at_line": left_at, "seconds": round(seconds), **decision,
            "answered": head.answered, "never_answered": list(head.open_questions) if "goals" in abilities else [],
            "remembers": head.in_mind(), "doubts": head.doubts, "first_look": head.first_look}


def turning_points(bits, name):
    """Lines that moved this reader most towards and away from the goal."""
    steps = []
    for bit in bits[1:]:
        r = bit.reactions[name]
        # Compared within one reading: a kept score and a new one beside it come from different texts.
        steps.append((r["success"] - r["success_before"], bit))
    steps = steps or [(0, bits[0])]  # a single sentence has no before and after
    return max(steps, key=lambda s: s[0]), min(steps, key=lambda s: s[0])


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
    os.environ.pop("COPILOT_CLI_PATH", None)  # see copilot_mind.py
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


def table(rows):
    """Fixed-width text, so it lines up in any editor. rows: line, text, interest, clear, trouble."""
    out = [f"{'Line':>4}  {'Text':56}  {'Interest':>8}  {'Clear':>5}  Trouble", "-" * 90]
    for line, text, interest, clear, trouble in rows:
        first, *rest = textwrap.wrap(text, 56) or [""]
        out.append(f"{line:>4}  {first:56}  {interest:>8}  {clear:>5}  {trouble}".rstrip())
        out += [f"{'':4}  {more}" for more in rest]
    return "```text\n" + "\n".join(out) + "\n```"


def log_reply(file, bits, trip, average, before=None, answers=None):
    """One page per checked reply, for the user to look at: the score, a note per sentence, the draft."""
    written = datetime.fromtimestamp(file.stat().st_mtime)
    cell = lambda text: text.replace("\n", " ")
    rows = [(b.line, b.text, f"{mean(b, 'interest'):.1f}", f"{mean(b, 'clear'):.0%}", ", ".join(troubles(b) + eye_trouble(b))) for b in bits]
    up, down = turning_points(bits, trip["reader"])
    wrote = f"\nUli wrote: *{cell(before['reader_wrote'])[:300]}*\n\nDoes the reply answer that? {answers:.0%}\n" if before else ""
    page = f"""# {trip['success']:.0%}: does the user know what happened and what to do next?

Draft from {written:%Y-%m-%d %H:%M}. Against it: {trip['against']}.
{wrote}
- Helped most ({up[0]:+.0%}): {cell(up[1].text)[:120]}
- Hurt most ({down[0]:+.0%}): {cell(down[1].text)[:120]}

{table(rows)}

Interest goes from 0 to 4. Average interest {average['interest']:.1f}, clear {average['clear']:.0%}.

---

{file.read_text()}"""
    drafts.REPLIES.mkdir(parents=True, exist_ok=True)
    log = drafts.REPLIES / f"{written:%Y-%m-%d_%H-%M-%S}_{trip['success'] * 100:.0f}.md"
    log.write_text(page)
    return log


def compare_drafts(log, text, score):
    """Puts this draft next to the earlier ones of the same reply. Returns the page, or None outside of a session."""
    session = chat.this_session()
    turns = chat.exchanges(session) if session else []
    if not turns:
        return None
    drafts.note(log, text, score, session, len(turns) - 1)
    return drafts.write_pages(session=session)[-1]


async def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("file", type=pathlib.Path)
    ap.add_argument("--readers", nargs="+", choices=READERS, help="default: those that fit --goal")
    ap.add_argument("--goal", choices=GOALS, default="install", help="install: a README. reply: a chat reply. pr: a pull request. text: anything else")
    ap.add_argument("--who", help="for --goal text: who reads it, in a sentence")
    ap.add_argument("--should", default=SHOULD, help=f"for --goal text: what the text should reach. Default: {SHOULD}")
    ap.add_argument("--weak", type=int, default=8, help="how many weak spots to report")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--model", default=chosen_mind(), help=f"mind, one of {', '.join(MINDS)}. Default: what Alt+M chose")
    ap.add_argument("--voice", default="gpt-6-luna", help="Copilot model (mouth)")
    ap.add_argument("--fresh", action="store_true", help="ask everything again instead of keeping old scores")
    ap.add_argument("--no-voice", action="store_true", help="scores only, no Copilot")
    ap.add_argument("--without", nargs="*", choices=ABILITIES, default=[], help="switch thinking abilities off")
    ap.add_argument("--chat", type=pathlib.Path, help="JSON with assistant_had_said and reader_wrote, instead of the running session")
    ap.add_argument("--json", type=pathlib.Path, help="also write every reaction to this file")
    args = ap.parse_args()
    goal = goal_for(args.goal, args.should)
    if args.who:
        READERS["audience"] = args.who

    text = args.file.read_text()
    bits = split_bits(text)
    abilities = set(ABILITIES) - set(args.without)
    has_example = any(b.kind == "code" for b in bits)
    picture = look.picture(text) if "look" in abilities and args.goal == "install" and has_example and args.model.startswith("jev") else None
    before = None
    if args.goal == "reply" and "chat" in abilities:
        before = chat.short(json.loads(args.chat.read_text())) if args.chat else chat.before_reply()
    async with Mind(args.model) as mind:
        kept = scores.Scores(mind.ask, args.model, fresh=args.fresh)
        mind.ask = kept.ask
        trips = await asyncio.gather(*(read(name, bits, mind, args.seed, abilities, goal, picture, before) for name in args.readers or goal["readers"]))
        answers = await mind.answered(trips[0]["reader"], text, before) if before else None

    print("line  interest  clear  notes")
    for bit in bits:
        flags = troubles(bit) + eye_trouble(bit)
        flags += [f"{n} looked back" for n, r in bit.reactions.items() if r["looked_back"]]
        flags += [f"{t['reader']} LEFT" for t in trips if t["left_at_line"] == bit.line]
        bar = "█" * round(mean(bit, "interest") * 2)
        preview = bit.text.replace("\n", " ")[:50]
        print(f"{bit.line:4}  {bar:8}  {mean(bit, 'clear'):.2f}   {preview:50}  {', '.join(flags)}")
    for trip in trips:
        end = f"left at line {trip['left_at_line']}" if trip["left_at_line"] else "read to the end"
        up, down = turning_points(bits, trip["reader"])
        print(f"\n{trip['reader']}: {args.goal} {trip['success']:.0%}, {end}, {trip['seconds']} s, against it: {trip['against']}")
        print(f"  won by  L{up[1].line} ({up[0]:+.0%}) {up[1].text[:70]!r}")
        print(f"  lost by L{down[1].line} ({down[0]:+.0%}) {down[1].text[:70]!r}")
        if trip["never_answered"]:
            print(f"  never answered: {', '.join(goal["questions"][q] for q in trip['never_answered'])}")
    if picture:
        print("\nfirst look at the example: " + ", ".join(
            f"{name} {sum(t['first_look'][name] for t in trips) / len(trips):.0%}" for name in look.AT_A_GLANCE))
    for number, line in look.wrapping_lines(bits):
        print(f"L{number} has {len(line)} characters and wraps in a narrow window: {line.strip()!r}")
    success = sum(t["success"] for t in trips) / len(trips)
    body = [b for b in bits if b.kind != "heading"]
    average = {key: sum(mean(b, key) for b in body) / len(body) for key in ("interest", "clear")}
    average["success"] = success
    prose = [flow(b)[0] for b in bits if b.kind not in ("heading", "code")]
    if prose:
        print(f"\nflow: the eyes glide through {sum(f > 0.2 for f in prose)} of {len(prose)} lines, {sum(f < 0 for f in prose)} feel heavy")
    print(f"\n{args.goal.upper()} {success:.0%}, appealing {average['interest'] / 4:.0%}, clear {average['clear']:.0%}, {mind.tokens} tokens from {args.model}")
    print(f"asked {kept.asked} times, kept {kept.reused} old answers")

    if args.goal == "reply":
        if before:
            print(f"answers what you wrote: {answers:.0%} ({' '.join(before['reader_wrote'].split())[:80]!r})")
        log = log_reply(args.file, bits, trips[0], average, before, answers)
        print(f"logged: {log}")
        if not args.chat and (compared := compare_drafts(log, text, trips[0]["success"])):
            print(f"compared: {compared}")

    if args.json:
        args.json.write_text(json.dumps({
            "file": args.file.name, "seed": args.seed, "model": args.model, "average": average, "answers": answers,
            "abilities": sorted(abilities), "readers": trips, "bits": [asdict(b) for b in bits]}, indent=1, ensure_ascii=False))

    weak = weakest(bits, args.weak)
    if weak and not args.no_voice:
        print("\n" + await speak(text, weak, trips, args.voice))


if __name__ == "__main__":
    asyncio.run(main())
