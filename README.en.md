[中文](README.md) · English

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/hero.en.night.webp">
  <img src="docs/media/hero.en.day.webp" width="100%" alt="Tuiyanju. Some things go unsaid once everyone sits down. Next to it the floor plan of a house: a round table in the middle, five rooms around it.">
</picture>
</p>

**[Open the page and listen in](https://johnson-durui.github.io/tuiyanju/)**　·　[Start one of your own](#start-one-of-your-own)　·　[How a session goes](#how-a-session-goes)　·　[What it cannot do](#what-it-cannot-do)

When several people have to settle something together, only part of it makes it to the table. Tuiyanju (推演局) puts a contested question to a few people who each stand to gain or lose. First each of them talks behind a closed door. Then they sit down at one table. Afterwards each is asked again, alone. Lay the three records side by side and you can see what the table never heard.

All of them are played by a language model. Try it before the real conversation: a family matter, a row among neighbours, a decision at work.

![A session: five people talk in five closed rooms, the doors open, it gets light, they sit down at the table, and afterwards slips of paper come out from under the doors](docs/media/session.en.webp)

<sub>A real session, recorded in Chinese and sped up here. [Listen from the start](https://johnson-durui.github.io/tuiyanju/#delivery)</sub>

## One person, three times

Should a housing estate keep food couriers outside the gate? Last month a child was knocked down by an electric scooter, right at the door. Luo Jianping is a courier who has been riding here for more than two years. His words, translated from the recording:

> **Behind the door**
>
> I'm in and out of here twenty times a day, and in more than two years I've never touched anyone. Every bump, every corner, I know them with my eyes shut. I'm fast, and I know what I'm doing.
>
> **At the table**
>
> The child's mother asks him: And if it were your child standing there, would you still open the throttle like that?
>
> He says: Mine is back in our home town and has never stood in a doorway like this one. I can't put myself next to you there.
>
> **Afterwards**
>
> She asked whether I'd still ride that fast if my own child stood there, and I got out of it by talking about home. The truth is, when I have two minutes left I open the throttle too, not much less than that young fellow.

All five people at that table swallowed something. The mother never said that her son had run out from between two cars blocking the way, one of them a neighbour's. “The cars blocked the view, the couriers were racing the clock, the people who had ordered were pushing them,” says the report. “Yet the talk at the table was almost all about the couriers.”

## Start one of your own

You need Python 3.10 or newer, and a model behind an OpenAI-compatible API, in the cloud or on your own machine.

```bash
pip install git+https://github.com/Johnson-Durui/tuiyanju
tuiyanju serve --base-url http://127.0.0.1:11434/v1 --model qwen3:14b
```

These two lines use a local Ollama and need no key. For a model in the cloud, put a `.env` file in the current folder and run `tuiyanju serve`:

```bash
OPENAI_BASE_URL=https://your-endpoint/v1
OPENAI_API_KEY=your-key
OPENAI_MODEL=model-name
```

People answer in the language of your question. If you would rather stay in the terminal: `tuiyanju "Should our building pay for a lift?"`

A session with five people and nine lines at the table takes about 21 calls. If it breaks off, everything that was said is kept, and only what is missing is asked for again.

## Things you can check yourself

**One line, one request.** Every line at the table is a separate request of the person who speaks. It holds what they said in their own room and what has been said aloud at the table, and nothing that anybody else said behind a closed door. Every request is kept word for word. Click “What they saw” on the page and your browser searches it on the spot; `tuiyanju check session.json` does the same in the terminal. Who gets to see what is written in [`tuiyanju/prompts.py`](tuiyanju/prompts.py) and guarded by [`tests/test_isolation.py`](tests/test_isolation.py).

**A quote was really said.** The model names the words it is answering, and the code looks them up in what that person said. If they are not there, no quote is shown. [`tests/test_answers.py`](tests/test_answers.py)

**The model does not decide whose turn it is.** The person who stands farthest from the others opens, whoever is addressed answers, and people who have said little get in. These few rules are all in [`tuiyanju/moderator.py`](tuiyanju/moderator.py).

**Who changed their mind is computed.** Everybody is asked where they stand before the table and once more afterwards, and the two answers are compared. No answer is shown as no answer, never as the middle.

**No stand-ins.** If the call for a person fails, their room stays dark. No prepared text ever speaks for them.

## How a session goes

![Five steps. Cast, 1 call: who gains, who loses. Alone, 5 calls: five rooms, doors shut. Together, 9 calls: one line, one call. After, 5 calls: home again, asked again. Report, 1 call: three records, side by side.](docs/media/acts.en.webp)

The prompts are in [`prompts/`](prompts), one file for each step (in Chinese). Change one and the next session uses it.

Whether asking people separately makes any difference can be tested too: the same people and the same questions, against one call that writes everybody. How the two are compared, and what would count against us, was written down beforehand in [`study/`](study/README.en.md).

## What it cannot do

- The people are played by a model. Their ages, numbers and stories are made up. It can point to a side you had forgotten; it cannot replace asking real people, and it is no opinion poll.
- How good it is depends on the model. The sessions on the page were recorded with Claude Opus 5.6.
- Quotes, and what “nobody said at the table”, are compared word for word. It does not notice the same thing said in other words.
- A session takes a few minutes, and what it costs depends on your model.
- With a local Ollama, raise the context to 16k or more first, for example `OLLAMA_CONTEXT_LENGTH=16384 ollama serve`. With less than 24 GB of video memory the default is 4k, and the second half of a session does not fit into that.

## Development

```bash
git clone https://github.com/Johnson-Durui/tuiyanju && cd tuiyanju
pip install -r requirements.txt pytest ruff
pytest && node --test "tests/*.test.mjs"
python -m tuiyanju serve
```

The page is the few files in [`web/`](web), without a build step or dependencies. Start reading at [`tuiyanju/engine.py`](tuiyanju/engine.py); [`docs/design.md`](docs/design.md) explains why the pictures look the way they do (in Chinese), and [`CHANGELOG.md`](CHANGELOG.md) what has changed.

The code is under the [MIT licence](LICENSE). The page's Chinese typeface is a subset of Noto Serif SC under the [SIL OFL](web/fonts/OFL.txt).
