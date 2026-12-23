[中文](README.md) · English

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/hero.en.night.webp">
  <img src="docs/media/hero.en.day.webp" width="100%" alt="Tuiyanju. Some things go unsaid once everyone sits down. Next to it the floor plan of a house: a round table in the middle, five rooms around it.">
</picture>
</p>

**[Open the page and listen in](https://johnson-durui.github.io/tuiyanju/)**　·　[Start one of your own](#start-one-of-your-own)　·　[Is it better than one call?](#is-it-better-than-one-call)　·　[What it cannot do](#what-it-cannot-do)

When several people have to settle something together, only part of it makes it to the table. Tuiyanju (推演局) puts a contested question to a few people who each stand to gain or lose. First each of them talks behind a closed door. Then they sit down at one table. Afterwards each is asked again, alone. Lay the three records side by side and you can see what the table never heard.

All of them are played by a language model. Try it before the real conversation: a family matter, a row among neighbours, a decision at work.

![A session: five people talk in five closed rooms, the doors open, it gets light, they sit down at the table, and afterwards slips of paper come out from under the doors](docs/media/session.en.webp)

<sub>A real session, sped up here. [Listen from the start](https://johnson-durui.github.io/tuiyanju/#pub)</sub>

## One person, three times

Should the last pub in a village be turned into flats? Linda Marsh owns it, stands behind the bar six nights a week and has an offer from a builder. The planning officer at the table wants to see twelve months of trying to sell it as a pub first.

> **Behind the door**
>
> What I haven't told anybody is I remortgaged Ray's half of the building last winter. Ray's my husband, he's dead. It went on the heating and the brewery. I signed it at the kitchen table and then I came down and opened up, because it was Friday.
>
> **At the table**
>
> I didn't know about any twelve months, Priya, and I'm glad I've been told, but I haven't got a year. I'm not going into why. You walk that dog past every morning, Geoff. We do let dogs in.
>
> **Afterwards**
>
> There's no letter, Geoff. He said a number and I wrote it on a beer mat. And I haven't got a year because I remortgaged Ray's half last winter, for the heating and the brewery. Five months, if the bank's in a good mood. I nearly said it. Then I made the crack about the dog.

All five people at that table swallowed something. Geoff, who chairs the parish council, never mentioned that four years ago eleven households had pledged £14,500 to buy the place together. Darren, the cook, didn't say that he lives over the kitchen and would lose his room along with his job. “Each held a piece that someone else needed,” says the report, “and the council is about to discuss the pub without any of them.”

Three more were recorded in Chinese and have an English version: [should an estate keep delivery riders out](https://johnson-durui.github.io/tuiyanju/#delivery), [do we still hire graduates now that we use AI](https://johnson-durui.github.io/tuiyanju/#graduates), and [my parents want to sell their flat to pay my deposit](https://johnson-durui.github.io/tuiyanju/#hometown).

## Start one of your own

You need Python 3.10 or newer, and a model behind an OpenAI-compatible API, in the cloud or on your own machine.

```bash
pip install git+https://github.com/Johnson-Durui/tuiyanju
```

**With a model in the cloud.** Put a `.env` file with these three lines in the current folder and run `tuiyanju serve`:

```bash
OPENAI_BASE_URL=https://your-endpoint/v1
OPENAI_API_KEY=sk-...
OPENAI_MODEL=model-name
```

**With a local Ollama.** It needs no key, but raise its context to 16k first: [with less than 24 GB of video memory the default is 4k](https://docs.ollama.com/context-length), and the second half of a session does not fit into that. The Ollama app has a slider for it in the settings. On the command line, start it like this:

```bash
OLLAMA_CONTEXT_LENGTH=16384 ollama serve
```

In PowerShell that is `$env:OLLAMA_CONTEXT_LENGTH=16384; ollama serve`. Then, in a second terminal:

```bash
ollama pull qwen3:14b
tuiyanju serve --base-url http://127.0.0.1:11434/v1 --model qwen3:14b
```

The four recorded sessions and the ten topics of the comparison below were all run with Claude Opus 5.6. No local model has been tried yet; `qwen3:14b` is only an example.

People answer in the language of your question, though only Chinese and English have been tried. If you would rather stay in the terminal: `tuiyanju "Should our building pay for a lift?"`

A session with five people and nine lines at the table takes about 21 calls. If it breaks off, everything that was said is kept, and only what is missing is asked for again.

## Things you can check yourself

**One line, one request.** Every line at the table is a separate request of the person who speaks. It holds what they said in their own room and what has been said aloud at the table, and nothing that anybody else said behind a closed door. Every request is kept word for word. Click “What they saw” on the page and your browser searches it on the spot; `tuiyanju check session.json` does the same in the terminal. Who gets to see what is written in [`tuiyanju/prompts.py`](tuiyanju/prompts.py) and guarded by [`tests/test_isolation.py`](tests/test_isolation.py).

**A quote was really said.** The model names the words it is answering, and the code looks them up in what that person said. If they are not there, no quote is shown. [`tests/test_answers.py`](tests/test_answers.py)

**The model does not decide whose turn it is.** The person who stands farthest from the others opens, whoever is addressed answers, and people who have said little get in. These few rules are all in [`tuiyanju/moderator.py`](tuiyanju/moderator.py).

**Who changed their mind is computed.** Everybody is asked where they stand before the table and once more afterwards, and the two answers are compared. No answer is shown as no answer, never as the middle.

**No stand-ins.** If the call for a person fails, their room stays dark. No prepared text ever speaks for them.

## How a session goes

![Five steps. Cast, 1 call: who gains, who loses. Alone, 5 calls: five rooms, doors shut. Together, 9 calls: one line, one call. After, 5 calls: home again, asked again. Report, 1 call: three records, side by side.](docs/media/acts.en.webp)

The prompts are in [`prompts/`](prompts), one file for each step (in Chinese). In a clone, change one and the next session uses it.

## Is it better than one call?

One call per person is expensive. If one call writes everybody, the monologues and the conversation take 2 calls and less than 40 percent of the text. We first wrote down what would count against us, and then ran [ten topics](study/README.en.md) with Claude Opus 5.6. Each person holds one fact nobody else knows.

- When one call wrote everybody, nobody let slip anything they could not have known. Separate calls did no better.
- As for sounding like different people, one call does as well.
- With separate calls, fewer of those facts came out at the table: 15 of 50, against 21. The lines at the table were also longer, and more concrete in the eyes of a blind judge.

So if a convincing scene is all you want, write it in one call. Tuiyanju still asks separately, because that can be checked: what each person has seen is there in the requests, word for word.

Only this one model was tried, on ten topics in Chinese, each run once. The data, the code and every request are in [`study/`](study/README.en.md), and `python study/analyse.py` works it all out again.

## What it cannot do

- The people are played by a model. Their ages, numbers and stories are made up. It can point to a side you had forgotten; it cannot replace asking real people, and it is no opinion poll.
- How good it is depends on the model. The four sessions on the page were recorded with Claude Opus 5.6. Once the prompts were final, each was played once, and none was picked from several. Other models have not been tried.
- Quotes, and what “nobody said at the table”, are compared word for word. It does not notice the same thing said in other words.
- A session takes a few minutes, and what it costs depends on your model.

## Development

```bash
git clone https://github.com/Johnson-Durui/tuiyanju && cd tuiyanju
pip install -r requirements.txt pytest ruff
pytest && node --test "tests/*.test.mjs"
python -m tuiyanju serve
```

The page is the few files in [`web/`](web), without a build step or dependencies. Start reading at [`tuiyanju/engine.py`](tuiyanju/engine.py); [`docs/design.md`](docs/design.md) explains why the pictures look the way they do (in Chinese), and [`CHANGELOG.md`](CHANGELOG.md) what has changed.

The code is under the [MIT licence](LICENSE). The page's Chinese typeface is a subset of Noto Serif SC under the [SIL OFL](web/fonts/OFL.txt).
