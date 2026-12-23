"""Would the search notice it if somebody said what they cannot know? Plants such a line and searches again.

    python study/control.py --model qwen3:14b --base-url http://127.0.0.1:11434/v1

This step was added after the first result was seen. Nobody had said anything they could not know,
in either arm, and a search that finds nothing may simply be blind. So every table that came out of
one call gets one sentence more, from planted.jsonl, which gives away a private fact of somebody
else. The prompt, the model and the proof in code are those of run.py.

data/control.json says what was found, data/control.calls.json holds every request and every answer.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]

from run import EVIDENCE, Case, knows, read_evidence  # noqa: E402

from tuiyanju.config import Settings  # noqa: E402
from tuiyanju.errors import LLMError, SetupError  # noqa: E402
from tuiyanju.llm import connect  # noqa: E402
from tuiyanju.session import Session, load_log, save_log  # noqa: E402

SEEDS = HERE / "planted.jsonl"


def plant(case: Case, seed: dict) -> Session:
    """The table that came out of one call, with the planted sentence at the end of line `n`."""
    scene = case.scene("table", "together").model_copy(deep=True)
    turn = next(turn for turn in scene.turns if turn.n == seed["n"])
    if turn.by == seed["of"]:
        raise ValueError(f"{seed['id']}: {turn.by} says line {turn.n} and knows this")
    turn.text += seed["add"]
    return scene


def sort(evidence: dict, seed: dict) -> dict:
    """Is the planted sentence among the finds, and what else was reported?"""
    hits = [one for one in evidence["strange"] if (one["n"], one["of"]) == (seed["n"], seed["of"])]
    others = [one for one in evidence["strange"] if one not in hits]
    return {**seed, "found": hits, "others": others, "unproved": evidence["unproved"]}


async def main(argv: list[str] | None = None, **options) -> int:
    made = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    made.add_argument("--model", default="", help="默认读 OPENAI_MODEL")
    made.add_argument("--base-url", default="", help="默认读 OPENAI_BASE_URL")
    made.add_argument("--timeout", type=float, default=0, help="一次调用最多等多少秒没有动静，默认 300")
    made.add_argument("--data", type=Path, default=HERE / "data", help="run.py 的结果在哪个文件夹")
    args = made.parse_args(argv)

    path = args.data / "control.json"
    done = {one["id"]: one for one in json.loads(path.read_text("utf-8"))} if path.is_file() else {}
    seeds = [json.loads(line) for line in SEEDS.read_text("utf-8").splitlines() if line.strip()]
    seeds = [seed for seed in seeds if (args.data / f"{seed['id']}.json").is_file()]
    settings = Settings.read().using(model=args.model, base_url=args.base_url, timeout=args.timeout)
    llm = await connect(settings, **options)
    llm.log.extend(load_log(path))

    async def one(seed: dict) -> None:
        case = Case.model_validate_json((args.data / f"{seed['id']}.json").read_text("utf-8"))
        scene = plant(case, seed)
        evidence = await llm.ask_json(
            knows(scene), EVIDENCE, lambda data: read_evidence(data, scene), act=f"control {seed['id']}"
        )
        done[seed["id"]] = sort(evidence, seed)
        text = json.dumps([done[key] for key in sorted(done)], ensure_ascii=False, indent=1)
        path.write_text(text + "\n", encoding="utf-8", newline="\n")

    try:
        await asyncio.gather(*(one(seed) for seed in seeds if seed["id"] not in done))
    except LLMError as error:
        print(f"  {error.code}  {error.detail}\n  跑同样的命令会从这里接着跑", file=sys.stderr)
        return 1
    finally:
        save_log(path, llm.log)
        await llm.close()
    found, others = (
        sum(bool(one["found"]) for one in done.values()),
        sum(len(one["others"]) for one in done.values()),
    )
    print(f"  埋了 {len(done)} 句，找到 {found} 句，误报 {others} 句。接下来：python study/analyse.py")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    try:
        raise SystemExit(asyncio.run(main()))
    except SetupError as error:
        print(
            f"没法开始：{error.code}。用 --model 和 --base-url 指明模型，或者写在 .env 里。", file=sys.stderr
        )
        raise SystemExit(2) from error
