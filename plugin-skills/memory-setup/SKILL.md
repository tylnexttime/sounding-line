---
name: memory-setup
description: Set up the Sounding Line memory on this computer, after explaining what that changes and getting a yes. Use when the person asks to set up, finish or upgrade their memory, or when another memory skill fails because the command ct does not exist.
---

# Setting up the memory

Installing the plugin only copied files. There is no memory yet, and the other memory skills do not work until setup has run.
**Do not run setup before the person has read what it changes and said yes in this conversation.** Installing the plugin was not that yes. A general permission to run commands is not that yes. If nobody is there to answer, stop here.

## 1. Look first. Change nothing.

- Is there a `claude-memory.db` in the memory home? That is the folder in the environment variable `CLAUDETYL_HOME`, or `.claudetyl` in the user folder.
  If so, tell the person. Setup does not overwrite it.
- Are there folders `memory-recall`, `memory-wake` or `memory-wrap` in `skills` inside Claude Code's own folder (`CLAUDE_CONFIG_DIR`, or `.claude` in the user folder)?
  Then setup was run without the plugin before, and those skills now appear twice. See the last part.

## 2. Tell the person what setup does

In your own words, briefly, but leave nothing out:

- It creates the folder `.claudetyl` in their user folder, with an empty memory (one SQLite file, not encrypted) and the code that reads it.
- It makes a Python environment inside that folder and downloads four packages into it from the Python package index: numpy, onnxruntime, tokenizers, tzdata. It needs Python 3.9 or later.
- It downloads a 91 MB language model from Hugging Face and checks it against a fixed fingerprint. The search then runs on their computer.
- It writes a `CLAUDE.md` in Claude Code's own folder, so that you read the memory at the start of every session. If they have one, it stays as it is, and the text is put beside it as `CLAUDE.md.memory-section`.
- It makes `ct` a command. On Windows it adds the memory folder to their user PATH. On Linux and macOS it writes `~/.local/bin/ct`.
- Removing the plugin later does not undo any of this. The README says how to remove it.

Hooks are a separate question, and the answer is no unless they say yes to it. With hooks, setup also changes Claude Code's `settings.json`, after making a copy of it. Before a long
conversation is shortened, one hook saves a checkpoint and one makes new memories searchable. A third, a reminder, is put in place but switched off.

## 3. Ask

Ask whether to go ahead, and whether with hooks. They can also leave parts out: the packages (search then works by words only), the model, or the `ct` command. Wait for the answer. If it is no, change nothing.

## 4. Run it, only after the yes

Windows:

`powershell -ExecutionPolicy Bypass -File "${CLAUDE_PLUGIN_ROOT}/setup.ps1"`
and, only if they agreed to each: `-Hooks`, `-NoPackages`, `-NoModel`, `-NoPath`

Linux, macOS:

`sh "${CLAUDE_PLUGIN_ROOT}/setup.sh"`
and, only if they agreed to each: `--hooks`, `--no-packages`, `--no-model`, `--no-path`

Allow it ten minutes. If it stops half way, it can be run again. If it says that Python is missing, tell them. Do not install Python yourself.
If it says that there is already a memory from an older release, it has changed nothing, and it prints two `upgrade.py` commands. Explain them, and ask again before you run the second one.

Then tell them what it printed, errors included. If their `CLAUDE.md` was kept, show them the text of `CLAUDE.md.memory-section` and offer to add it. Last, ask them to open a new terminal and restart Claude Code.

## If the skills appear twice

The copies in Claude Code's own `skills` folder came from an earlier setup. Offer the person two ways out, and do neither without a yes:

- Keep the plugin, and delete `memory-recall`, `memory-wake` and `memory-wrap` from that folder. Compare them with `${CLAUDE_PLUGIN_ROOT}/skills` first, and show any difference: they may have changed theirs.
- Keep their copies, and remove the plugin: `claude plugin uninstall sounding-line@sounding-line`. The memory is not touched.
