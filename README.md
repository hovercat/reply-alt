# reply-alt: a test reader for what Claude and Copilot answer

[![tests](https://github.com/hovercat/reply-alt/actions/workflows/test.yml/badge.svg)](https://github.com/hovercat/reply-alt/actions/workflows/test.yml) [![safety](https://github.com/hovercat/reply-alt/actions/workflows/safety.yml/badge.svg)](https://github.com/hovercat/reply-alt/actions/workflows/safety.yml) [![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/hovercat/reply-alt/badge)](https://scorecard.dev/viewer/?uri=github.com/hovercat/reply-alt)

Reply-alt optimizes AI texts for human readers using eye-flow analysis and a cognitive model.

AI answers can be long and hard to follow. With reply-alt, a simulated reader goes through the draft before you do. The AI fixes what was unclear, and you get the better answer:

```text
user@laptop:~/shop$ claude

> did you fix the login?

  First draft:
  "I adjusted the handler and the tests."
  Reader: 26% clear

  +---------------------------------------+
  | Yes, the login works again. It logged |
  | people out after 5 minutes, now it    |
  | keeps them logged in. All tests pass, |
  | you don't need to do anything.        |
  +---------------------------------------+
  Reader: 74% clear

> _
```

It also reads your READMEs, pull requests, mails or posts. It tells you if they are clear and appealing, and shows the lines where people get bored, get lost or leave.

> [!IMPORTANT]
> **Code and documentation are written by AI.** They were made with lots of care, using Claude Opus 5.6 and reply-alt itself.

## Install

### Claude Code

Type this into the Claude Code chat:

```
/plugin install reply-alt --marketplace hovercat/reply-alt
```

Answer `y`, then press Enter.

### GitHub Copilot CLI

Run this in your terminal:

```
copilot plugin marketplace add hovercat/reply-alt
copilot plugin install reply-alt@reply-alt
copilot plugin install eyes-alt@reply-alt
python3 ~/.copilot/installed-plugins/reply-alt/reply-alt/copilot/copilot_keys.py install
```

The last line is for Alt+M: Copilot's keys can't be changed, so a small program in front of `copilot` catches it. It also shows the current model in Copilot's status line.

### What it needs

So far it's only tested on Linux. It needs two things:

- [uv](https://docs.astral.sh/uv/), a small tool that runs Python scripts
- a GitHub login with Copilot, for example through the [gh](https://cli.github.com) tool. No API key needed.

To check READMEs you also need Firefox.

**Your text is sent to GitHub Copilot**, or to TypeSafe if you choose Jev. When answers are checked, your last message and the answer before it are sent too, without pasted text. Leave out passwords and private data.

## Use it

Ask Claude or Copilot: "Read this with the human reader." It works in English and German, for:

- **READMEs:** Would people install it?
- **Pull requests:** Does a reviewer know what changes, why, and if it was tested?
- **Any other text**, like a mail. Say who reads it and what should happen: "My landlord should fix the heating this week."

You get a score for that goal, how appealing and how clear the text is, and the weak lines. The AI fixes them and checks again.

The score is a hint, not a promise that your landlord calls back.

To have every answer checked, put the line below into `~/.claude/CLAUDE.md` for Claude, or `~/.copilot/copilot-instructions.md` for Copilot:

```
Check almost every reply with the human-reader skill.
```

## Write a README from your chats

Ask: "Write a README with the human reader." It goes through all your Claude and Copilot chats in that folder first, to find out what matters. Only what helps the reader ends up in the README.

## Tell it who you are

A beginner stumbles over other things than an expert. Without your help, the reader is just someone with little time. Describe yourself in one or two sentences, and it reads like you:

```
mkdir -p ~/.config/human-reader
echo "Nurse, new to programming, on a Mac. Wants every step explained." > ~/.config/human-reader/me
```

This description is sent along with the text, so write only what you want to share.

## Switch the model

Press **Alt+M** to switch to the next model. The current one is shown below the prompt.

1. Microsoft (Copilot), the default
2. GPT-6 Luna (Copilot), a bit slower
3. Jev (TypeSafe), the fastest. It needs an API key from [TypeSafe](https://typesafe.ai): put `export TYPESAFE_API_KEY=your-key` into your `~/.zshrc` or `~/.bashrc`.

## Only the eyes

[eyes-alt](https://github.com/hovercat/eyes-alt) is installed with it. It shows which words the eyes jump over and where they get stuck. It needs no key, and your text stays on your computer. Ask: "Check the flow of this text."

## How it reads

Like a person, one sentence at a time, without knowing what comes next. Its eyes jump over about 4 of 10 words, like those of 84 real people in a [reading study](https://osf.io/sjefs/), and it notices when they get stuck on heavy words. It has questions in mind, looks back when something is unclear, and gets tired of dull lines until it skims or leaves.

Only the eyes were compared with real people. What it understands and feels comes from an AI. The percentage is a hint: how likely you know what happened and what to do next.

For answers in a chat, it also knows your last message and says whether the answer fits it. In a test with 24 real answers from Claude, it always told the right message from a wrong one.

Every answer gets one file in `~/aiprojects/readme-human-reader/replies/`, with all its drafts, notes on them, where the eyes stop, and what changed up to the answer you got. In Claude Code, the answer you got is added as soon as it is sent. In Copilot, it is added with the next check in the same chat, or when you run `drafts.py`.

## Is it safe?

- **It reads** the text you check, your last messages, and how you described yourself. For a README also your old chats in that folder.
- **It sends** them to GitHub Copilot, or to TypeSafe if you choose Jev. Nowhere else.
- **It writes** the notes about each check into `~/aiprojects/readme-human-reader/`, and your chosen model into `~/.config/human-reader/`.

On every change, GitHub runs the tests, looks for passwords and keys in all commits, and checks the code for known kinds of security holes. The badges at the top show the result. The [OpenSSF Scorecard](https://scorecard.dev) is an outside check: it rates from 0 to 10 how carefully a project is run. None of this is a guarantee, so feel free to read the code. Found a hole? See [SECURITY.md](SECURITY.md).

## License

[CC BY 4.0](LICENSE): use, change and share it, also commercially, as long as you credit hovercat.
