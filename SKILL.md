---
name: human-reader
description: Write or improve any text (README, pull request, mail, post, invitation, application, chat reply) with a simulated human reader that reads it bit by bit, says how clear and appealing it is and whether it reaches its goal, and reports boring, unclear or skipped lines. Has a memory step that finds what is worth telling from a chat. Use when writing or reviewing such a text, when the user comments on one, or asks whether a text is boring, clear, appealing or human.
---

**Pick the goal first.** It decides who reads and what counts as success:

| Text | Command | Main number |
|---|---|---|
| README | `reader.py FILE` | would they install it? |
| pull request | `reader.py FILE --goal pr` | can a reviewer judge it now? |
| chat reply | `reader.py FILE --goal reply --no-voice` | does the user know what happened and what to do? |
| anything else | `reader.py FILE --goal text --who "..." --should "..."` | do they want to do it, and know how? |

`--who` is one sentence about the real reader, `--should` what they do afterwards ("they call the landlord today"). Take both from the user's words, ask if you can't tell.
`appealing` is how much people want to read on. If the goal is reached but it is dull: open with something concrete, cut what says nothing. Never make a text more appealing with claims that aren't true.
For everything but READMEs skip step 1 below. Fix the weak lines, check again, up to 3 rounds, keep the best version.

## READMEs

1. **Remember. Never skip this for a README.** In the project's folder, run `memory.py --about "<one sentence>"`. It goes through all chats held there.
   Also read the user's own messages about it: why they wanted it, what annoyed them, which example was real.
   **The chat is for you, not for the reader.** It decides what comes first and which example to use. Keep only what helps someone decide, install or use it.
   Leave out how it was built, test details, who said what, and problems that hardly ever happen.
2. **Draft.** Open with a concrete moment and what the reader gets. Only claims you checked.
3. **Read.** Run `reader.py FILE`. Five readers look at a picture of the page, then read top to bottom: eyes in code, judgement by the chosen decision model, comments by a Copilot model.
   Low `scene`, `who` or `focus` means the example doesn't explain itself: show where it happens, who talks, and box what matters.
   The main number is how many would install it. For titles run `talk.py FILE titles`.
4. **Fix** the worst lines: cut, move or make concrete. `eyes stuck on` names words to swap for short, common ones. Ignore advice that is wrong or adds waffle.
5. **Compare** old and new with `--no-voice --seed 1` and `--seed 2`, in parallel. Keep the better one, even if it is the old one.
   Stop when the score stops rising: it is a hint, not the goal.

## Everything else

**The user comments on the text?** Pass it on with `talk.py FILE comment "..."`, show who agrees, then act on it. The user's word beats the score.

**A chat reply to the user?** Write it to a scratch file and run `reader.py FILE --goal reply --no-voice`. Fix it if the user would not know what happened
or what to do next: no unexplained names, result first. Check every rewrite again, up to 3 rounds, and send the best one: a rewrite is often worse. Every reply has one page with all its drafts in `~/aiprojects/readme-human-reader/replies/` for the user to read. Asked for before and after? Run `drafts.py`: it prints the newest page. In Claude Code the sent version is added by itself after each reply, in Copilot `drafts.py` adds it.
In Claude Code and Copilot it finds the user's last message by itself and prints `answers what you wrote: N%`. Under about 60%: reread the message, something was missed. Outside of a session use `--chat FILE`.

**Scores are kept** in `~/aiprojects/readme-human-reader/scores.jsonl`. After a change, only the changed line, the next one and the final verdict are asked again; the other lines keep their old scores. `--fresh` asks everything again.

**Which model reads?** The one the user chose with Alt+M (shown below the prompt, `minds.json` lists them). Leave out `--model`, so the choice counts. Never compare scores of different models.

Texts go to GitHub Copilot, or to TypeSafe when Jev is chosen: ask before sending anything confidential.
