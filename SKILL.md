---
name: human-reader
description: Write or improve a README (or any Markdown text) with a simulated human reader that reads it bit by bit and reports boring, unclear or skipped lines, and with a memory step that finds what is worth telling from a chat. Use when writing or reviewing a README, docs or a post, when the user comments on such a text, or asks whether a text is boring, clear or human.
---

1. **Remember. Never skip this for a README.** In the project's folder, run `memory.py --about "<one sentence>"`. It goes through all chats held there.
   Also read the user's own messages about it: why they wanted it, what annoyed them, which example was real.
   **The chat is for you, not for the reader.** It decides what comes first and which example to use. Keep only what helps someone decide, install or use it.
   Leave out how it was built, test details, who said what, and problems that hardly ever happen.
2. **Draft.** Start from the README the user liked best so far: `~/aiprojects/readme-human-reader/kanons-dings/k6.md` (what you get, one real before/after, install, help when it looks wrong). Open with a concrete moment and what the reader gets. Only claims you checked.
3. **Read.** Run `reader.py FILE`. Five readers look at a picture of the page, then read top to bottom: eyes in code, judgement by the chosen decision model, comments by a Copilot model.
   Low `scene`, `who` or `focus` means the example doesn't explain itself: show where it happens, who talks, and box what matters.
   The main number is how many would install it. For titles run `talk.py FILE titles`.
4. **Fix** the worst lines: cut, move or make concrete. `eyes stuck on` names words to swap for short, common ones. Ignore advice that is wrong or adds waffle.
5. **Compare** old and new with `--no-voice --seed 1` and `--seed 2`, in parallel. Keep the better one, even if it is the old one.
   Stop when the score stops rising: it is a hint, not the goal.

**The user comments on the text?** Pass it on with `talk.py FILE comment "..."`, show who agrees, then act on it. The user's word beats the score.

**A chat reply to the user?** Write it to a scratch file and run `reader.py FILE --goal reply --no-voice`. Fix it if the user would not know what happened
or what to do next: no unexplained names, result first. Check every rewrite again, up to 3 rounds, and send the best one: a rewrite is often worse. Every check is logged in `~/aiprojects/readme-human-reader/replies/` for the user to read.
In Claude Code it finds the user's last message by itself and prints `answers what you wrote: N%`. Under about 60%: reread the message, something was missed. Outside of a session use `--chat FILE`.

**Scores are kept** in `~/aiprojects/readme-human-reader/scores.jsonl`. After a change, only the changed line, the next one and the final verdict are asked again; the other lines keep their old scores. `--fresh` asks everything again.

**Which model reads?** The one the user chose with Alt+M (shown below the prompt, `minds.json` lists them). Leave out `--model`, so the choice counts. Never compare scores of different models.

Texts go to GitHub Copilot, or to TypeSafe when Jev is chosen: ask before sending anything confidential.
