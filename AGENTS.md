# 推演局 (tuiyanju)

A contested question is given to a few people who each stand to gain or lose. They talk alone in closed
rooms, then at one table, then alone again. The page draws this as a floor plan.

## Where things are

| | |
|---|---|
| `tuiyanju/engine.py` | the five acts, start here |
| `tuiyanju/session.py` | the one document everything shares |
| `tuiyanju/moderator.py` | who speaks next, plain rules, no model call |
| `tuiyanju/prompts.py`, `prompts/*.md` | who gets to see what; the texts themselves |
| `tuiyanju/answers.py`, `text.py` | nothing the model says about itself is taken on trust |
| `tuiyanju/llm.py` | any OpenAI-compatible endpoint |
| `tuiyanju/server.py`, `terminal.py` | two ways to watch: the page and the command line |
| `tuiyanju/check.py` | replays a session from the log of its calls and looks for leaks |
| `web/` | the page: plain ES modules and CSS, no build step, also served by GitHub Pages |
| `web/words.json` | every interface string, Chinese and English |
| `web/runs/` | recorded sessions |
| `docs/design.md` | how the page looks and moves, and why |
| `study/` | does it help to ask people separately? plan, raw outputs, result: hardly, so do not claim that it does |

## Rules

- **One line, one call.** No request may carry another person's private words. `tests/test_isolation.py`
  reads every request that is sent.
- **Real or absent.** No canned text ever stands in for a model's answer. If a call fails, the person is
  shown as absent. An unknown stance stays unknown; it never becomes 0.
- **Quotes are literal.** A quote is cut out of what was said, or it is not shown.
- **Recorded says recorded.** Every replay names the model, the day and how it was made.
- Prompts live in `prompts/`, interface strings in `web/words.json`. Neither belongs in code.
- Never print a key, never commit `.env`. The server answers only this machine.
- The page has no dependencies and no build step. Keep it that way.

## Check

```bash
pip install -r requirements.txt pytest ruff
pytest
ruff check . && ruff format --check .
node --test "tests/*.test.mjs"   # one file of them opens an installed Chrome, Chromium or Edge
python -m tuiyanju replay web/runs/delivery.json
```
