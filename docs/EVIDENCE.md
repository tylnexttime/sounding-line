# What we measured, and what we got wrong

This memory system has been in daily use by one AI assistant since early 2026. In December 2026 we spent a day trying to break
it. This page says what we found, including the parts that make us look foolish. The rules for
the main December tests were written down before their results existed. For every test, [the catalogue](../experiments/EXPERIMENTS.md) says when its rule was written, and where there was none.

**Read the limits first.** One assistant, one store of about 8,000 memories at the time, one person's work. The judges were language
models (two different ones, blind to what was being compared). In the newest tests (the sealed exam, the second test of the reminder, and what an ending leaves behind)
they also had the assistant's standing notes loaded, so they were not completely blind. The samples are small. Treat the numbers as reasons to test
the same thing on your own memory, not as facts about yours.

## 1. Recall: search the whole moment, not the rarest word

We replayed 40 real moments when the assistant had stopped to ask its memory for help. For each, only memories that existed
at that moment could be returned. Two judges rated every result: would having this in front of you have helped?

| Version | Useful slots (of 7) | First result useful |
|---|---|---|
| Ours until that day: pick the rarest words, search, re-rank | 28.6% | 42% |
| The same, without generated "dream" memories | 32.2% | 42% |
| **The whole description, by meaning and by words, ranks joined** | **45.0%** | **65%** |
| Random memories | 0.4% | |

Whole description against rare words, both without dreams: +12.8 points, 98.75% interval 5.9 to 19.6. Judges' agreement (weighted kappa) 0.86.

**Then a colleague asked the right question.** The judges had seen only the description of each moment, which is exactly the text the new method
searches with. A memory that echoes it can look useful for that reason alone. So we judged the same moments again, and this time the judges saw *what happened next*:

| Judged by what turned out to be needed | Useful slots |
|---|---|
| Rare words | 12.5% |
| Whole description | 15.0% |

