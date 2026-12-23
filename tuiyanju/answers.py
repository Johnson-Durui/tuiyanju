"""Reading what the model hands back, strictly.

Nothing here trusts the model. A missing mark stays unknown, a quote survives only if the words
were really said, and whether somebody changed their mind is worked out from the two stances.

Every reader raises ValueError with a sentence the model can act on; the client passes that
sentence back once and asks for a corrected answer.
"""

from __future__ import annotations

import re
from collections import Counter

from .session import QUORUM, Axis, Exit, Person, Room, Session, Stance, Turn
from .text import find_quote, objects, tidy

PERSON_FIELDS = ("name", "who", "stake", "fear", "knows", "blind", "voice")
MOVES = {
    "顶": "push", "补": "add", "让": "yield",
    "push": "push", "add": "add", "yield": "yield",
}  # fmt: skip


# ── what we ask for ──────────────────────────────────────────────────────────


def shape(**properties: dict) -> dict:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


TEXT, INTEGER, MAYBE_TEXT = {"type": "string"}, {"type": "integer"}, {"type": ["string", "null"]}

CAST_SCHEMA = shape(
    surface=TEXT,
    real=TEXT,
    axes={"type": "array", "items": shape(left=TEXT, right=TEXT)},
    people={
        "type": "array",
        "items": shape(**dict.fromkeys(PERSON_FIELDS, TEXT) | {"age": INTEGER, "why": TEXT}),
    },
)


def exit_schema(axes: list[Axis]) -> dict:
    return shape(
        stance=shape(**{axis.id: INTEGER for axis in axes}),
        moved_by=MAYBE_TEXT,
        moved_quote=MAYBE_TEXT,
        unsaid=TEXT,
        next=TEXT,
    )


# ── what we accept ───────────────────────────────────────────────────────────


def words(value: object, lang: str) -> str:
    return tidy(value.strip(), lang) if isinstance(value, str) else ""


def read_mark(value: object) -> int | None:
    """An integer from -2 to 2, or None. Out-of-range and fractional marks are not guessed at."""
    if isinstance(value, bool):
        return None
    try:
        number = float(str(value).strip().replace("−", "-"))
    except ValueError:
        return None
    return int(number) if number in (-2, -1, 0, 1, 2) else None


def read_stance(data: object, axes: list[Axis]) -> Stance:
    given = data if isinstance(data, dict) else {}
    return {axis.id: read_mark(given.get(axis.id)) for axis in axes}


def parts(name: str) -> list[str]:
    """First name and surname, where a space tells them apart: Linda, Marsh."""
    return [part for part in name.split() if len(part) > 2] if " " in name else []


def calling(name: str) -> re.Pattern:
    """Finds a name in a text. Where words have spaces between them it must stand as a whole word."""
    return re.compile(rf"\b{re.escape(name)}\b" if name[:1] < "\u2e80" else re.escape(name))


def read_cast(data: dict, count: int, lang: str, *, last_try: bool = False) -> dict:
    """The conflict axes and the people, or a ValueError naming what has to be fixed.

    Nobody knows who else is coming, so no description may call another person by name. The model
    is asked to fix that; if it cannot, the name is taken out here.
    """
    axes = [
        Axis(id=f"a{i}", left=words(item.get("left"), lang), right=words(item.get("right"), lang))
        for i, item in enumerate(objects(data.get("axes")), 1)
    ][:3]
    if len(axes) < 2 or not all(a.left and a.right for a in axes):
        raise ValueError("axes 要有 3 条，每条都要写 left 和 right")

    people = []
    for i, item in enumerate(objects(data.get("people")), 1):
        given = {field: words(item.get(field), lang) for field in PERSON_FIELDS}
        missing = [field for field in PERSON_FIELDS if not given[field]]
        if missing:
            raise ValueError(f"第 {i} 个人缺少 {'、'.join(missing)}")
        age = item.get("age")
        people.append(
            Person(
                id=f"p{i}",
                age=age if isinstance(age, int) and 0 < age < 120 else None,
                why=words(item.get("why"), lang),
                **given,
            )
        )
    people = people[:count]
    if len(people) < (QUORUM if last_try else count):
        raise ValueError(f"people 要有 {count} 个人，现在只有 {len(people)} 个")
    if len({p.name for p in people}) < len(people):
        raise ValueError("有两个人重名，请换掉一个名字")

    someone = "那个人" if lang == "zh" else "someone"
    shared = Counter(part for p in people for part in parts(p.name))
    for other in people:
        called = [other.name, *(part for part in parts(other.name) if shared[part] == 1)]
        places = [(axis, end) for axis in axes for end in ("left", "right")]
        places += [(p, f) for p in people if p is not other for f in PERSON_FIELDS if f != "name"]
        for thing, field in places:
            text = getattr(thing, field)
            for name in filter(lambda name: calling(name).search(text), called):
                if not last_try:
                    raise ValueError(f"{name}的名字写进了别处：“{text[:40]}”。请改成不带名字的称呼")
                text = calling(name).sub(someone, text)
            setattr(thing, field, text)
    return {
        "surface": words(data.get("surface"), lang),
        "real": words(data.get("real"), lang),
        "axes": axes,
        "people": people,
    }


def read_room(text: str, tail: dict, session: Session) -> Room:
    return Room(
        text=text,
        stance=read_stance(tail.get("stance"), session.axes),
        line=words(tail.get("line"), session.lang),
    )


def find_person(name: object, session: Session, but: str | None = None) -> Person | None:
    """The person a model means by a name: the exact name, or the only one it could be."""
    name = name.strip() if isinstance(name, str) else ""
    others = [p for p in session.present if p.id != but]
    ways = (
        [p for p in others if p.name == name],
        [p for p in others if len(name) > 1 and (name in p.name or p.name in name)],
        [p for p in others if not name.isascii() and p.name[0] in name],  # 小何、沈主任
    )
    return next((found[0] for found in ways if len(found) == 1), None)


def read_turn(text: str, tail: dict, session: Session, speaker: Person, why: str) -> Turn:
    to = find_person(tail.get("to"), session, but=speaker.id)
    said = [turn.text for turn in session.turns if to and turn.by == to.id]
    if not said:
        to = None  # you cannot answer someone who has not spoken yet
    quote = next(filter(None, (find_quote(tail.get("quote"), text) for text in reversed(said))), None)
    move = str(tail.get("move") or "").strip().lower()
    return Turn(
        n=len(session.turns) + 1,
        by=speaker.id,
        text=text,
        to=to.id if to else None,
        move=(MOVES.get(move) or MOVES.get(move[:1])) if to else None,
        quote=quote,
        why=why,
    )


def read_exit(data: dict, session: Session, person: Person) -> Exit:
    unsaid = words(data.get("unsaid"), session.lang)
    if not unsaid:
        raise ValueError("缺少 unsaid")
    leaving = Exit(
        stance=read_stance(data.get("stance"), session.axes),
        unsaid=unsaid,
        next=words(data.get("next"), session.lang),
    )
    if session.moved(person.model_copy(update={"exit": leaving})):
        by = find_person(data.get("moved_by"), session, but=person.id)
        said = [turn.text for turn in session.turns if by and turn.by == by.id]
        quote = next(filter(None, (find_quote(data.get("moved_quote"), text) for text in said)), None)
        leaving.moved_by = by.id if by and said else None
        leaving.moved_quote = quote
    return leaving
