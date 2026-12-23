"""What each call gets to see. The wording lives in prompts/*.md; who sees what is decided here.

    cast    the question
    room    one person, the question                                   nothing about anyone else
    turn    one person, what they said alone, who is at the table, what has been said out loud
    exit    one person, what they said alone, what was said out loud
    report  everything

tests/test_isolation.py records real requests and checks exactly this.
"""

from __future__ import annotations

import re
from functools import cache

from .config import asset
from .session import Person, Session
from .text import is_english

LANGUAGES = {"en": "英文", "ja": "日文", "ko": "韩文"}


@cache
def template(name: str) -> str:
    return (asset("prompts") / f"{name}.md").read_text(encoding="utf-8").strip()


def fill(prompt: str, /, **values: object) -> str:
    """Fill {placeholders} in one pass, so a brace typed into a question is never expanded."""
    return re.sub(r"\{([a-z_]+)\}", lambda m: str(values[m[1]]), template(prompt))


def _talk(system: list[str], user: str) -> list[dict]:
    parts = "\n\n".join(filter(None, system))
    first = [{"role": "system", "content": parts}] if parts else []
    return [*first, {"role": "user", "content": user}]


def _language(session: Session) -> str:
    if session.lang == "zh":
        return ""
    if session.lang == "en" and not is_english(session.topic):
        return template("language-other")
    return fill("language", language=LANGUAGES[session.lang])


def question(session: Session) -> dict:
    return {"topic": session.topic, "context": session.context or "无"}


def axes(session: Session) -> dict:
    blank = ", ".join(f'"{axis.id}": 0' for axis in session.axes)
    lines = [f"- {axis.id}：左边是“{axis.left}”，右边是“{axis.right}”" for axis in session.axes]
    return {"axes": "\n".join(lines), "blank_stance": "{" + blank + "}"}


def _as(person: Person, session: Session) -> list[str]:
    who = person.model_dump(include={"name", "who", "stake", "fear", "knows", "blind", "voice"})
    age = f"，{person.age} 岁" if person.age else ""
    return [template("style"), fill("persona", age=age, **who), _language(session)]


def transcript(session: Session) -> str:
    return "\n".join(f"{t.n}. {session.person(t.by).name}：{t.text}" for t in session.turns)


def _marks(stance: dict) -> str:
    return "、".join(f"{axis} {'没填' if mark is None else mark}" for axis, mark in stance.items())


# ── the five calls ───────────────────────────────────────────────────────────


def cast(session: Session, count: int) -> list[dict]:
    return _talk([_language(session)], fill("cast", count=count, **question(session)))


def room(session: Session, person: Person) -> list[dict]:
    return _talk(_as(person, session), fill("room", **question(session), **axes(session)))


def turn(session: Session, person: Person) -> list[dict]:
    people = session.present
    roster = "\n".join(f"- {p.name}{f'，{p.age} 岁' if p.age else ''}，{p.who}" for p in people)
    seen = {"room": person.room.text, "roster": roster, **question(session)}
    if not session.turns:
        return _talk(_as(person, session), fill("open", **seen))
    last = session.turns[-1]
    addressed = f"上一句是{session.person(last.by).name}冲着你说的。" if last.to == person.id else ""
    seen |= {"transcript": transcript(session), "addressed": addressed}
    return _talk(_as(person, session), fill("answer", **seen))


def exit(session: Session, person: Person) -> list[dict]:
    seen = {"room": person.room.text, "stance": _marks(person.room.stance)}
    seen |= {"transcript": transcript(session), **question(session), **axes(session)}
    return _talk(_as(person, session), fill("exit", **seen))


def report(session: Session) -> list[dict]:
    material = "\n\n".join(_file(session, person) for person in session.present)
    seen = {"material": material, "transcript": transcript(session)}
    text = fill("report", **seen, **question(session), axes=axes(session)["axes"])
    return _talk([_language(session)], text)


def _file(session: Session, person: Person) -> str:
    """Everything known about one person, for the report."""
    lines = [
        f"## {person.name}{f'，{person.age} 岁' if person.age else ''}，{person.who}",
        f"在屋里说的：{person.room.text}",
        f"进门时的立场：{_marks(person.room.stance)}　底线：{person.room.line or '没写'}",
    ]
    if person.exit:
        by, quote = session.person(person.exit.moved_by), person.exit.moved_quote
        moved = "是" if session.moved(person) else "没有"
        if moved == "是" and by:
            moved += f"，因为{by.name}" + (f"说的“{quote}”" if quote else "")
        lines += [
            f"散场后的立场：{_marks(person.exit.stance)}　被说动：{moved}",
            f"没在桌上说的：{person.exit.unsaid}",
            f"回去第一件事：{person.exit.next or '没说'}",
        ]
    return "\n".join(lines)
