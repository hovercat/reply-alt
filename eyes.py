#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["wordfreq>=3.1"]
# ///
"""Where do a reader's eyes glide through a text, and on which words do they get stuck?

Fitted to 84 real people (Provo Corpus). Works offline: no AI, no key. Usage: eyes.py FILE [--seed N]
The same file is in the human-reader skill. Change it in eyes-alt, then copy it there.
"""

import argparse
import math
import pathlib
import random
import re
from dataclasses import dataclass, field

from wordfreq import zipf_frequency

STUCK_MS = 325  # a stop this long is felt; the average one takes about 260


@dataclass
class Bit:
    line: int
    kind: str  # heading | text | list item | table row | code
    text: str
    language: str = "en"
    reactions: dict = field(default_factory=dict)


def language_of(text):
    """en or de: whose word list knows these words better?"""
    words = re.findall(r"[^\W\d_]+", re.sub(r"```.*?```|`[^`]*`|https?://\S+", " ", text, flags=re.S))
    return max(("en", "de"), key=lambda language: sum(zipf_frequency(word, language) for word in words))


def split_bits(markdown):
    """Headings, code blocks and single sentences, in reading order."""
    language = language_of(markdown)
    bits, code, code_line = [], None, 0
    for number, line in enumerate(markdown.splitlines(), 1):
        if line.lstrip().startswith("```"):
            if code is None:
                code, code_line = [], number
            else:
                bits.append(Bit(code_line, "code", "\n".join(code), language))
                code = None
        elif code is not None:
            code.append(line)
        elif line.startswith("#"):
            bits.append(Bit(number, "heading", line.lstrip("# "), language))
        elif line.strip() and not re.fullmatch(r"[\s|:-]+", line):
            start = line.lstrip()
            kind = "table row" if start[0] == "|" else "list item" if re.match(r"([-*]|\d+\.)\s", start) else "text"
            sentences = [start.rstrip()] if kind == "table row" else re.split(r"(?<!^\d\.)(?<!^\d\d\.)(?<=[.!?])\s+(?=[A-ZÄÖÜ`*\"„(])", line.strip())
            bits += [Bit(number, kind, sentence, language) for sentence in sentences]
    return bits


def eye_costs(word, language="en"):
    """How hard a word is for the eyes: (log-odds of jumping over it, milliseconds if they stop on it)."""
    bare = re.sub(r"['’]s\b|\W", "", word)
    # German texts are full of English words, so there both lists count.
    zipf = max(zipf_frequency(bare, known) for known in {language, "en"}) if bare else 7  # 7 = "the", 0 = never seen
    familiar = len(bare) <= 3 and zipf >= 6  # is, a, but, and: flown over. Not "cpr", short as it is.
    return -0.132 - 0.235 * len(bare) + 0.346 * familiar + 0.167 * zipf, 272 + 8.5 * len(bare) - 12.6 * zipf


def eye_stops(bit, skimming, rng):
    """Jump from word to word: [(word, milliseconds the eyes stop on it, 0 = jumped over)]."""
    stops, jumped_over = [], None  # jumped_over: length of the previous word, if it was
    for word in bit.text.split():
        odds, stop_ms = eye_costs(word, bit.language)
        if jumped_over is not None:  # two in a row are rare, except when the first was long
            odds += 0.14 * jumped_over - 0.821
        skip = 1 / (1 + math.exp(-odds))
        if skimming and bit.kind not in ("heading", "code") and "**" not in word:
            skip = 1 - (1 - skip) * 0.45
        jumped = rng.random() < skip
        stops.append((word, 0 if jumped else stop_ms))
        jumped_over = len(re.sub(r"\W", "", word)) if jumped else None
    return stops


def move_eyes(bit, skimming, rng):
    """Returns (what the mind gets, milliseconds)."""
    stops = eye_stops(bit, skimming, rng)
    # Reading normally, a word jumped over is still seen from the word before it.
    seen = " ".join(word if ms or not skimming else "…" for word, ms in stops)
    return re.sub(r"…( …)+", "…", seen), sum(ms for _, ms in stops)


def flow(bit):
    """How the line feels to the eyes: -1 stuck all the time, 1 like wind. And the words they got stuck on."""
    if bit.kind in ("heading", "code"):
        return 0, []
    text = re.sub(r"`[^`]*`|\]\([^)]*\)|https?://\S+", " ", bit.text)  # names and links are looked at, not read
    words = [w for w in re.split(r"[\s/–—-]+", text) if re.search(r"\w", w) and not re.search(r"[a-z][A-Z]|[A-Z]{2}[a-z]", w)]  # TypeSafe, READMEs
    if len(words) < 4:
        return 0, []
    costs = [eye_costs(w, bit.language) for w in words]
    stuck = [w.strip(".,;:!?*\"'()") for w, (_, ms) in zip(words, costs) if ms > STUCK_MS]
    jumps = sum(1 / (1 + math.exp(-odds)) for odds, _ in costs) / len(words)
    return max(-1, min(1, 4 * (jumps - 0.42) - 3 * len(stuck) / len(words))), stuck


def eye_trouble(bit):
    glide, stuck = flow(bit)
    return ["eyes stuck on " + ", ".join(stuck[:4])] if stuck and glide < 0 else []


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("file", type=pathlib.Path)
    ap.add_argument("--seed", type=int, default=0, help="another person with the same kind of eyes")
    args = ap.parse_args()
    rng, words, landed, total_ms, feelings = random.Random(args.seed), 0, 0, 0, []
    print("line  flow   what the eyes stop on (· = jumped over)")
    for bit in split_bits(args.file.read_text()):
        if bit.kind == "code":
            continue
        stops = eye_stops(bit, False, rng)
        glide, _ = flow(bit)
        if bit.kind != "heading":
            feelings.append(glide)
        words += len(stops)
        landed += sum(ms > 0 for _, ms in stops)
        total_ms += sum(ms for _, ms in stops)
        print(f"{bit.line:4}  {glide:+.1f}   " + " ".join(word if ms else "·" for word, ms in stops))
        for trouble in eye_trouble(bit):
            print(f"{'':13}^ {trouble}")
    if words:
        print(f"\n{1 - landed / words:.0%} of {words} words jumped over (people: about 45%), {total_ms / 1000:.0f} s to read")
        print(f"The eyes glide through {sum(f > 0.2 for f in feelings)} of {len(feelings)} lines, {sum(f < 0 for f in feelings)} feel heavy.")


if __name__ == "__main__":
    main()
