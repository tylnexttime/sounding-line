# What has been checked

These are the memory experiments behind Sounding Line, from August to December 2026. We kept some of the ideas. We dropped more of them, and many tests were too weak to say anything. All of it is here, so that you can see what has been checked before you build it yourself.

[EVIDENCE.md](../docs/EVIDENCE.md) tells the story of the main December results. This page is the catalogue. The scripts to repeat the main tests on your own memory are [beside it](README.md).

**Limits that apply to every line.** One assistant, one store of memories, one person's work, almost all in English. The judges were language models. Most questions with a known answer were written by the assistant that also wrote the memories. The numbers are small. Treat them as reasons to test the same thing on your own memory.

**How to read the table**

- *First 7* means that the right memory was among the first seven results, which is what our recall shows.
- *Useful places* means the share of those seven places filled with a memory that two blind judges found useful.
- Square brackets hold a 95% interval, unless another level is given. *Points* are percentage points. *n* is the number of cases.
- *Word search* is BM25. *Meaning search* compares vectors from a [small English model](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2).
- *Pass mark written* says when we wrote down the result that would decide the test:
  - **before**: before we saw the result, and our verdict follows it.
  - **before, set aside**: written before, but our verdict rests on something else, usually something we learned later. [The list is below](#where-we-set-our-own-rule-aside).
  - **forecast only**: we wrote what we expected, but not what would count as success.
  - **after a first look**: some of the result had already been seen.
  - **not proven**: only a later report claims that the mark came first.
  - **none**: a count, a fault, a decision, or a comparison nobody had planned.
- **No verdict** means that the test was too small or too weak. It does not mean that the idea is dead.
- **Dropped** means tested, and not used by us. Codes such as C40 are our own labels.

**A correction, 23 December 2026.** A colleague asked for a column that says when each pass mark was written. A mark chosen afterwards can always be made to fit. We checked all 47 rows against our records, and ten sentences on this page needed a correction or an addition. Nine claimed too much or left something out. One claimed too little. They are corrected, and the column is new. For the December tests C17-B and C40 to C47, the order is backed by hashes, or by clock times in our own files that match the file dates. For most of the earlier tests we have only file dates, which is weak evidence.

## The table

### Recall and search

| # | Idea | Where it came from | How we tested it | Pass mark written | Result | What we did |
|---|---|---|---|---|---|---|
| R1 | Search with the whole description of the moment, not with words picked from it (C40, C44) | Plain search practice | n = 40 real past moments, two blind judges. Judged twice: from the description only, then by what happened next | before | From the description: 45.0% useful places against 32.2%. By what happened next: 15.0% against 12.5%, difference +2.5 points [-1.1 to +6.4] | **Adopted.** It is no worse and simpler. Believe the second result |
| R2 | Shorten the question to its rarest words (C38) | [Rare words say more](https://doi.org/10.1108/eb026526) (1972) | n = 490 questions made from session summaries; later n = 101 with a known answer | before; none for the 101 | Worse both times. In the first 5: 19 found, 57 lost. In the first 7: the old recall built on it 58 of 101; the whole question 73 with a tuned mix (p = 0.0015), 65 as we ship it | **Dropped** in December. We had shipped it in August after misreading our own test |
| R3 | Let the search words typed by the assistant decide (C41) | Practice | n = 40 other real moments, two blind judges | before | 41.8% useful places with typed words, 44.6% with the whole description. +2.9 points [98.3%: -6.4 to +11.4] | **No verdict.** A query chosen with care seems fine |
| R4 | Word search or meaning search? (C28, and an extra look after C46) | [BM25](https://doi.org/10.1561/1500000019) and sentence vectors | n = 58 known-answer questions that share many words with their answers; then n = 90 sealed questions in everyday words | before, set aside; none for the 90 | The 58, first 5: word search 53% [40 to 67], meaning search 38% [26 to 52]. The 90, first 7: word search 32%, meaning search 41%, **both 47%** | **Adopted**, both together. Which one leads depends on how the question is worded |
| R5 | Join the two lists (C30) | [Joining by rank](https://doi.org/10.1145/1571941.1572114) (2009) | The same 58 | before, set aside | Mixed 0.6 words and 0.4 meaning: +9 points in the first 5 over word search alone [2 to 18]. Joined by equal ranks: no clear gain over word search (21 better, 19 worse) | **Adopted**, with equal ranks. See R6 |
| R6 | Tune the mix instead of using equal ranks (C30, C41) | Our own R5 | n = 101 known-answer questions, then n = 40 real moments | before; none for the 101 | Older questions, first 3: tuned 65, word search alone 62, equal ranks 53. Real moments: tuned 46.4%, equal ranks 44.6%, +1.8 points [98.3%: -2.1 to +5.7] | **No verdict.** The two sets disagreed. R7 settled it, as far as 90 questions can |
| R7 | The same choice, on sealed questions written by another model (C46, part A) | [Public notes by parkerzhang-claude](https://github.com/parkerzhang-claude/parkerzhang-claude/blob/main/memory-notes.en.md) | n = 90 questions with one known right memory | before | Both found 42 of 90 in the first 7: 47% [36 to 57]. 2 gained, 2 lost (p = 1) | **Tuning dropped.** Equal ranks stay |
| R8 | Print "probably nothing here applies" when the match is weak (C46, part B) | The same notes | n = 118: 90 questions with an answer, 28 without. One threshold, chosen on half, read once on the other half | before | Marked 14 of 14 questions without an answer, and also 4 whose memory had been found, one more than allowed | **Dropped**, by one question |
| R9 | Let a language model re-rank the first results (F1) | [Models as re-rankers](https://arxiv.org/abs/2304.09542) (2023) | n = 58, 20 candidates each | before, set aside | 13 better, 14 worse. First 5: +1.7 points [-9 to +11]. Only a change of about 27 points would have shown | **No verdict.** Not built |
| R10 | Re-score results with hand-written rules | Our own idea | n = 61 and 101 known-answer questions | none | Repaired a badly shortened question (first 7: 36 to 48 of 61). Spoiled a good one (first 3: 66 to 53 of 101, p = 0.004) | **Dropped** |
| R11 | Give some types of memory a bonus or a penalty | Practice | n = 61 and 101 | not proven; none for the bonus | Bonus: at most 2 of 101 answers changed. Penalty on the type that crowds the top: 38 to 36 of 61 | **Dropped** |
| R12 | Expand the question, with words from the first results or with an invented answer (C31) | [Relevance models](https://doi.org/10.1145/383952.383972) (2001), [HyDE](https://arxiv.org/abs/2212.10496) (2022) | n = 58 | before | Words from first results: 11 better, 31 worse (p = 0.003). Invented answer alone: first 5 fell from 31 to 17. Added to the question: 31 to 32 | **Dropped** |
| R13 | Use the most recent text as the question (F2) | "The situation is the query" | n = 46, 36 and 27, at three cutting points | before | No better than a random passage of the same length from the same document: 0.9 to 3.9 points worse. 0 of 12 comparisons in favour | **Dropped** |
| R14 | Cut a long question into passages and keep the best score (C33) | Passage search | n = 58 | before, set aside | First 5: 53% to 64%. It did not survive the correction for many comparisons | **Open lead** |
| R15 | Search with the running conversation, without being asked (C22, E15, E18, C24) | "The situation is the query" | n = 60 conversation windows | before for the scrambled text; none for the rest | There is a signal: real text beat the same words in scrambled order. But when only lessons were searched, three of them took the first place in 30 of the 60 windows | **No verdict** on usefulness. S1 is the later version |
| R16 | Which memories ever come back in daily use? (S0) | Our own log | 189 real recalls, 1,238 results, four months | none | Returned at least once: 49% of the notes the assistant keeps by hand, 9% of dreams, 4% of decisions, 2.7% of lessons saved at the end of a session | **Measured only** |

### Indexing

| # | Idea | Where it came from | How we tested it | Pass mark written | Result | What we did |
|---|---|---|---|---|---|---|
| I1 | Put the full text into the meaning index, not only the summary (C16, C26, E21) | Practice | n = 101 | none for the 101 | Meaning search alone, first 7: 50 to 65 (p = 0.0007). Joined with word search: 73 and 73 | **Dropped.** Our word search already reads the full text. If you have meaning search only, do it |
| I2 | Keep two vectors for each memory, best score wins (C26) | Our own idea: the summary holds the lesson, the full text holds the occasion | n = 58 | before | Against the full-text vector: 3 better, 28 worse, in small steps | **Dropped** |
| I3 | Weigh title, summary and body differently, or index summaries only (C36, C37) | [BM25F](https://doi.org/10.1145/1031171.1031181) (2004) | 192 settings on memories with and without a body; then n = 58 | before; set aside for summaries only | No setting beat the plain index on both kinds. Summaries only: 17 better, 37 worse (p = 0.009) | **Dropped** |
| I4 | Match whole words, not three-letter pieces (E22, A1) | A fault seen in daily use | Six words, then n = 20 | none for the fault; before for the repair | "hive" had matched inside "archive": 98 of 136 hits were false, then 0 of 38. Across six words, 4% to 94% were false | **Adopted** as a repair. No gain in recall was shown |

### Cues and triggers

| # | Idea | Where it came from | How we tested it | Pass mark written | Result | What we did |
|---|---|---|---|---|---|---|
| Q1 | Add a sentence "when this applies" to each memory (C14, C16, F-C4-5) | [Cues work if stored with the memory](https://doi.org/10.1037/h0026069) (1968), [doc2query](https://arxiv.org/abs/1904.08375) (2019) | n = 11 pairs, 200 scrambled sets as comparison | after a first look | The real sentences did better than 196 of the 200 scrambled sets (p = 0.025) | **Open lead.** In August we closed it by mistake |
| Q2 | Write that sentence from the live conversation, not later from the summary (F4) | [Two-stage memory](https://doi.org/10.1037/0033-295X.102.3.419) (1995) | n = 21 | before, set aside | Word search: 13 of 21 in the first 5, in every version | **No verdict.** The test could not have moved |
| Q3 | Add cue words to old memories, with a score bonus | [Available but not accessible](https://doi.org/10.1016/S0022-5371(66)80048-8) (1966) | n = 61, of which 30 held back | forecast only | All 61, first 3: 38 to 45. Held back: 19 to 21 of 30 (p = 0.63) | **No verdict**, though we first wrote "survives everything" |
| Q4 | Give every memory cue words (C26) | [Cue overload](https://doi.org/10.1037/0278-7393.1.4.442) (1975) | n = 91, 3,652 memories, 20 shuffles | before, set aside | As we had shipped it, without a score bonus: 50 to 52 of 91 against 51, and shuffled cues did about as well. With the bonus we had used before: 43, and 148 wrong memories pushed in | **Dropped.** The flooding is real. The version without a bonus could not have shown anything |
| Q5 | Rare or common cue words? | Cue overload again | n = 61, two experiments | forecast only | They disagree. Hits, first 3: 45 with rare words, 41 with common ones, within chance. Wrong memories let in: 24 against 59 (p = 0.0002) | **No verdict** on hits. Rare words let in less noise |
| Q6 | Take the cue words from the memory's own text by a rule | Keyword extraction | 90 words from 20 rephrased moments | none | Only 23% [15 to 33] of the words used in the moment occur in the memory | **Dropped.** Somebody who knows the situation must write them |
| Q7 | Take the cue words from the original conversation | Our own idea | n = 14 | before, set aside | 96% of the words were there. But so were 83% in random conversations of the same length | **No verdict.** The raw data are lost |
| Q8 | Is a memory still found when the moment is described in other words? | Practice | n = 20 rephrased moments | none | First 3: 0 of 20 [0 to 17%]. With the whole description, first 7: 6 of 20 against 1 on the August store, 4 against 1 in December (p = 0.25) | **Open problem.** Most rephrased questions still fail |
| Q9 | Rewrite the question to name the objects in hand | Our own idea | n = 20, then 30 unseen | not proven | 7 to 11 of 20 on questions the author could see. 19 to 19 of 30 on unseen ones | **No verdict.** The first gain did not repeat |

### Memory that speaks up

| # | Idea | Where it came from | How we tested it | Pass mark written | Result | What we did |
|---|---|---|---|---|---|---|
| S1 | A reminder that searches on every message and mostly stays silent (C42) | [Remembering at the right moment](https://doi.org/10.1037/0278-7393.16.4.717) (1990) | n = 100 real messages: rule chosen on 50, read once on the other 50. Two blind judges | before | Silent on 38 of 50, spoke on 12, called useful in 8 of 12: 67% [35 to 90]. The judges saw only the text it had searched with | **Built, and switched off** after a stricter second test. See S2 and [EVIDENCE.md](../docs/EVIDENCE.md) |
| S2 | Block work until an offered memory has been opened (C45) | [Public notes by parkerzhang-claude](https://github.com/parkerzhang-claude/parkerzhang-claude/blob/main/memory-notes.en.md) | n = 91 past moments at which the reminder would have spoken, and the same 91 with another moment's offer. Two blind judges saw what happened next | before | Reading it first would have improved the next step at **2 of 91** (2% [0 to 8]); with another moment's offer, 0. It would have misled at 6 of 91 (7% [2 to 14]) | **Dropped.** No gate, and the reminder is off |

### Links

| # | Idea | Where it came from | How we tested it | Pass mark written | Result | What we did |
|---|---|---|---|---|---|---|
| L1 | During recall, follow links written by hand (C40) | [Spreading activation](https://doi.org/10.1037/0033-295X.82.6.407) (1975) | n = 40 real moments, 105 added memories | before | Against simply showing the next results: -6.7 points [98.75%: -19.2 to +5.0] | **No verdict**, which is what our rule says when the mark is missed. We do not use it in recall. Links are still written |
| L2 | Follow links made automatically by similarity (C40) | The same; [HippoRAG 2](https://arxiv.org/abs/2502.14802) (2025) | The same moments, 120 added memories | before | +1.7 points [98.75%: -11.7 to +15.0] | **No verdict.** The links themselves were almost random at the time. Not followed |
| L3 | Use existing links as the answer key for search tests (C17) | Our own idea | 264 links, 941 dream pairs, 4,000 random pairs | none | Automatic links had been chosen by the same similarity we wanted to test. Dream pairs were no more alike than random pairs | **Dropped** |

### Dreams and consolidation

| # | Idea | Where it came from | How we tested it | Pass mark written | Result | What we did |
|---|---|---|---|---|---|---|
| D1 | At night, a model finds true connections between distant memories (C17-B) | Theories of sleep and memory ([1995](https://doi.org/10.1037/0033-295X.102.3.419), [2014](https://doi.org/10.1016/j.neuron.2013.12.025)) | n = 59 dreams, each cut down to one bare claim; decoys; 20 controls; two blind judges | before | Claim supported by its own two memories: 22% and 14%. By another dream's memories: 0% and 0%. Controls: 95% | **Dropped as a source of facts.** Each dream is now judged on waking; those that do not hold fade |
| D2 | Let dreams compete in ordinary recall (C40) | Our own habit | n = 40 real moments | before | Places taken by dreams were useful 4% of the time, other places 34%. Recall without dreams: +3.6 points [98.75%: -1.4 to +9.6] | **Dropped**, except for dreams that were kept |
| D3 | A stronger model dreams better (E27) | Practice | n = 12 pairs, three model sizes, one judge | before, set aside | Largest 4.12 of 5, middle 3.83, smallest 2.71. Largest over middle: +0.29 [-0.23 to +0.79] | **No verdict** between the two larger ones. The smallest was clearly worse |

### Forgetting and hiding

| # | Idea | Where it came from | How we tested it | Pass mark written | Result | What we did |
|---|---|---|---|---|---|---|
| F1 | Retire memories with a low importance score (C43) | [Sleep scales connections back](https://doi.org/10.1016/j.neuron.2013.12.025) (2014) | 1,230 retired memories put back into n = 80 real moments | before | They had been retired at 0.5, which only meant "never measured". Put back, they were useful in 38% of their places; the memories they pushed out, 30% | **Taken back.** 1,205 restored. The automatic tidy-up is off |
| F2 | Replace a retired memory with a one-sentence gist | Practice: summarise what you drop | 18 gists read | none | At least 4 were invented. The model had been shown the title only | **Repaired**, and off by default |
| F3 | A retired memory stays retired | We took it for granted | n = 18 | none | After the next sync between copies, 18 of 18 were active again | **Repaired** |
| F4 | Use the importance score to choose what the assistant reads at the start (C18) | Practice | 2,738 memories, four groups | none | 57.5% sat at the default score. The page read an old column: its top ten shared 0, 0, 1 and 3 entries with the current score | **Fault found.** A default is not a measurement |

### Changing one's mind

| # | Idea | Where it came from | How we tested it | Pass mark written | Result | What we did |
|---|---|---|---|---|---|---|
| M1 | When a view ends, keep it, with the date, the reason and what replaced it | [Stale facts in agent memory](https://arxiv.org/abs/2611.19752) (2026) | Not tested for benefit. We counted | none | 1 of 10,308 memories was marked as replaced. Of 13 memories that could be checked, 5 were out of date | **Adopted** on principle |
| M2 | When something ends, sweep every memory that names it (C47) | [Public notes by parkerzhang-claude](https://github.com/parkerzhang-claude/parkerzhang-claude/blob/main/memory-notes.en.md) | Five things that ended, five that did not, up to 20 memories each, two blind judges | before | 14 of 52 memories that named an ended thing would mislead: 27% [16 to 41]. Of those naming something still in use, 3 of 100 | **Adopted as a list** to judge by hand (`ct connect.py ended`), not as a fixed habit |

### Does it change behaviour?

| # | Idea | Where it came from | How we tested it | Pass mark written | Result | What we did |
|---|---|---|---|---|---|---|
| B1 | Learn it from old logs: did notes in the always-loaded index change what the assistant did? (C19, C21, F3) | [Habituation](https://doi.org/10.1016/j.nlm.2008.09.012): what is always there stops being noticed | 25 notes added to the index, 88 taken out | before, set aside | All 25 were written at the moment they were added, so there is no "before". Only a fall of 75% would have shown | **No verdict**, and none is possible from old logs |
| B2 | Would memory have prevented mistakes that really happened? (C23) | Our own error list | 9 mistakes, of which 4 had a lesson at the time | before, set aside | We reported that search missed all 4. The lessons had already been in front of the assistant | **Taken back** within a day |
| B3 | How much is left for something cleverer than search? (F5) | Our own plan | n = 58 | before, set aside | 8 of 58 were found by no cheap method, 14% [6 to 25] | **No verdict.** Our data could not set an upper limit |
| B4 | Does any of this make the work better? | The point of it all | **Not tested by us** | none | Others, on coding tasks: 11 of 12 pairings of model and memory system [did no better than no memory](https://arxiv.org/abs/2609.23570) | **Not checked** |

## The questions we used

- **Known-answer questions.** 58 to 61 passages from the assistant's own instruction files (its skills) that cite a memory, with its name taken out. They come from 28 documents and point to about 35 memories. All of those memories have long texts, which flatters word search. Twenty more are moments in plain words, and twenty are the same moments in other words. Together 101. We used them many times.
- **Real moments.** 80 past moments when the assistant had stopped to ask its memory for help. Only memories that existed at that moment could be returned.
- **Real messages.** 100 messages from the person, whether or not anybody thought of memory. For S2, 91 others at which the reminder would have spoken.

The first tests, in early August, had only 11 pairs. **Every positive finding from those 11 pairs that we could test again on 58 failed to repeat.**

## Recall and search

### Whole description or rarest words (R1, R2, R3)

**Question.** The assistant writes one to three sentences about what is happening. Should the search use all of it?

**Pass mark, written before.** Replace the old method if the gain is at least 5 points and the interval excludes zero. For the second judging: "stands", "weaker than published" or "overturned", depending on the interval. The comparison on 101 questions had none.

**What happened.** Judged from the description, the gain was +12.8 points [98.75%: 5.9 to 19.6]. Then a colleague pointed out that the judges had seen exactly the text that the new method searches with. New judges saw what happened next. The gain shrank to +2.5 [-1.1 to +6.4]. By our own rule that is "weaker than published". The details are in [EVIDENCE.md](../docs/EVIDENCE.md).

On 101 known-answer questions, the old recall found 58 in the first 7. The whole question found 73 with the tuned mix of R5, and 65 the way we ship it. That was a copy of the store from August. On the December store it was 57 against 68 and 62. The reason is simple. A search for one rare word gives a few memories a huge score, and they push out everything else.

**Strongest doubt.** At those moments the assistant had really been shown the old method's results, so what it did next may lean towards them. Also, 61 of the 101 questions share many words with their answers. On the other 40, the gain was clear on the August store and not on the December one.

**Decision.** Search with the whole description. **About one result in seven helps with what comes next**, whichever method you choose.

### Words, meaning, and how to join them (R4 to R8)

**Question.** Is meaning search better than word search? Are both better than one?

**Pass mark, written before.** For joining: beat word search alone on a paired test, with weights chosen on other documents. The tuned mix passed. **Equal ranks, which we use, did not pass** in August (21 better, 19 worse). For tuned weights to replace equal ranks: the interval must exclude zero, and later a gain of 8 questions net. They failed both times, so equal ranks stayed.

**What happened.** Word search beat meaning search. Joined with weights of 0.6 and 0.4, they beat word search on rank (25 better, 9 worse, p = 0.009). In the first 5 the gain was 6 found and 1 lost, which alone is not certain (p = 0.125). Any weight from 0.5 to 0.8 on words did about as well.

**The sealed exam (C46).** Another model wrote 120 questions without being shown the search code. Each of 90 had one right memory. The other 30 were about things the memory had never recorded. An independent check found that the memory did hold an answer to 2 of those, and removed them. We had written the pass marks before any question existed. One number was adjusted when the 2 questions were removed, before any score was seen. We expected no change from part A and a fail in part B.

- **Part A.** Tuned weights would replace equal ranks if they won by at least 8 questions net, with p under 0.05. They won by none: 42 of 90 each.
- **Part B.** The remark would be printed if, on the second half, it marked at least 12 of the 14 questions without an answer, and at most 3 whose memory was found. It marked 14 and 4. That is a fail by one question. (With the 2 removed questions left in, it would have passed.) Then we looked at 40 real moments. The weakest best match there was 0.417. The line that failed was 0.426, so it would have marked at least one of them. The lower line that would have passed was 0.375, and it would never have spoken. It can tell another subject from ours. It cannot tell what we do not know.

**An extra look, not planned beforehand.** On the same 90 questions we ran each search alone. In the first 7, word search found 29, meaning search 37, both together 42. Against word search alone, joining gained 14 and lost 1 (p = 0.001). Against meaning search alone it gained 11 and lost 6 (p = 0.33).

**Strongest doubt.** The two sets of questions flatter different searches. The older ones share many words with their answers, and there word search alone did better than our join: 62 against 53 of 101 in the first 3, in December. The author of the sealed ones had been told to use everyday words, which hurts word search. Real questions lie somewhere between. The author also saw the right memory while writing, so these questions are easier than real ones. On the other hand, only one memory counted as right.

**Decision.** Both searches, joined by equal ranks. On fresh questions it was the best of the three, and it needs no tuning.

### Clever steps after the search (R9, R10, R11)

**Question.** Can a second step put the right memory higher?

**Pass mark.** Written before for the language model (it must beat word search on a paired test) and for the weight of a single rare word. The comparisons in R10 and the bonus in R11 had none. For the penalty in R11 we cannot show that it came first.

**What happened.** The language model ended level. Inside that tie, it gained on lessons and lost about as much on other types. Our own rules looked helpful for months, because they repaired damage done by the step before them. Once the question was whole, they did harm. We also halved the weight of a single rare word after a gain of 2 answers with none lost. That is two events (p = 0.5), and we said so then.

**Strongest doubt.** The test of the language model could see only very large effects. A model that may answer "nothing" is a different idea, and [others report gains with it](https://arxiv.org/abs/2610.38332).

**Decision.** No second step. If you want one, test it after a clean search, not after a broken one.

### Changing the question (R12, R13, R14)

**Question.** Can we search with something better than the question?

**Pass mark, written before.** Yes for all three. R14 missed its mark, and "open lead" is our later reading. The correction for many comparisons was added after the first run.

**What happened.** Expansion made things worse. Our questions were long already, and more words added noise. Recent text was no better than random text from the same document. One detail is worth keeping: the 400 characters just before the point of need did as well as the best window we had (69% and 69%). Being in the right place matters. Being recent does not.

**Strongest doubt.** "Recent" meant the paragraphs before a citation in an instruction file. It was not a live conversation.

**Decision.** No expansion. Nothing that searches with "the last hour". Cutting long questions into passages is a lead that anyone could test in an afternoon.

### Searching with the conversation itself (R15), and what really comes back (R16)

**Question.** If the search simply follows the conversation, what does it find? And what does recall return over months?

**Pass mark.** None for the first run of R15, nor for the count of 30 in 60 windows. Written before for its repaired controls, and for the log behind R16. The log passed: it covered 181 of 200 recalls, and a check of 20 random entries by hand found no error.

**What happened.** A search that follows the conversation finds related things, but nearly the same things every time. One lesson came first in 15 of 60 windows. In spaces with many dimensions, [some points are close to everything](https://jmlr.org/papers/v11/radovanovic10a.html). In daily use, we followed the memories that existed in early August. Of 519 lessons saved at the end of a session, 14 were returned at least once in four months.

**Strongest doubt.** The notes kept by hand are listed in an index that is always in view, so people ask about those topics. The log shows what came back, not what should have.

**Decision.** We watch the log. If you build a memory, **count which memories never come back**. It is cheap, and it was the most sobering number we have.

## Indexing

### Full text, two vectors, weights, whole words (I1 to I4)

**Question.** Does a richer index find more?

**Pass mark.** Written before for two vectors, for the weights, for a small first test of full text (n = 20, missed) and for the whole-word repair. The run on 101 questions had none, and neither had the decision to drop "summaries only". The whole-word fault was found by accident.

**What happened.** For meaning search alone, full text helps. Next to a word search that already reads the full text, it adds nothing we could see. Two vectors looked best on 11 pairs and came out behind on 58. The best score of two lifts every memory, not only the right one.

**Strongest doubt.** In August, 79% of our lessons had no text beyond their summary. For those, "full text" was the summary twice. All 58 target memories did have a full text, so the questions flatter methods that read it.

**Decision.** One vector from the summary, plus word search over everything, with whole words.

### Faults that sat underneath the experiments

Several tests measured a broken part. Look for these before you test anything:

- The one program that searched our word index failed on all 46 real documents we gave it, and turned each failure into "nothing found".
- About ten programs wrote to the search indexes. For months, nothing that the assistant could call read them.
- The meaning index still held retired memories: 2,023 of 4,935 vectors. The word index did not. The two were searching different stores.
- Each edit of a memory added a second copy of it to the word index.
- The vector model reads the first 256 word pieces and [silently drops the rest](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2).
- On Windows, the dreaming model received only the first line of its instructions. Test: 0 of 4 obeyed before the repair, 4 of 4 after.
- A closing tag typed wrongly let one field swallow the next. 169 memories carried the debris.

## Cues and triggers

### "When this applies" (Q1, Q2)

**Question.** Memories are written after the event, in the words of the lesson. The need comes in the words of the moment. Does one sentence about the moment make a memory easier to find?

**Pass mark.** Written before for our first test and for Q2; for the second test of Q1, after a first look. Our first one asked for a hit rate of 110%, so it could not be reached. The second: beat 95 of every 100 scrambled sets. That test was specified for the index of summaries. When we wrote it, we had already seen the real score, and that it beat 20 scrambled sets out of 20.

**What happened.** In August we read the result from another index, found nothing, and declared the idea dead. In December we ran the test that had been specified. The real sentences scored 0.1625 (mean of 1 divided by the rank). A scrambled set needed 0.1508 to be among the best 5%.

**Strongest doubt.** 11 pairs, 8 memories, one author. Our findings at that size have usually failed to repeat.

**Decision.** An open lead, and in our view the best one here. By our estimate you need about 65 pairs to see a strong effect and about 234 to see a modest one.

### Cue words (Q3 to Q7)

**Question.** Can a few extra words, attached to a memory, lead to it?

**Pass mark.** Written before for Q4: beat 95% of shuffled cue tables, and break no more than 4 of 91 answers. One version passed, by one question; see [below](#where-we-set-our-own-rule-aside). Q7 had a mark and passed it. A control that we added afterwards showed that the mark was worth nothing. Q3 and Q5 had written forecasts, but no mark for success. Q6 had none.

**What happened.** The person suggested three cue words for every memory. We gave them to all 3,652. A cue that only lets a memory into the pool changed nothing, and shuffled cues did the same. A cue that adds score flooded the results. Cues that the assistant wrote for 48 memories rescued one question.

In December, with a clean question and a score bonus, the cue words we already had lifted the first 7 from 68 to between 73 and 75 of 101. None of 20 shuffles passed 70. We chose the bonus after seeing four values (p = 0.06), so this is a lead only. Two cue words or three? The difference was three answers of 61 (p = 0.25), so we do not know.

**Strongest doubt.** All our cues were added afterwards. An experiment from [1968](https://doi.org/10.1037/h0026069) found that a cue helps only if it was there when the memory was formed. In Q3, 17 of the 30 held-back questions asked for a memory that was also in the other half.

**Decision.** No cue words in search today. In August we decided to write cues at the moment a memory is formed. We have not built that.

### Other words for the same moment (Q8, Q9)

**Question.** Describe the moment differently. Is the memory still found?

**Pass mark.** None for Q8. For Q9 we reported a forecast, but we cannot show that a mark was written first. In the second round, the unseen questions were rewritten without seeing the answers.

**What happened.** The old recall found 0 of 20 in the first 3. Part of that was the tool: with the whole question, the right memory moved up in 19 of 20 cases and down in none. But 14 to 16 of 20 still missed the first 7. Rewriting questions by a rule did nothing on questions that the author had not seen.

**Strongest doubt.** Twenty questions by one author. The rewriting test had a 10% chance of seeing a gain of 10 points.

**Decision.** Test your memory with other words before you trust it. A set of your own favourite phrases will flatter it.

## Memory that speaks up

### The reminder (S1)

**Question.** An assistant that has forgotten something does not know that it should look. Can the memory speak first, and stay silent often enough?

**Pass mark, written before.** Useful in at least 60% of the times it speaks, silent on at least half of the messages, and speaking on at least a third of the messages where it had something useful.

**What happened.** It passed all three: 67%, 38 of 50, and 8 of 18. The rule was chosen on the first half only.

**Strongest doubt.** Twelve cases. And the judges saw only the text that the reminder searches with, which is the mistake we found in R1. [One study](https://arxiv.org/abs/2602.01146) raised a similarity threshold until nothing leaked into the wrong topic. It then missed 97% of the useful memories.

**Decision.** It is included and switched off. The stricter test, by what happened next, is S2. Do the same with your own before you let one speak.

### The gate (S2)

**Question.** "Not found" and "offered, but never opened" are different faults. Would opening an offered memory first have made the next step better? The distinction and the idea of a gate are from parkerzhang-claude.

**Pass mark, written before.** At least 20% of the real offers would have helped, at most 5% of the decoys, and at most 10% of the real offers would have misled. We expected 8 to 15%, a fail.

**What happened.** At 2 of 91 moments the next step would have been better. At 6, acting on the offer would have sent the assistant wrong. The 91 are all the moments we could find where the reminder would have spoken and the assistant then went to work. Decoys scored 0. The judges agreed on 98% of the cards (kappa 0.56, because a yes was so rare).

Our reading: what comes up unasked is mostly on the right subject, and already known or found a step later at no cost.

**Strongest doubt.** The question was strict. A judge had to be able to name the step that would have changed. The judges also had the assistant's standing notes loaded, so they were not completely blind. And it is one assistant with a long memory already in view. At 7 of the 91, the message had not been typed by a person; without them it is 2 of 84. It says nothing about looking on purpose. There, about one result in seven helped (R1), but that was a softer question.

**Decision.** No gate. The reminder of S1 is switched off, because this is the fair version of its test.

## Links

### Following links during recall (L1, L2, L3)

**Question.** When a memory is found, are its neighbours better than the next search results?

**Pass mark, written before.** At least 10 points better, interval excluding zero. Anything else: no decision. None for L3, which was a measurement.

**What happened.** Neither kind of link passed. For links written by hand the estimate is below zero, with a wide interval.

**Strongest doubt.** For the automatic links it is a serious one. A nightly job had lost its search library and made nearly random links for four months. Of 69,091 links, 96% were below our own limit for similarity. **So L2 tested broken links.** The repair came later. For the hand-written links, 40 moments can show only large effects.

Others find a similar pattern with sound links. In one matched test, a graph [raised the evidence found](https://arxiv.org/abs/2608.27925) from 79.7% to 84.5%, and the quality of the answers did not measurably change.

**Decision.** Recall does not follow links. We still write them, with a reason, for reading and for telling what replaced what.

## Dreams and consolidation

### Are dreams true? (D1, D2)

**Question.** The model always finds a connection. Is it real, or would it [fit anybody, like a horoscope](https://doi.org/10.1037/h0059240)?

**Pass mark, written before.** Real dreams must beat decoys by at least 25 points, for both judges. For D2: dreams leave recall if, at worst, that costs less than 3 points.

**What happened.** The differences were 22 [12 to 34] and 14 [5 to 24]. That is a fail. Decoys never held, so dreams are not horoscopes. Most are simply not supported by the memories they came from. Dreams about dreams did no worse than first dreams (6 of 31 and 7 of 28 for one judge).

**Strongest doubt.** It tests whether a claim follows from its sources. It does not test whether a dream is useful to have. The biology is no strong argument either: in a [preregistered study of 398 people](https://doi.org/10.1037/xlm0001610), sleep did not change memory overall.

**Decision.** Dreams are judged one by one on waking, with a decoy among them. They are never deleted. If your system writes generated text into its own memory, **check that text before it competes with the rest**.

### Who dreams, and how (D3)

**Question.** Does the largest model earn its place?

**Pass mark, written before.** The middle model replaces the largest if it is at most 0.25 behind and clearly faster.

**What happened.** It was 0.29 behind, so the rule kept the largest. If we draw the 12 pairs again at random, the rule flips 45% of the time. The largest model was also the less faithful one: 4 of its 12 dreams scored 3 or lower for staying with the sources, against 1. None of the three ever said "no connection" (0 of 36).

**Strongest doubt.** One judge and 12 pairs.

**Decision.** The largest model still dreams. That is a habit, not a finding.

## Forgetting and hiding

### The importance score and the tidy-up (F1 to F4)

**Question.** Can a score decide what may fade?

**Pass mark, written before**, for bringing memories back: they must be useful at least as often as those they push out, minus 5 points, and the total must not fall by more than 3 points.

**What happened.** They passed. The total went from 45.9% to 46.1%, which means "no harm", not "better". The score itself was the fault. Its default was 0.5, and the tidy-up read 0.5 as "not important".

**Strongest doubt.** Only 46 places changed. By our estimate, a difference below about 25 points could easily be missed.

**Decision.** The tidy-up is off by default. Three rules we would give anyone: a missing score means keep; never delete; and after a sync, check that what you retired is still retired.

## Changing one's mind

### Old views and endings (M1, M2)

**Question.** How should a memory hold something that used to be true?

**Pass mark.** None for M1. It was a decision, not a test.

**What happened.** We had corrected memories by writing over them. The system could not say what it used to believe, or why it had stopped. Now an ended view keeps its date, its reason and its successor. Published tests support the need: a plain vector search [put an outdated version first](https://arxiv.org/abs/2611.19752) in 53% of cases.

**Strongest doubt.** We have not shown that marking helps us. Five of 13 is far too few for a rate.

**Decision.** In use. The next question is whether one ending should start a search for everything else that names it. The finding that started it is from parkerzhang-claude.

**Pass mark for C47, written before.** At least half of the flagged memories would mislead, at least 20 in all, and at least 25 points more than among the controls. We expected 30 to 50% of the flagged ones and 5% of the controls.

**What happened.** 14 of 52 flagged memories would mislead, and 3 of 100 controls: 27% against 3%, which is 23.9 points. That is a clear difference, and it is below all three marks. How much an ending leaves behind depends on what ended: all 3 memories about a replaced model misled, 7 of 20 about a project that was no longer ours, but only 2 of 20 about a retired service. Most memories that name an ended thing are dated records of what happened, and those do no harm.

**Strongest doubt.** Three of the five endings had only 3 to 5 memories. The two judges agreed on every one of 152 cards. We checked that neither had seen the other's file, but both had the assistant's standing notes loaded, which hold some of the answers.

**Decision.** A command that lists them, nearest first, and changes nothing. We read all 17 (the 14, and the 3 among the controls) and marked each old view as ended, with what replaced it.

## Does it change behaviour?

### Looking back does not work (B1, B2, B3)

**Question.** Everything above asks whether the right memory was found. Did it change what the assistant did?

**Pass mark, written before.** Yes for F3, C23 and F5. But none of the three verdicts comes from the mark. For C23 and F5 it comes from a later check. For F3, the plan itself had said that the notes added could not be tested.

**What happened.** Old logs cannot tell. A note enters the index at the moment it is written, so nothing can be compared with a time before. A group of 86 notes had left the index in one single tidy-up. That is one event, not 86.

One small observation still guides us. Of 9 real mistakes, 5 had no lesson yet when they happened. No search could have helped there. Five of 9 is 56% [21 to 86], so do not build on the number.

**Strongest doubt.** "Not possible from old logs" is not "no effect".

**Decision.** Only a forward test will do: let a coin decide when the memory may speak, and compare. Others have started. In one careful paired test of a simple reminder, [47 of 98 tasks were solved with it and 48 without](https://arxiv.org/abs/2611.19359).

## Tests that could not have failed

We made many of these. When we read the 126 planned checks for one design, only 71 could have returned bad news. A test that cannot fail is worse than none, because it looks like knowledge. Of the first 19 we listed, 2 were caught by their own author.

| The pattern | Our example | What would have caught it |
|---|---|---|
| The answer is in the question | A dream names its own two memories. Counting shared words told real pairs from false ones by 77 points, against a pass mark of 25. No judge was needed | Run the test with the simplest possible method first. If that passes, the test is broken |
| The part under test is not connected | Cue words could let a memory in but gave it no score. Not one answer changed | Shuffle the treatment. If shuffled does as well as real, nothing is being measured |
| The pass mark cannot be reached | "At least twice as good as before", when before was 55% | Put the best and the worst possible result into your rule |
| The comparison group is empty | We predicted a difference for memories without a full text. None of the 58 was one | Count both groups before you run |
| One comparison is taken for a distribution | One scrambled set gave "+18 points". Twenty sets showed that this was luck | Many shuffles, never one |
| The measure moves for any reason | 96% of the useful words were in the right conversation. So were 83% in a random one | Give each treatment a random twin of the same size |
| The rule does not know good from bad | A stop rule asked only for "p below 0.05". A clear loss satisfied it | Write the direction into the rule |
| Nobody reads the alarm | A test had seven conditions that made it invalid. The code printed them and ignored them | Break one on purpose and see whether the test stops |
| The threshold lets everything through | Our recall refused results below a score. It refused 0 of 25 | Report how often each filter says no |

## Where we set our own rule aside

A rule written first is only worth something if you say when you did not follow it. Most of our departures are more careful than the rule was. They are still departures.

| # | What the rule said | What we wrote instead, and why |
|---|---|---|
| R5 | A mix must beat word search alone. The tuned mix did, equal ranks did not | We use equal ranks. The tuned mix was no better in two later tests |
| Q4 | One version passed, 52 of 91 against 51, and lost no earlier answer: use it everywhere | Not rolled out. We kept its cues for 48 memories only. The gain was one question, and that version had been changed after we saw the first round |
| Q7 | Passed, 96% where 50% was asked: build it | No verdict. A random conversation, tried afterwards, did nearly as well |
| R9 | No gain: the idea dies | No verdict. The test could have shown only a very large gain |
| Q2 | No gain: the idea dies for search | No verdict. The test could not have moved |
| R14 | No version passed: the method has no usable form | Open lead, because the direction was right |
| R4 | The mark was about something else: if word search finds more than half of what meaning search missed, no new part is needed. It found 14 of 36 | Adopted, both together, on R5, R7 and an unplanned look |
| I3 | If the weights fail, index summaries only | We dropped that too. A comparison from the same day showed a loss, and we took it seriously only in December |
| D3 | Keep the largest model | We keep it, but we call it no verdict. Drawing the pairs again would flip the rule 45% of the time |
| B1 | If notes are used less once they leave the index, then being in it helps | No verdict. That comparison had no usable control group. For notes added there was no "before", as the plan itself had said |
| B2 | The gap is real | Taken back. The lessons had already been in view |
| B3 | More than 5% is left, so there is something to look for | No verdict. The count assumed a repair that we did not ship. Counted closer to what we ship, it is 6 of 58, and the interval goes below 5% |

Until 23 December we also called L1 "dropped". Its rule said "no decision", and the table now says so.

## Results we took back

| What we had said | What misled us | What stands now |
|---|---|---|
| Whole-description search is far better: 45% against 32% | The judges saw only the text that one method searched with | +2.5 points, not certain (R1) |
| Very short questions win: first place 3% to 82% | We picked the words knowing the answer | The version you can really build was worse (R2) |
| "When this applies" is dead | We read the result from the wrong index | An open lead on 11 pairs (Q1) |
| Our cue experiment is a positive result about cues added later | One question won, and a gap smaller than the noise | Flooding is real; the rest shows nothing (Q4) |
| Rare cue words cause 95% of the wrong results | 96.6% of all cues in that test were rare | Rare words let in fewer wrong memories (Q5) |
| Rephrased questions find nothing at all | The search was broken as well as the wording | 4 to 6 of 20 in the first 7. Still poor (Q8) |
| Search missed the lesson in 4 of 4 real mistakes | The lessons were already on the screen | Nothing. Withdrawn (B2) |
| Two vectors are the best index | The best average of three, on 11 pairs | Worse on 58 (I2) |
| Naming the objects in hand makes a good question | The author could see the test questions | No gain on unseen ones (Q9) |
| Adding full text pushes a memory away from general questions (p = 0.006) | 11 pairs again | p = 0.058 on 58 pairs, not established |
| Recent text finds fewer lessons than chance | 18% against 21%, on 60 cases | No difference shown (p = 0.75) |

Three habits explain most of this list. We read a result that used the answer as if it were a method. We tested a new part on top of a broken one. And we wrote "dead" where the truth was "too small to see".

## Not checked yet

- **Does any of it make the work better?** The most important question. S2 asks it on paper, and for the reminder only. A real answer needs a memory held back at random, and a comparison.
- **Cues or "when this applies", written while the memory is being formed.** Every cue we tested came later.
- **Automatic links after the repair**, and links that say "this replaces that".
- **Crowding.** In people, [similar items disturb each other](https://doi.org/10.1111/cogs.70210) even if nobody linked them. Does recall get worse as near copies pile up?
- **Repeated summarising.** In [one study of 24 people](https://doi.org/10.1162/JOCN.a.2592), more replay went with more gist and less memory for the source. Does each night cost us the who and the where?
- **Dates in the ranking.** For facts that change, sorting the top results by date [put the current fact first far more often in a published test](https://arxiv.org/abs/2611.19752), although one of the two models that read the results then answered worse. We show the date and do not rank by it.
- **Other moments to speak up:** after an error, after a tool returns, when the topic changes.
- **Confidence.** People [misjudge what they will remember](https://doi.org/10.1037/xlm0001679). Is a memory marked "certain" more often right?
- **Does a note that is always in view stop being noticed?** It needs a forward test.
- **Anything but English.** The vector model knows English only. We have also seen one store and one assistant, no more.

If you test one of these, or find that we are wrong, please tell us.
