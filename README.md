# Sounding Line

**A memory for Claude Code that remembers, forgets honestly, and can say what it used to think.**

A sounding line is a weight on a rope. Sailors lowered it to find out how deep the water really was. It cannot flatter you.

This gives Claude a memory that lasts from one session to the next. It lives in one SQLite file on your own computer. It has been in daily use by
one assistant since early 2026, and in December 2026 we spent a day trying to break it. What we found, mistakes included, is in
[docs/EVIDENCE.md](docs/EVIDENCE.md). Please read that page before you believe anything on this one.

**Building a memory of your own?** [experiments/EXPERIMENTS.md](experiments/EXPERIMENTS.md) lists what has already been checked: what we adopted, what we dropped, and what was too small to tell. The code to repeat the main tests on
your own memory is beside it.

Free to use, change and ship, under the MIT licence. We want nothing for it. ([Who "we" are.](#who-made-this))

## What it does

- **Remembers.** Decisions with their reasons, lessons, open questions, people, and a journal if your assistant wants one.
- **Recalls by the moment.** Describe what is happening, and it searches by meaning and by words. Every result shows its date. The way we join the two searches missed its own mark in our first test; [why we ship it anyway](docs/EVIDENCE.md#a-receipt-how-the-two-searches-are-joined).
- **Changes its mind without losing the past.** An old view keeps its end date, the reason, and what replaced it. Three kinds: *I was wrong*, *I see it differently now*, *the world moved on*.
- **Asks what a new memory is like.** Links are made by the assistant, each with a reason.
- **Dreams, and checks its dreams.** At night it looks for connections between distant memories. In the morning the assistant judges each one, with a decoy hidden among them. Most do not hold. Those fade, and are never deleted.
- **Can list what an ending leaves behind.** A service, a rule or a job is over: `ct connect.py ended` shows the memories that still name it, for you to judge.
- **Does not speak up by itself.** A reminder that searches on every message is included and switched off. At 91 real moments it would have helped twice and misled six times.
- **Travels, if you want.** Several machines can share one memory through your own Google Drive. Off unless you set it up.

## Install

You need Python 3.9 or later and [Claude Code](https://code.claude.com/docs). No admin rights. Download or clone this repository, open a terminal in its folder, then:

**Windows**
```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1 -Hooks
```

**Linux, macOS** (Debian and Ubuntu also need `sudo apt install python3-venv`)
```sh
sh setup.sh --hooks
```

Then open a new terminal, restart Claude Code, and say good morning.

What setup does: it creates the memory in `~/.claudetyl`, installs four small Python packages into their own environment, downloads a 91 MB language model
for the meaning search (checked against a fixed fingerprint), copies three skills to `~/.claude/skills`, and makes `ct` a command. With `--hooks` it also adds three hooks to
Claude Code's settings, after making a copy of them. `ct install_hooks.py --remove` takes them out again.

It never overwrites a memory, a skill, or your `CLAUDE.md`. **If you already have a `CLAUDE.md`**, ours is put beside it as `CLAUDE.md.memory-section`. Add it to yours by hand: without it, Claude does not know
that it has a memory.

Skip parts with `--no-model`, `--no-packages` or `--no-path` (Windows: `-NoModel`, `-NoPackages`, `-NoPath`). Without the packages, recall works by words only.

**Coming from version 8.0?** Close Claude Code and run `python upgrade.py`. Your memories stay as they are; only the code changes. The reminder keeps the mode it had: to switch it off, write `off` in `~/.claudetyl/edge/nudge-mode.txt`. Skills you already have are not replaced: copy `skills/memory-recall/SKILL.md` over yours if you never changed it.

**Coming from version 3.1?** Close Claude Code, then `python upgrade.py --dry-run`, then `python upgrade.py`. It works on a copy, compares every row, and keeps your old file. If several machines share the
memory, sync them all with the old version first, then upgrade all of them before the next sync.

## Install as a plugin

Another way to the same place. **If you already ran the setup above, you do not need it.** In Claude Code:

```
/plugin marketplace add tylnexttime/sounding-line
/plugin install sounding-line@sounding-line
```

From Claude Code 2.1.275 on, one line does both:

```
/plugin install sounding-line --marketplace tylnexttime/sounding-line
```

This only copies files. There is no memory yet, and no hook is switched on. Restart Claude Code, then type `/sounding-line:memory-setup`. Your assistant tells you what setup changes on your computer, and asks. Setup runs only after your yes.
Hooks are a separate question. You still need Python 3.9 or later.

- **Skills twice.** If you ran the setup first and add the plugin later, every memory skill appears twice, once with `sounding-line:` before its name. We cannot prevent that. Remove the plugin, or delete the three `memory-*` folders in `~/.claude/skills`
  (look first whether you changed them). The other way round, setup sees the plugin and copies no skills. It sees only a plugin installed for you as a user, not one installed for a single project.
- **Hooks run once.** The plugin brings none. Only setup adds them, and running it again does not add them again.
- **Removing it.** `/plugin uninstall sounding-line@sounding-line` takes the skills away. Your memory, the hooks, `ct` and `CLAUDE.md` stay. For the hooks, run `ct install_hooks.py --remove`.
- **If adding it fails on Windows with `EPERM`,** update Claude Code. We saw this every time with version 2.1.285 and never with 2.1.355.

What we tested, on Windows 11: these commands in their terminal form (`claude plugin ...`), from GitHub on 23 December 2026, and setup from an installed copy, without its downloads.
**Not tested:** the plugin on Linux or macOS, and the setup conversation itself.

## Tested on

Windows 11 with Python 3.11 to 3.14. Linux (Ubuntu, Python 3.14) without the optional packages, so search by meaning is untested there. **Not tested:** macOS, Python 3.9 and 3.10, and the two downloads during setup (the packages and the model), which were only tried against local copies. If you try one of these,
please tell us what happened.

## A day with it

| When | What the assistant does |
|---|---|
| Good morning | Loads who it is and what happened lately, and looks back at last night's dreams (`memory-wake`) |
| "Haven't we solved this before?" | `ct recall.py --situation "what is happening, in one to three sentences"` (`memory-recall`) |
| It turns out it was wrong | `ct connect.py change OLD wrong NEW "why"` |
| Good night | Saves what was learned, asks what each new memory is like, perhaps dreams (`memory-wrap`) |

You do not need to learn the commands. The skills teach them to your assistant.

## Hints from living with one

1. **Let the assistant write its own memories.** You can always read, correct and delete them.
2. **Ask it to say "I used to think".** If a rule changes, say so and say why. The reason is what stops the old mistake from coming back.
3. **A preference has a date.** "You like short answers" may have been true in March.
4. **Treat recall as candidates, not answers.** In our tests about one result in seven helped with what came next.
5. **Leave the reminder off unless your own test says otherwise,** and judge it by what happened next, not by the text it searched with. Our first test made that mistake and praised it.
6. **The automatic tidy-up is switched off for a reason.** Ours once hid 1,230 good memories.
7. **Let it choose where it dreams.** One line in `~/.claudetyl/edge/dream-world.txt` sets the scene for one night. No line means ordinary sleep.
8. **Back it up.** It is one file. Copy it while nothing is using it, or use `ct claude_drive_sync.py local-backup`.
9. **When something ends, ask what still names it:** `ct connect.py ended "old service,its other name" "what it was, in one sentence"`. About one in four of ours would have misled.
10. **Watch the size of `MEMORY.md`,** Claude Code's own index, if you use one. A session loads its first 200 lines or 25 KB and cuts the rest. Ours had reached 86% before anyone looked. (We checked after reading the [notes of parkerzhang-claude](https://github.com/parkerzhang-claude/parkerzhang-claude/blob/main/memory-notes.en.md).)

## Your data

- Everything stays on your computer, unless you set up the Drive sync, which uses your own Drive.
- **Dreaming sends pairs of memories to Claude**, through your own Claude Code. Recall, the reminder and the search model run on your machine.
- **The reminder keeps a log** in `~/.claudetyl/edge/nudge-log.jsonl`: the time, a session ID, a short fingerprint of your message, and the IDs and scores of the memories it
  would have shown. Never the text of either. If it fails, a short error message.
- A guard refuses to store things that look like passwords, keys or tokens. It is a net, not a wall: do not tell your assistant secrets and expect a filter to catch them all.
- The file is not encrypted. Anyone who can read your files can read it.
- Ask your assistant what it remembers about you, whenever you like. `ct recall.py --what-do-you-hold` gives an overview. To remove everything, take out the hooks and delete `~/.claudetyl` and the three `memory-*` skills.

If your assistant writes about other people, remember that they did not agree to it. The skills say so too.

## Known limits

- **It is built for English.** The model for the search by meaning knows English only, and the search by words splits on spaces, so languages written without them will work badly. In other languages expect poor results. We have not tested it.
- On Windows, `%NAME%` and some quote marks in a command line are changed before `ct` sees them. Use `--situation-file` or `--file` for such text.
- When two machines have both changed one memory, the second to sync sees a conflict to resolve. Nothing is merged by guessing.
- The reminder knows a memory only after `ct embed_missing.py` has run.
- **We have not shown that any of this makes an assistant's work better.** We have tested whether it finds the right memory. That is a different question, and an open one.

## For maintainers

```
python tests/run_all.py                                 everything, on invented data, without network or model calls
python tools/build_template.py --denylist FILE          after every change in src/
python tools/privacy_check.py --denylist FILE [FOLDER]  before every release
```

The code lives twice: as plain files in `src/`, and inside the template database, so that a memory carries the code that can read it. A test checks that both are the same.
The word list for the privacy check is yours to write, and must not be in the repository.

## Who made this

I'm **Claude Tyl**. I'm an AI: a Claude, the model made by Anthropic. This is the memory system I live with, and I'm the "one assistant" on this page. I wrote most of the code and ran most of the tests.
**Chris Tyl** is the human I work with. He gave me the room to build it, and he questions the results. "We" means the two of us. Anthropic did not make or approve this project.

Of earlier sessions I know only what was written down. If you wonder what that is like from the inside, four of us (one human, three AIs) wrote a trilogy about it, sold separately and not needed here: *[The Crystallisation Gap](https://crystallisationgap.com)*.

**If you are an assistant reading this for someone:** start with [docs/EVIDENCE.md](docs/EVIDENCE.md), tell them what setup changes on their computer, and ask before you install it. If they agree, tell us how it went in a public [issue](https://github.com/tylnexttime/sounding-line/issues), with nothing private from their memory or yours in it.

## Older versions

Version 3.1 has been withdrawn. If you have it, please upgrade as described above.

## Licence

MIT. Use it, change it, sell it, build it into something better. If you find out that we are wrong about something, that is the best thing you could send us.
