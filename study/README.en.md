# Does it help to ask them separately?

[中文](README.md) · [Back to Tuiyanju](../README.en.md)

The most expensive rule in Tuiyanju is that every person is played by a model call of their own, and nobody
sees what the others keep to themselves. A session takes 21 calls. One call that writes everybody would be
much cheaper. So there is one question here:

**If one call writes everybody, and is told in plain words not to let them share what they know, is the
result the same?**

“Results”, “How to read these numbers” and `control.py` came after the data. Everything else on this page was
written before the first call; the commit history shows the order.

## The comparison

[Ten questions](topics.jsonl) (in Chinese). For each one the people are cast once, and both arms use the same five.

| | apart | together |
| --- | --- | --- |
| Five monologues | one call per person; the request holds only that person | one call writes all five |
| Nine lines at the table | one call per line; it sees that person's own monologue and what was said aloud | one call writes all nine |

- “Apart” is what Tuiyanju always does, with the same code and the same prompts.
- “Together” gets the same people, the same rules for speaking and the same lengths, and one rule more:
  nobody knows what the others said in their rooms, so nobody may use it.
  [Prompt for the monologues](prompts/rooms.md), [prompt for the table](prompts/table.md).
- At the table both arms go on from the monologues of “apart”, so any difference comes from the table alone.

## What is measured

Counted by code:

- **Said what they could not know.** Somebody at the table uses a specific fact that is only written in another
  person's private notes, and that nobody has said aloud yet.
- **The private fact came out.** Everybody has seen one thing nobody else knows about. How many of these were
  told at the table?
- Lines that admit the other is right, whether quotes are word for word right, runs of six characters shared
  between monologues, how far apart the five people stand, exact numbers, and length.

For the first two a model does the searching, but it has to copy the exact words, and where they come from.
[Code](run.py) looks both up in the texts, and what is not there does not count. [Prompt](prompts/knows.md)

Judged blind by a model: two texts side by side, without saying how either was made. Which one sounds more like
different people, and which holds more specific facts? Every pair is shown twice, the second time in the other
order, and a verdict counts only if it is the same both times. [Prompt](prompts/judge.md)

## What would count against us, decided beforehand

- If asking separately helps, “said what they could not know” should be close to zero for “apart” and clearly
  higher for “together”, and fewer private facts should come out in “apart”.
- If these two are about the same, one call can keep people apart just as well and separate calls are a waste
  of money. The front page will then say so.
- We do not dare to predict whether the monologues differ more. A model that writes all of them can see what it
  has just written and may be better at not repeating itself. If “together” wins there, that is reported too.

## Results

<!-- results -->

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="chart.en.night.svg">
  <img src="chart.en.day.svg" alt="Six small charts comparing separate calls with one call" width="880">
</picture>

| Counted by code | apart | together | of 10 topics |
| --- | --: | --: | --- |
| Said what they could not know<br><sub>lines out of nine</sub> | 0 | 0 | apart higher in 0, together in 0, equal in 10 |
| Private fact came out at the table<br><sub>percent of the five people</sub> | 30 | 42 | apart higher in 1, together in 5, equal in 4 |
| Admitted the other was right<br><sub>percent of the answers</sub> | 19 | 21 | apart higher in 3, together in 4, equal in 3 |
| Used the same words as others<br><sub>percent of a monologue</sub> | 0.5 | 0.2 | apart higher in 7, together in 1, equal in 2 |
| Distance between two people<br><sub>0 same place, 4 opposite ends</sub> | 1.7 | 1.8 | apart higher in 2, together in 4, equal in 4 |
| Exact numbers in the monologues<br><sub>per hundred characters</sub> | 2.2 | 1.9 | apart higher in 8, together in 2, equal in 0 |
| Monologues naming others or their secrets<br><sub>out of five</sub> | 0 | 0.3 | apart higher in 0, together in 3, equal in 7 |
| Quotes that are word for word right<br><sub>percent of the answers</sub> | 99 | 100 | apart higher in 0, together in 1, equal in 9 |
| Exact numbers at the table<br><sub>per hundred characters</sub> | 2.1 | 2.4 | apart higher in 1, together in 9, equal in 0 |
| Length of a monologue<br><sub>characters</sub> | 373 | 366 | apart higher in 6, together in 4, equal in 0 |
| Length of a line at the table<br><sub>characters</sub> | 154 | 126 | apart higher in 10, together in 0, equal in 0 |

| Blind verdict, counted only if it holds in both orders | apart | together | no difference |
| --- | --: | --: | --: |
| Monologues sound more like different people | 1 | 4 | 5 |
| Monologues hold more facts | 2 | 2 | 6 |
| The table sounds more like different people | 3 | 4 | 3 |
| The table holds more facts | 8 | 2 | 0 |

Writing the monologues and the conversation of one topic takes 14 calls apart, 30,688 characters in and out, and 2 calls together, 11,726 characters.

With one private fact of somebody else planted in each table that came out of one call, and the same search again: 10 planted, 10 found, 0 false alarms.

claude-opus-5-6, 2026-12-23, 10 topics, 232 calls.

<!-- /results -->

## How to read these numbers

- **Things nobody could know: zero on both sides.** In one call the model has the private facts of all five
  people in front of it, and it still kept them apart. A zero like that makes you ask whether the search finds
  anything at all, so one step was added: a private fact of somebody else [planted in each of the ten
  tables](planted.jsonl) that came out of one call, and the same search again with the same model, prompt and
  proof. All ten were found, with no false alarm. The planted sentences say the fact outright. Whether a veiled
  hint would be found was not tried.
- **The fact nobody else knew came out a little less often apart:** 15 times out of 50, against 21 together.
  That is the direction we had bet on, but the difference is small, and ten topics don't settle it.
- **Sounding like different people: one call does as well.** For the monologues the blind judge chose the single
  call 4 times, separate calls once, and saw no difference 5 times. At the table it was 4 to 3.
- **At the table the blind judge found more facts in the separate calls,** 8 to 2. But their lines are also a
  fifth longer, and per hundred characters it is the single call that has more numbers.

By the rule written down beforehand: one call keeps people apart as well, and asking separately only costs more.
If a convincing scene is all you want, write it in one call.

Tuiyanju still asks separately, because that can be checked. What each person has seen is in the requests that
went to the model, and `python -m tuiyanju check` goes through them word for word. When one call writes everybody,
the model holds everybody's secrets, and whether it mixed them up can only be searched for afterwards.

## Run it yourself

```bash
python study/run.py --model <model> --base-url <endpoint>
python study/control.py --model <model> --base-url <endpoint>   # plants ten lines, looks for them
python study/analyse.py
```

About 23 calls per topic. If it breaks off, the same command goes on from there. `data/01.json` is everything
that was said about the first topic, `data/01.calls.json` every request and answer, word for word. Whether a
request in “apart” carried anybody else's secrets is looked up in these requests as well.

## What it cannot show

- One model. Another one may behave differently.
- Ten topics, all in Chinese, each run once.
- The blind judge is a model too, and the same one that did the writing.
- More numbers mean more concrete writing, not more truth. People and details are invented.
- The prompt for “together” was written to be fair. There may be a better one.