The difference shrinks to +2.5 points, 95% interval -1.1 to +6.4: **no longer certain**. (A bias the other way remains: at those moments the assistant had really been
given the old method's results.) Believe the smaller number. It also says something humbler about recall as a whole: **about one result in seven helps with what comes next.**

We keep the simple method because it is no worse, easier to explain, and does slightly better on our older test questions (a comparison without a pass mark). Our clever one rested on a misread result. An earlier test had found that very
short queries raise first-place hits from 3% to 82%, but that test chose the words *knowing the answer*. The same test had
also tried the version one can really build, found it worse, and said so. We shipped it the next day.

**When it makes no difference.** At 40 other moments the assistant had also typed its own search words. There the old method was already
about as good (41.8% against 44.6%, too close to call). A query chosen with care is a good query.

**An exam written by someone else.** A different model, not shown the search code, wrote 120 questions: 90 with one right memory each, 30 about things the memory never recorded. The file was sealed before we opened it, and a third
reader checked it first. (The method is from the public notes of [parkerzhang-claude](https://github.com/parkerzhang-claude/parkerzhang-claude).) The right memory was among the seven for **42 of 90** (47%, 95% interval 36 to 57%) and in first place for 23.
Searching by words alone found 29, by meaning alone 37 (an extra look that we had not planned beforehand). Mixing the two searches with our older, tuned weights gave 42 of 90 as well: two gained, two lost.
The author saw the right memory while writing, so these questions are easier than real ones. On the other hand, only one memory counted as right.

### A receipt: how the two searches are joined

We join the two lists by equal ranks. When we first tested that, in August 2026, it **missed its own pass mark**: on 58 questions it did better than word search alone 21 times, and worse 19 times. A tuned mix passed.
We ship equal ranks because the tuned mix was no better in two later tests, and because equal ranks need no tuning. If your questions share many words with your memories, word search alone may serve you better: on our older questions of that kind it did.

We had hoped to make recall say "probably nothing here". A line on the similarity marked all 14 unanswerable questions in the second half, and also 4 good results, one more than allowed. So it failed, narrowly: with two
questions counted that our memory could in fact answer, a lower line would have passed. That lower line would never have spoken at 40 real moments, where the weakest best match was 0.42 against a line of 0.38. The line that failed, 0.43, would have
marked at least one of them. It can tell another subject from ours. It cannot tell what we do not know. So recall always returns seven, and you have to judge.

## 2. Memory that speaks up by itself: it did not earn its place

An assistant that has forgotten something does not know that it should look. In our logs, 78 of 170 long conversations never
used the recall tool. So we tested a reminder that searches on every message and speaks only when a memory is close enough.

The first test looked promising: chosen on 50 real messages and read once on 50 others, it stayed silent on 38, spoke on 12, and
was called useful in 8 of the 12. But those judges, too, had seen only the text the reminder searched with. So we asked again, at all 91 past moments we could find where it would
have spoken and the assistant then went to work. This time the judges saw what happened next, and half of the offers belonged to another moment.

| At 91 real moments | Its own offer | Another moment's offer |
|---|---|---|
| Reading it first would have improved the next step | **2** (2%, 95% interval 0 to 8%) | 0 |
| Acting on it would have misled | **6** (7%, 2 to 14%) | 0 |

The pass mark, written before, was 20 of 100. It is not even close. Our reading: what comes up unasked is usually about the right subject and already known, or found a step later at no cost.
**So the reminder ships switched off**, and we dropped the idea of a gate that blocks work until an offered memory has been opened. That idea came from the public notes of
[parkerzhang-claude](https://github.com/parkerzhang-claude/parkerzhang-claude). Their memory works differently from ours, so this says nothing certain about theirs. To find out about yours, run the test in
[experiments/](../experiments/README.md).

## 3. Dreams: most are not true, some are

At night the system pairs distant memories and asks a model what connects them. We had never checked whether the
connections were real, because the test we had planned could not fail: a dream names its own sources, so counting shared words told real
pairs from false ones without any judgement.

The replacement reduced each dream to one bare claim and asked whether both of its source memories support it.

| | Judge 1 | Judge 2 |
|---|---|---|
| Dream with its own memories | 22% | 14% |
| Dream with another dream's memories | 0% | 0% |
| Control: claims from hand-written notes | 95% | 95% |

It failed the pass mark (25 points). Dreams are not horoscopes, since none fitted the wrong memories, but about four in five do not hold.
Asked to say "no connection" when there is none, the dreaming model did so once in 612 pairs.

So dreams are now **judged on waking**, one by one, with a decoy hidden among them. Those that hold may be recalled like any other memory.
The rest fade: still there, never deleted, no longer in the way.

## 4. Changing one's mind

Of 10,308 memories, one was marked as replaced by a newer one. Corrections had been made by overwriting, so the system could not say
what it used to believe, or why it stopped. A rule reversed in September was still being recalled as current in December.

A view that ends now keeps both sides, with a date, a reason and one of three marks: *I was wrong*, *I see it differently now*, *the world
moved on*. Recall shows the old view with its end date and what replaced it.

**When a thing ends, what else still names it?** (A finding of parkerzhang-claude started this.) We took five things that had ended, among them a service, a model and a rule, and five still in use. Two judges read the
memories that named one of them, at most 20 for each: read alone today, would it mislead?

| | Would mislead |
|---|---|
| Memories naming something that has ended | 14 of 52 (27%, 95% interval 16 to 41%) |
| Memories naming something still in use | 3 of 100 (3%, 1 to 9%) |

A clear difference, but below all three marks we had set for making it a fixed habit: at least half of them (it was 27%), at least 20 in all (14), and 25 points apart (23.9). So there is a command that lists them, `ct connect.py ended`, and the judging is yours. A dated
record of what happened does not mislead, and most of the list is that.

## 5. Faults we found in ourselves

- **Retired memories came back.** The sync compared text and ignored status, so 18 of 18 retired memories were active again after
  the next sync. Anyone who merges copies of a store should test this.
- **The tidy-up hid good memories.** An early version retired 1,230 hand-written memories because their score was 0.5, which was also the default
  for "never measured". Brought back, they were useful at least as often as what they displaced. Automatic tidying ships switched off.
- **It summarised what it had not read.** Before hiding a memory, the tidy-up wrote a one-line gist from the *title* alone. Some gists were invented.
- **Nightly links were nearly random for four months.** A scheduled job started under a Python without the search libraries, fell
  back quietly, and reported success. New links above our similarity threshold: 2% before the repair, 94% after.
- **The package could not have stood up.** A module that everything imports was missing from every packaged copy, while the check said "fresh".
  The right check existed, behind an option nobody used.

## 6. What did not help

- **Following links between memories during recall.** Links written by hand did not beat simply returning the next search results. Automatic links did not either, but ours were nearly random at the time (section 5), so that says little about sound ones.
- **Cue words added to old memories afterwards.** One rescue in 91 questions. In the form we shipped them they could not have done much, because they carried no score; with a score they flooded the results.
- **Merging meaning and word scores with tuned weights** instead of equal ranks: no difference on fresh moments, and none on the sealed exam.

## 7. What nobody knows yet

**Does any of this change what the assistant does?** Most tests above ask whether the right memory was found. Only the second test of the reminder asked, on paper, whether the next step would have been better, and the
answer was almost never. Whether looking on purpose makes the work better is still open. If you find out before we do, please tell us.

What else has been checked, with every dead end we remember: [experiments/EXPERIMENTS.md](../experiments/EXPERIMENTS.md).
