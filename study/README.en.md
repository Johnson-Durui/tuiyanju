# Does it help to ask them separately?

[中文](README.md) · [Back to Tuiyanju](../README.en.md)

The most expensive rule in Tuiyanju is that every person is played by a model call of their own, and nobody
sees what the others keep to themselves. A session takes 21 calls. One call that writes everybody would be
much cheaper. So there is one question here:

**If one call writes everybody, and is told in plain words not to let them share what they know, is the
result the same?**

Everything on this page except “Results” was written before the data was collected; the commit history shows
the order.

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
Not run yet. `analyse.py` fills this in.
<!-- /results -->

## Run it yourself

```bash
python study/run.py --model <model> --base-url <endpoint>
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
