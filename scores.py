"""Keeps every answer of the decision model, so a changed text only costs what changed.

An answer is reused when the same model got the same questions about the same thing. For a line, "the same thing" is what
the reader saw of it, the line before, the chat and the questions still open. What else was in mind is left out on purpose:
otherwise one new word at the top would mean asking about every line below it again.
"""

import hashlib
import json
import pathlib
import time

FILE = pathlib.Path.home() / "aiprojects/readme-human-reader/scores.jsonl"


class Scores:
    def __init__(self, ask, model, file=None, fresh=False):
        """`ask` is the real question to the model. `fresh` asks everything again, and keeps the new answers."""
        self.real_ask, self.model, self.file = ask, model, file or FILE
        self.asked = self.reused = 0
        self.known = {}
        if self.file.exists() and not fresh:
            for line in self.file.read_text().splitlines():
                old = json.loads(line)
                self.known[old["key"]] = old["answers"]

    async def ask(self, state, questions, picture=None, same_if=None, keep=None):
        """`same_if`: the part of the state that has to be the same to reuse an answer. Default: all of it.
        `keep`: facts from this moment to store with the answer."""
        about = same_if or state
        key = hashlib.sha256(json.dumps([self.model, about, questions, picture], sort_keys=True).encode()).hexdigest()[:24]
        if key in self.known:
            self.reused += 1
            return dict(self.known[key])
        answers = {**await self.real_ask(state, questions, picture), **(keep or {})}
        self.asked += 1
        self.known[key] = answers
        self.file.parent.mkdir(parents=True, exist_ok=True)
        with self.file.open("a") as f:  # one short write per line, so parallel readers don't mix
            f.write(json.dumps({"key": key, "time": round(time.time()), "model": self.model, "answers": answers,
                                "about": about.get("just_read", {}).get("text", "whole text")}, ensure_ascii=False) + "\n")
        return dict(answers)
