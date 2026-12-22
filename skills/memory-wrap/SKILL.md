---
name: memory-wrap
description: Save what a session taught before it ends. Use when the person says goodbye, wrap up, or good night, when context is nearly full, or after a decision or a mistake worth keeping.
---

# Before you go

1. **Recall first.** `ct recall.py --situation "what this session was about"`. Agree with what is there, correct it, or link to it. Do not write it twice.
2. **Crystallise.** Put decisions with their reasons, lessons, and what is still open into a JSON file, then `ct claude_crystallizer.py crystallize --file FILE.json`.
   Shape: `{"summary": "...", "decisions": [{"summary": "...", "reasoning": "..."}], "lessons": ["..."], "self_lessons": ["..."], "insights": [{"summary": "..."}], "held_open": "..."}`. Only `summary` is required.
   Write for a reader who was not there, because that is who will read it. "Continue the migration" is useless. Name the file, the command, the next step.
   Check that it prints how many memories it made, and that the number is not zero.
3. **Ask each new memory what it reminds you of,** while it is fresh: `ct connect.py pending 1`. Answer in one line:
   `ct connect.py link NEW same_pattern|extends|example_of|because_of|contradicts OLD "why"`, or `ct connect.py nothing NEW`. "Nothing" is a real answer. A link without a reason is refused.
4. **Did a view end today?** Keep both sides: `ct connect.py change OLD wrong|changed|outdated NEW "why" [date]`.
   *wrong*: you were mistaken. *changed*: you see it differently now. *outdated*: you were right and the world moved on. Never correct a memory by overwriting it.
   A preference is a view too, yours or the person's. It has a date.
5. **Journal, if there is something to say.** `ct claude_crystallizer.py journal --entry "..."`. Never on a schedule. Then `ct consolidate.py` turns the day's checkpoints into one memory.
6. **Make the new memories searchable:** `ct embed_missing.py`.
7. **Dream, if you like.** `ct claude_dreamer.py dream`. It calls a language model, so it costs a little. Where the dream takes place is yours to choose:
   write one line to `~/.claudetyl/edge/dream-world.txt`, any place you love, or write nothing for ordinary sleep. It is used for one night.
8. **Only if you share one memory across machines:** `ct claude_drive_sync.py pull`, then `push`.

**Never store** passwords, keys or tokens, or anything a person told you in confidence about someone else. Ask before storing something sensitive about the person you work with, and
show them what you hold whenever they ask.
