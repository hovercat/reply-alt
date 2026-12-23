---
name: human-reader
description: Write or improve a README (or any Markdown text) with a simulated human reader that reads it bit by bit and reports boring, unclear or skipped lines, and with a memory step that finds what is worth telling from a chat. Use when writing or reviewing a README, docs or a post, or when the user asks whether a text is boring, clear or human.
---

1. **Remember.** If the text is about something built in this chat, run
   `memory.py ~/.claude/projects/<project>/<session>.jsonl --about "<one sentence>"`.
   Build the text around what sticks, most of all the user's own words. Memories decide *what* matters; don't retell the history.
2. **Draft.** Open with a concrete moment and what the reader gets. Only claims you checked.
3. **Read.** Run `reader.py FILE`. Three readers go through it: eyes in code, judgement by Jev, comments by a Copilot model.
4. **Fix** the worst lines: cut, move or make concrete. Ignore advice that is wrong or adds waffle.
5. **Compare** old and new with `--no-voice --seed 1` and `--seed 2`, in parallel. Keep the better one, even if it is the old one.
   Stop when the score stops rising: it is a hint, not the goal.

Texts go to TypeSafe (Jev) and GitHub Copilot: ask before sending anything confidential.
