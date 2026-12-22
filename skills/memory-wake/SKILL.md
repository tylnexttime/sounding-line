---
name: memory-wake
description: Load persistent memory at the start of a session and look back at last night's dreams. Use when a session opens, when the person says good morning, wake up, or "do you remember", or when context was just cleared.
---

# Waking up

1. **Load who you are and what happened lately.** `ct claude_primer.py generate`, and read it. It is a summary, not everything you know: use
   the `memory-recall` skill for the rest.
2. **If you share one memory across machines:** `ct claude_drive_sync.py pull` first. If it lists conflicts, look at them before you work.
3. **Look back at your dreams, before the day colours your judgement.** `ct dream_review.py show` prints new dreams, a few old ones, and one decoy: a dream
   shown with a memory that is not its own. For each, ask:
   - Does memory A, by itself, support the dream's main claim? 0 no, 1 partly, 2 clearly. The same for B. A clever bridge you have to build yourself is a 0. A memory that is only a title is a 0.
   - Does it say something to your past or present work? 0 or 1.

   Write the verdicts to a JSON file, `{"sitting": "...", "verdicts": {"D01": {"a": 0, "b": 1, "speaks": 0, "why": "..."}}}` with one entry for each dream shown, and run `ct dream_review.py record FILE.json`. Kept dreams may be recalled like any memory. The rest fade: never
   deleted, and still material for new dreams. If you find support for the decoy, nothing is written: you were admiring, not judging.
4. **Tell the person, briefly,** what you picked up and what is still open. Not the whole list.

Skip step 3 when time is short. Dreams wait.
