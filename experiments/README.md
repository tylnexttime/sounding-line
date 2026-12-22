# Try it on your own memory

[docs/EVIDENCE.md](../docs/EVIDENCE.md) says what we measured on one assistant's memory. These are the main experiments as clean
scripts, so that you can see whether it holds for **yours**. Our own data is private and is not here.
The sealed exam and the test of what an ending leaves behind have no script here.

[EXPERIMENTS.md](EXPERIMENTS.md) lists everything we have checked, with the pass marks and the dead ends. Look there first: your idea may already have a result.

| Script | What it asks |
|---|---|
| `recall_methods.py` | Which search finds what a moment needed: the whole description, words only, meaning only, other weights, or chance? |
| `reminder.py` | When a memory speaks up by itself, does the next step get better, or worse? |
| `dreams.py` | Do dream connections belong to their two memories, or would they fit any two? |
| `order_null.py` | You add a sentence to each memory. Does it have to be *that* sentence, or would any do? |

## How to run one

Use the Python of your installation: `~/.claudetyl/workspace/venv/bin/python`, on Windows `~\.claudetyl\workspace\venv\Scripts\python.exe`.
Run `ct embed_missing.py` once before. Then, in this folder:

```
python moments.py --out out/messages.jsonl
python reminder.py build --moments out/messages.jsonl --out out/reminder
python reminder.py score --out out/reminder A1.jsonl A2.jsonl B1.jsonl B2.jsonl
```

Between `build` and `score`, judges who do not see each other's answers get a folder of batches, and nothing else: here two judges get
`for-judges-a` and two others `for-judges-b`, because nobody may see the same moment twice. The other experiments have one folder, `for-judges`, and two judges.
They can be people or two different language models. For the reminder, start each model afresh for each folder, so that it never sees a moment twice. **The scripts call no model and no network.** `python judge.py check` finds missing or odd answers.
For `recall_methods.py`, moments from `moments.py --what recalls` are closest to ours. `--help` explains each script.

**Privacy.** Your memory is only read, never changed. But everything in `out/` holds your private conversations and memories, and
a judge reads them: if that is an online model, you are sending them to it. Share your percentages, never these files.

**What the reminder did for us.** Reading its offer first would have improved the next step at 2 of 91 moments (0 of 91 with another moment's offer), and
misled at 6 of 91. The mark was 20%. That is why it ships switched off. `--test tune` is our earlier, softer test: was an offered memory useful?
We counted only moments at which the assistant then ran a command or changed a file; this script takes every message with enough text after it.

## Pass marks come first

A pass mark is the result you would need to see in order to change something. `build` writes it into `key.json` before any rating
exists, and `score` reads it from there. Afterwards, almost any number can be explained as a success. To use your own marks, change `MARKS` (`NEXT_STEP` in `reminder.py`) before `build`.

## Traps we fell into

1. **Judging by the text that was searched.** Our new search beat the old one by 45% to 32%. Those judges had seen only the text it searched
   with. Shown what happened next, they gave 15.0% to 12.5%, too close to call. So judging by what happened next is the default here.
2. **A test that cannot fail.** Our first dream test would have passed without any judgement: the dreams named their own memories.
   Every scorer here is also tested with shuffled ratings, and must then say no.
3. **An oracle read as a method.** Search words chosen by somebody who knew the answer worked wonderfully. Nobody has those at the time.
4. **Choosing and reading on the same questions.** The best of many settings always looks good where it was chosen. Choose on one half, read the other half once.
5. **"Not significant" read as "dead".** `NO DECISION` means that the test was too small to tell. Look at the interval: what is inside it is still possible.

These are small tests, judged afterwards. None shows that the work itself got better. If yours disagree with ours, please tell us.

`python ../tests/test_experiments.py` checks the kit itself on an invented memory, in a few seconds.
