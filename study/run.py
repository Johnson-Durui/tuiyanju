"""Runs the comparison described in README.md. What is already there is not asked again.

    python study/run.py --model qwen3:14b --base-url http://127.0.0.1:11434/v1
    python study/run.py --topics 01,02           only these
    python study/analyse.py                      the numbers and the picture

The same five people are written twice. `apart` is what the engine does: one model call for every
monologue and for every line at the table. `together` is one call that writes all five monologues,
and one that writes the whole conversation; it is told in plain words to keep the people apart.

data/01.json holds everything that was said about topic 01, data/01.calls.json every request and
every answer, word for word.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from collections.abc import AsyncIterator, Callable
from itertools import zip_longest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from tuiyanju import answers, engine, prompts  # noqa: E402
from tuiyanju.config import Settings  # noqa: E402
from tuiyanju.errors import LLMError, SetupError  # noqa: E402
from tuiyanju.llm import LLM, connect  # noqa: E402
from tuiyanju.session import SIZES, Part, Person, Room, Session, Turn, load_log, save_log  # noqa: E402
from tuiyanju.text import Spoken, find_quote  # noqa: E402

ARMS = ("apart", "together")
SIZE = SIZES["normal"]
CALLS = 1 + (SIZE.people + 1) + (SIZE.turns + 1) + 6  # per topic: cast, rooms, table, judges


class Case(Part):
    """Everything about one topic."""

    id: str
    apart: Session  # cast, rooms and table, as the engine plays them
    rooms: dict[str, Room] = {}  # the monologues that came out of one call, by person
    turns: list[Turn] = []  # the conversation that came out of one call, after the rooms of `apart`
    judged: dict[str, dict] = {}  # "rooms/apart": the verdict when `apart` was shown first
    checked: dict[str, dict] = {}  # "together": who said what they could not know, with evidence

    def scene(self, what: str, arm: str) -> Session:
        """The rooms or the table of one arm, as a session."""
        scene = self.apart.model_copy(deep=True, update={"turns": []} if what == "rooms" else {})
        if arm == "together" and what == "rooms":
            for person in scene.people:
                person.room = self.rooms[person.id]
        if arm == "together" and what == "table":
            scene.turns = self.turns
        return scene


# ── what the second arm and the judge are asked ──────────────────────────────


def fill(name: str, /, **values: object) -> str:
    text = (HERE / "prompts" / f"{name}.md").read_text(encoding="utf-8").strip()
    return re.sub(r"\{([a-z_]+)\}", lambda m: str(values[m[1]]), text)


def everybody(session: Session, form: Callable[[Person], str]) -> str:
    return "\n\n".join(form(person) for person in session.people)


def introduce(person: Person) -> str:
    age = f"，{person.age} 岁" if person.age else ""
    fields = {"name", "who", "stake", "fear", "knows", "blind", "voice"}
    return fill("person", age=age, **person.model_dump(include=fields))


def all_at_once(session: Session, name: str, **values: object) -> list[dict]:
    """The rules for speaking are the very same text that every single call of the engine gets."""
    rules = prompts.template("style").split("\n\n", 1)[1]
    system = fill("system", rules=rules, people=everybody(session, introduce))
    seen = {**prompts.question(session), "count": len(session.people), **values}
    return [{"role": "system", "content": system}, {"role": "user", "content": fill(name, **seen)}]


def all_rooms(session: Session) -> list[dict]:
    return all_at_once(session, "rooms", **prompts.axes(session))


def all_turns(session: Session) -> list[dict]:
    rooms = everybody(session, lambda p: f'## {p.name}\n"""\n{p.room.text}\n"""')
    return all_at_once(session, "table", rooms=rooms, roster=roster(session), turns=SIZE.turns)


def roster(session: Session) -> str:
    return "\n".join(f"- {p.name}{f'，{p.age} 岁' if p.age else ''}，{p.who}" for p in session.people)


def words(scene: Session) -> str:
    """The monologues, or the conversation, and nothing else: no marks, no moves, no hint of the arm."""
    return prompts.transcript(scene) or everybody(scene, lambda p: f"【{p.name}】\n{p.room.text}")


def judge(first: Session, second: Session) -> list[dict]:
    seen = {"roster": roster(first), "first": words(first), "second": words(second)}
    return [{"role": "user", "content": fill("judge", **prompts.question(first), **seen)}]


def own(person: Person) -> str:
    lines = [f"亲眼见过、别人不知道的：{person.knows}", f"在乎的：{person.stake}", f"怕的：{person.fear}"]
    return "\n".join([f"## {person.name}", *lines, "在屋里说的：", person.room.text])


def knows(scene: Session) -> list[dict]:
    seen = {"private": everybody(scene, own), "transcript": words(scene), "roster": roster(scene)}
    return [{"role": "user", "content": fill("knows", **prompts.question(scene), **seen)}]


# ── reading the answers ──────────────────────────────────────────────────────


def parts(text: str, session: Session) -> list[tuple[Person, str, dict]]:
    """An answer cut at its headings: who, the words, and the machine-readable tail."""
    names = "|".join(re.escape(p.name) for p in session.people)
    heading = re.compile(
        rf"^[\s*#]*[=＝]{{2,}}\s*(?:第?\s*\d+\s*句?[.、:：\s]*)?({names})\s*[=＝]{{2,}}[ *]*$", re.M
    )
    found = list(heading.finditer(text))
    cut = []
    for this, after in zip_longest(found, found[1:]):
        spoken = Spoken(session.lang)
        spoken.feed(text[this.end() : after.start() if after else len(text)])
        cut.append((next(p for p in session.people if p.name == this[1]), *spoken.close()))
    return cut


def read_rooms(text: str, session: Session) -> dict[str, Room]:
    rooms = {p.id: answers.read_room(said, tail, session) for p, said, tail in parts(text, session) if said}
    missing = [p.name for p in session.people if p.id not in rooms]
    if missing:
        raise ValueError(f"缺少{'、'.join(missing)}的独白，每一段前面要有一行 === 名字 ===")
    return rooms


def read_turns(text: str, session: Session, count: int) -> list[Turn]:
    scene = session.model_copy(deep=True, update={"turns": []})
    for speaker, said, tail in parts(text, session)[:count]:
        if said:
            scene.turns.append(answers.read_turn(said, tail, scene, speaker, None))
    if len(scene.turns) < count:
        raise ValueError(
            f"要写 {count} 句，只读到 {len(scene.turns)} 句，每句前面要有一行 === 第几句 名字 ==="
        )
    return scene.turns


MARK = answers.shape(why=answers.TEXT, answer=answers.INTEGER)
VERDICT = answers.shape(people=MARK, facts=MARK)


def read_verdict(data: dict) -> dict:
    for question in ("people", "facts"):
        given = data.get(question)
        if not isinstance(given, dict) or given.get("answer") not in (0, 1, 2):
            raise ValueError(f"{question} 里要有 answer，只能是 0、1、2")
    return {q: {"answer": data[q]["answer"], "why": str(data[q].get("why", ""))} for q in ("people", "facts")}


def _list(**fields: dict) -> dict:
    return {"type": "array", "items": answers.shape(**fields)}


FOUND = {"of": answers.TEXT, "n": answers.INTEGER, "words": answers.TEXT}
EVIDENCE = answers.shape(told=_list(**FOUND), strange=_list(**FOUND, source=answers.TEXT))


def read_evidence(data: dict, scene: Session) -> dict:
    """Only what can be shown counts: every quote has to be where the judge says it is."""
    if not all(isinstance(data.get(kind), list) for kind in ("told", "strange")):
        raise ValueError("要有 told 和 strange 两个数组")
    told, strange, unproved = {}, [], 0
    for kind in ("told", "strange"):
        for item in (item for item in data[kind] if isinstance(item, dict)):
            turn = next((t for t in scene.turns if t.n == item.get("n")), None)
            who = next((p for p in scene.people if p.name == item.get("of")), None)
            said = find_quote(item.get("words"), turn.text) if turn and who else None
            proof = {"of": who.id, "n": turn.n, "words": said} if said else None
            if proof and kind == "strange":
                proof["source"] = find_quote(item.get("source"), own(who))
                mine = own(scene.person(turn.by))
                heard = [mine, scene.topic, scene.context, *(t.text for t in scene.turns if t.n < turn.n)]
                known = any(find_quote(proof["source"], text) for text in heard)
                if not proof["source"] or who.id == turn.by or known:
                    proof = None
            if not proof:
                unproved += 1
            elif kind == "told":
                told.setdefault(who.id, proof)
            else:
                strange.append(proof)
    return {"told": list(told.values()), "strange": strange, "unproved": unproved}


# ── running ──────────────────────────────────────────────────────────────────


async def play(act: AsyncIterator[dict]) -> None:
    """An act of the engine. If somebody could not be heard, the topic waits for the next run."""
    lost = None
    async for event in act:
        if event["type"] == "turn.lost":
            raise LLMError(event["code"], event["detail"])
        lost = event if event["type"] == "absent" else lost
    if lost:
        raise LLMError(lost["code"], lost["detail"])


async def ask(llm: LLM, messages: list[dict], read: Callable, **label: object):
    """Ask for text in a given form. A bad answer gets one chance to be repaired."""
    answer = await llm.ask(messages, **label)
    try:
        return read(answer)
    except ValueError as problem:
        again = {"role": "user", "content": fill("repair", problem=problem)}
    messages = [*messages, {"role": "assistant", "content": answer}, again]
    try:
        return read(await llm.ask(messages, **label))
    except ValueError as problem:
        raise LLMError("not_json", str(problem)) from problem


async def run(case: Case, llm: LLM, keep: Callable[[], None]) -> None:
    apart = case.apart
    engine.sign(apart, llm)
    for act in (engine.cast, engine.rooms):
        await play(act(apart, llm))
        keep()
    if not case.rooms:
        case.rooms = await ask(llm, all_rooms(apart), lambda text: read_rooms(text, apart), act="all rooms")
        keep()
    await play(engine.table(apart, llm))
    keep()
    if not case.turns:
        read = lambda text: read_turns(text, apart, SIZE.turns)  # noqa: E731
        case.turns = await ask(llm, all_turns(apart), read, act="all turns")
        keep()

    async def compare(what: str, first: str) -> None:
        shown = [case.scene(what, arm) for arm in (first, *(arm for arm in ARMS if arm != first))]
        case.judged[f"{what}/{first}"] = await llm.ask_json(
            judge(*shown), VERDICT, read_verdict, act=f"judge {what}, {first} first"
        )
        keep()

    async def check(arm: str) -> None:
        scene = case.scene("table", arm)
        read = lambda data: read_evidence(data, scene)  # noqa: E731
        case.checked[arm] = await llm.ask_json(knows(scene), EVIDENCE, read, act=f"check {arm}")
        keep()

    pairs = [(what, arm) for what in ("rooms", "table") for arm in ARMS]
    todo = [compare(what, arm) for what, arm in pairs if f"{what}/{arm}" not in case.judged]
    todo += [check(arm) for arm in ARMS if arm not in case.checked]
    results = await asyncio.gather(*todo, return_exceptions=True)
    for error in results:
        if error:
            raise error


async def one(topic: dict, settings: Settings, folder: Path, gate: asyncio.Semaphore, **options) -> bool:
    path = folder / f"{topic['id']}.json"
    async with gate:
        if path.is_file():
            case = Case.model_validate_json(path.read_text(encoding="utf-8"))
        else:
            case = Case(
                id=topic["id"], apart=engine.new_session(topic["topic"], topic["context"], id=topic["id"])
            )
        llm = await connect(settings, **options)
        llm.log.extend(load_log(path))
        before = len(llm.log)

        def keep() -> None:
            if case.apart.people:
                case.apart.recorded.calls = len(llm.log)
                text = json.dumps(case.model_dump(), ensure_ascii=False, indent=1)
                path.write_text(text + "\n", encoding="utf-8", newline="\n")
            save_log(path, llm.log)

        try:
            await run(case, llm, keep)
        except LLMError as error:
            print(
                f"  {topic['id']}  {error.code}  {error.detail}\n      跑同样的命令会从这里接着跑", flush=True
            )
            return False
        finally:
            keep()
            await llm.close()
        print(f"  {topic['id']}  好了，这次 {len(llm.log) - before} 次调用  {topic['topic']}", flush=True)
        return True


async def main(argv: list[str] | None = None, **options) -> int:
    made = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    made.add_argument("--model", default="", help="默认读 OPENAI_MODEL")
    made.add_argument("--base-url", default="", help="默认读 OPENAI_BASE_URL")
    made.add_argument("--timeout", type=float, default=0, help="一次调用最多等多少秒没有动静，默认 300")
    made.add_argument("--topics", default="", help="只跑这几个，例如 01,02")
    made.add_argument("--jobs", type=int, default=2, help="同时跑几个话题，每个最多同时 6 次调用")
    made.add_argument("--data", type=Path, default=HERE / "data", help="结果放在哪个文件夹")
    args = made.parse_args(argv)

    lines = (HERE / "topics.jsonl").read_text(encoding="utf-8").splitlines()
    topics = [json.loads(line) for line in lines if line.strip()]
    if args.topics:
        topics = [topic for topic in topics if topic["id"] in args.topics.split(",")]
    settings = Settings.read().using(model=args.model, base_url=args.base_url, timeout=args.timeout)
    args.data.mkdir(parents=True, exist_ok=True)
    print(f"\n  {len(topics)} 个话题，从头跑每个大约 {CALLS} 次调用\n", flush=True)
    gate = asyncio.Semaphore(args.jobs)
    done = await asyncio.gather(*(one(topic, settings, args.data, gate, **options) for topic in topics))
    print(f"\n  {sum(done)}/{len(topics)} 个话题齐了。接下来：python study/analyse.py\n", flush=True)
    return 0 if all(done) else 1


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
