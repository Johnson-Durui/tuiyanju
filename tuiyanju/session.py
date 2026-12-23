"""The one document everything shares.

The engine fills it in, the page replays it, the terminal prints it, the study reads it.
A session file on disk is exactly this, as JSON.

Axes are called a1, a2, a3. People are called p1, p2, … in the order they were cast.
"""

from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from .errors import CannotSave

Move = Literal["push", "add", "yield"]  # 顶、补、让
QUORUM = 3  # fewer people than this is not a table

# Where someone stands on each axis: -2 is all the way left, 2 all the way right.
# None means they gave no usable answer. It is never turned into 0.
Mark = Annotated[int, Field(ge=-2, le=2)]
Stance = dict[str, Mark | None]


class Part(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Axis(Part):
    id: str
    left: str
    right: str


class Room(Part):
    """What someone said alone, before they knew who else was coming."""

    text: str
    stance: Stance
    line: str = ""  # the one point they will not give up


class Exit(Part):
    """What someone said alone, after everyone had gone home."""

    stance: Stance
    moved_by: str | None = None  # person id; only when the stance really changed
    moved_quote: str | None = None  # literal words of that person
    unsaid: str = ""
    next: str = ""


class Person(Part):
    id: str
    name: str
    age: int | None = None
    who: str
    stake: str
    fear: str
    knows: str  # private: only they and the final report ever see it
    blind: str
    voice: str
    why: str = ""
    absent: bool = False  # the model never managed to answer for them
    room: Room | None = None
    exit: Exit | None = None


class Turn(Part):
    n: int
    by: str
    text: str
    to: str | None = None
    move: Move | None = None
    quote: str | None = None  # literal words of `to`, checked in code
    why: Literal["opens", "first", "addressed", "quiet"] | None = None  # why it was their turn


class Recorded(Part):
    """Where the words come from. Belongs to the document and travels with it."""

    model: str
    date: str
    how: str = ""
    calls: int = 0


class Session(Part):
    version: Literal[3] = 3
    id: str
    lang: str = "zh"
    translated_from: str | None = None
    topic: str
    context: str = ""
    size: Literal["short", "normal", "long"] = "normal"
    recorded: Recorded | None = None
    finished: bool = False  # False: still being played, or broken off
    surface: str = ""
    real: str = ""
    axes: list[Axis] = []
    people: list[Person] = []
    turns: list[Turn] = []
    report: str = ""

    def person(self, id: str | None) -> Person | None:
        return next((p for p in self.people if p.id == id), None)

    @property
    def present(self) -> list[Person]:
        return [p for p in self.people if p.room and not p.absent]

    def moved(self, person: Person) -> list[str]:
        """Axes on which this person really changed: compared here, never taken from their word."""
        if not (person.room and person.exit):
            return []
        before, after = person.room.stance, person.exit.stance
        return [
            axis.id
            for axis in self.axes
            if before.get(axis.id) is not None
            and after.get(axis.id) is not None
            and before[axis.id] != after[axis.id]
        ]

    def bare(self) -> Session:
        """The same session as it stood when the people had been chosen and nobody had said a word."""
        early = self.model_copy(deep=True, update={"turns": [], "report": "", "finished": False})
        for person in early.people:
            person.absent, person.room, person.exit = False, None, None
        return early

    def save(self, path: str | Path) -> Path:
        write(path, json.dumps(self.model_dump(), ensure_ascii=False, indent=1))
        return Path(path)

    @classmethod
    def load(cls, path: str | Path) -> Session:
        return cls.model_validate_json(Path(path).read_text(encoding="utf-8-sig"))


def write(path: str | Path, text: str) -> None:
    """Put a whole file in place, or leave what was there before.

    On Windows a virus scanner or a sync client may hold a file it has just seen. That passes, so try again.
    """
    path = Path(path)
    draft = path.with_name(f"{path.name}.part")
    for pause in (0.05, 0.1, 0.2, 0.4, 0.8, 1.6, 0):
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            draft.write_text(f"{text}\n", encoding="utf-8", newline="\n")
            draft.replace(path)
            return
        except OSError as error:
            if not (pause and isinstance(error, PermissionError)):
                raise CannotSave(error.errno, error.strerror, str(path)) from error
            time.sleep(pause)


def log_path(path: str | Path) -> Path:
    """Where the model calls of a session are kept: run.json has its log in run.calls.json."""
    return Path(path).with_suffix(".calls.json")


def save_log(path: str | Path, calls: list[dict]) -> None:
    write(log_path(path), json.dumps(calls, ensure_ascii=False, indent=1))


def load_log(path: str | Path) -> list[dict]:
    where = log_path(path)
    return json.loads(where.read_text(encoding="utf-8")) if where.is_file() else []


class Size(Part):
    people: int
    turns: int

    @property
    def calls(self) -> int:
        """One to cast, one per room, one per line at the table, one per exit, one for the report."""
        return 1 + self.people + self.turns + self.people + 1


SIZES = {
    "short": Size(people=4, turns=6),
    "normal": Size(people=5, turns=9),
    "long": Size(people=6, turns=14),
}


def today() -> str:
    return datetime.now().astimezone().date().isoformat()
