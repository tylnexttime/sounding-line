# What we measured, and what we got wrong

This memory system has been in daily use by one AI assistant since early 2026. In December 2026 we spent a day trying to break
it. This page says what we found, including the parts that make us look foolish. Every rule for passing or failing was
written down before the results existed.

**Read the limits first.** One assistant, one store of about 8,000 memories at the time, one person's work. The judges were language
models (two different ones, blind to what was being compared). The samples are small. Treat the numbers as reasons to test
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

We keep the simple method because it is no worse, easier to explain, and does slightly better on our older test questions. Our clever one rested on a misread result. An earlier test had found that very
short queries raise first-place hits from 3% to 82%, but that test chose the words *knowing the answer*. The same test had
also tried the version one can really build, found it worse, and said so. We shipped it the next day.

**When it makes no difference.** At 40 other moments the assistant had also typed its own search words. There the old method was already
about as good (41.8% against 44.6%, too close to call). A query chosen with care is a good query.

## 2. Memory that speaks up by itself: promising, not proven

An assistant that has forgotten something does not know that it should look. In our logs, 78 of 170 long conversations never
used the recall tool. So we tested a reminder that searches on every message and speaks only when a memory is close enough.

The rule was chosen on 50 real messages and read once on 50 others. It stayed silent on 38, spoke on 12, and was useful in 8 of the 12
(67%; the 95% interval runs from 35% to 90%). That is enough to build and too little to trust. **It ships in shadow mode**: it writes
down what it would have said and shows nothing. Judge your own log before you switch it on, **and
judge it by what happened next**: these judges, too, had seen only the text the reminder searched with, so 8 of 12 may flatter it.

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

- **Following links between memories during recall**, either automatic ones or links written by hand. Neither beat simply returning the next search results.
- **Cue words added to old memories afterwards.** One rescue in 91 questions.
- **Merging meaning and word scores with tuned weights** instead of equal ranks: no difference we could detect on fresh moments.

## 7. What nobody knows yet

**Does any of this change what the assistant does?** Every test above asks whether the right memory was found. None asks whether the work
got better. The reminder makes that test possible: hold it back at random, and compare. If you run it before we do, please tell us.
