"""A session printed in the terminal while it happens.

In the rooms several people talk at the same time. The terminal reads one of them aloud and keeps
the others in the drawer until it is their turn, so no two voices ever run into each other.
"""

from __future__ import annotations

import json
import locale
import os
import re
import shutil
import sys
import time
import unicodedata
from functools import cache
from typing import TextIO

from .config import asset
from .session import Session

LAMP, DIM, PUSH, ADD, YIELD = "38;5;179", "2", "38;5;167", "38;5;136", "38;5;71"
MOVE_COLOURS = {"push": PUSH, "add": ADD, "yield": YIELD}
NOT_FIRST = "，。？！：；、）”’》…—,.?!:;)"  # marks that may not begin a line
WORD = r"[^\s\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]+"  # stays in one piece; Chinese breaks anywhere


@cache
def all_words() -> dict:
    return json.loads((asset("web") / "words.json").read_text(encoding="utf-8"))


def say(lang: str, key: str, **values: object) -> str:
    """An interface string, from the same file the page uses."""
    table = all_words()[lang if lang in all_words() else "en"]
    return re.sub(r"\{(\w+)\}", lambda m: str(values.get(m[1], m[0])), table.get(key, key))


def system_lang() -> str:
    """zh or en, as the system has it: for help and errors that belong to no question."""
    names = (os.environ.get(name) for name in ("LC_ALL", "LC_MESSAGES", "LANG"))
    name = next(filter(None, names), None) or locale.getlocale()[0] or ""
    return "zh" if name.lower().startswith(("zh", "chinese")) else "en"


def width(char: str) -> int:
    """Cells a character takes. Chinese quotes and dashes count as wide, box lines do not."""
    return 2 if unicodedata.east_asian_width(char) in "WFA" and char != "─" else 1


class Terminal:
    def __init__(
        self, out: TextIO | None = None, *, lang: str = "zh", colour: bool | None = None, speed: float = 0
    ) -> None:
        self.out = out or sys.stdout
        self.lang = lang  # until there is a session
        self.colour = self.out.isatty() and "NO_COLOR" not in os.environ if colour is None else colour
        self.pause = 1 / speed if speed else 0  # seconds per character; 0 prints at once
        self.columns = min(shutil.get_terminal_size((80, 24)).columns, 88) - 2
        self.at = 0  # current column
        self.gap = False  # whether the last line was left empty
        self.session: Session | None = None
        self.drawer: dict[str, list[dict]] = {}  # what each person did in their room, not yet printed
        self.queue: list[str] = []  # people still to be read, in order
        self.speaking = ""  # whose words are being printed
        self.spoke = False  # whether any of them are out already
        self.held = ""  # the start of a word whose end has not come yet

    # ── writing ──────────────────────────────────────────────────────────────

    def paint(self, text: str, style: str) -> str:
        return f"\x1b[{style}m{text}\x1b[0m" if self.colour and style else text

    def line(self, text: str = "", style: str = "", indent: int = 2) -> None:
        """A line of its own, or, without text, one empty line and never two."""
        self.end()
        if text:
            self.flow(text, indent, style)
            self.end()
        elif not self.gap:
            self.out.write("\n")
            self.gap = True

    def end(self) -> None:
        held, self.held = self.held, ""
        if held:
            self.flow(held, 4)
        if self.at:
            self.out.write("\n")
            self.at = 0

    def flow(self, text: str, indent: int, style: str = "") -> None:
        """Write running text, wrapped by hand because Chinese has no spaces to break at."""
        for token in re.findall(rf"\n|{WORD}|.", text):
            size = sum(width(c) for c in token)
            if token == "\n":
                self.end() if self.at else self.line()
                continue
            if self.at + size > self.columns and token not in NOT_FIRST:
                self.end()
            if not self.at:
                if token.isspace():
                    continue
                self.out.write(" " * indent)
                self.at = indent
            self.out.write(self.paint(token, style))
            self.at += size
            self.gap = False
            if self.pause:
                self.out.flush()
                time.sleep(self.pause * len(token))
        self.out.flush()

    # ── events ───────────────────────────────────────────────────────────────

    def show(self, event: dict) -> None:
        kind = event["type"]
        if kind.startswith("room.") or kind == "absent":
            self.drawer.setdefault(event["by"], []).append(event)
            self._read_rooms()
        else:
            getattr(self, "_" + kind.replace(".", "_"), lambda _: None)(event)

    def words(self, key: str, **values: object) -> str:
        return say(self.session.lang if self.session else self.lang, key, **values)

    def name(self, id: str | None) -> str:
        person = self.session.person(id) if self.session else None
        return person.name if person else ""

    def begin(self, who: str) -> bool:
        """False when the same words are starting over. What is printed cannot be taken back."""
        again, spoke = who == self.speaking, self.spoke
        self.speaking, self.spoke = who, False
        if again and spoke:
            self.line(self.words("again"), DIM)
        return not again

    def speak(self, text: str) -> None:
        """Print a piece of what somebody says. A piece may end inside a word, so the last one waits."""
        self.spoke = True
        text, self.held = self.held + text, ""
        whole = re.search(rf"(?:{WORD})?$", text).start()
        self.flow(text[:whole], 4)
        self.held = text[whole:]

    def act(self, key: str) -> None:
        title = self.words(key)
        rule = "─" * (self.columns - 6 - sum(width(c) for c in title))
        self.line()
        self.out.write("  " + self.paint(f"── {title} {rule}", DIM) + "\n")
        self.line()

    def _cast(self, event: dict) -> None:
        self.session = Session.model_validate(event["session"])
        self.queue = [p.id for p in self.session.people]
        self.line()
        self.line(self.session.topic, "1")
        if self.session.context:
            self.line(self.session.context, DIM)
        self.act("act.rooms")

    def _read_rooms(self) -> None:
        while self.queue:
            person = self.session.person(self.queue[0])
            waiting = self.drawer.get(person.id) or []
            if not waiting:
                return
            event = waiting.pop(0)
            if event["type"] == "room.start" and self.begin("room " + person.id):
                self.line(self.words("person", name=person.name, age=person.age or "").strip(), LAMP)
                self.line(person.who, DIM)
                self.line()
            elif event["type"] == "room.delta":
                self.speak(event["text"])
            elif event["type"] != "room.start":
                if event["type"] == "absent":
                    self.line(person.name + self.words("colon") + self.words("room.absent"), DIM)
                elif event["room"]["line"]:
                    self.line()
                    self.line(self.words("room.line") + self.words("colon") + event["room"]["line"], LAMP, 4)
                self.line()
                self.queue.pop(0)

    def _doors(self, _: dict) -> None:
        self.act("act.table")

    def _turn_start(self, event: dict) -> None:
        if self.begin(f"turn {event['n']} {event['by']}"):
            self.line(self.name(event["by"]), LAMP)

    def _turn_delta(self, event: dict) -> None:
        self.speak(event["text"])

    def _turn_done(self, event: dict) -> None:
        turn = event["turn"]
        if turn["to"]:
            quote = f"{self.words('colon')}“{turn['quote']}”" if turn["quote"] else ""
            note = f"↳ {self.words('move.' + (turn['move'] or 'add'))} {self.name(turn['to'])}{quote}"
            self.line(note, MOVE_COLOURS.get(turn["move"], DIM), 4)
        self.line()

    def _turn_lost(self, event: dict) -> None:
        self.line(self.words("turn.lost", name=self.name(event["by"])), DIM)
        self.line()

    def _home(self, _: dict) -> None:
        self.act("act.leave")

    def _exit_done(self, event: dict) -> None:
        leaving = event["exit"]
        self.line(self.name(event["by"]), LAMP)
        self.flow(leaving["unsaid"], 4)
        if leaving["next"]:
            self.line(f"→ {leaving['next']}", DIM, 4)
        self.line()

    def _exit_lost(self, event: dict) -> None:
        self.line(self.name(event["by"]) + self.words("colon") + self.words("slip.none"), DIM)
        self.line()

    def _report_start(self, _: dict) -> None:
        if self.begin("report"):
            self.act("act.report")
        self.unprinted = ""

    def _report_delta(self, event: dict) -> None:
        """Markdown is only readable a line at a time, so the report arrives in lines."""
        self.spoke = True
        *lines, self.unprinted = (self.unprinted + event["text"]).split("\n")
        for line in lines:
            self.markdown(line)

    def _warning(self, event: dict) -> None:
        self.markdown(self.unprinted)
        self.unprinted = ""
        self.line(self.words("warning." + event["code"]), DIM)

    def _report_done(self, _: dict) -> None:
        self.markdown(self.unprinted)

    def markdown(self, line: str) -> None:
        if heading := re.match(r"#+\s*(.+)", line):
            self.line(heading[1], LAMP)
        elif line.strip():
            for i, part in enumerate(line.split("**")):
                self.flow(part, 2, "1" if i % 2 else "")
        self.line() if line.strip() or not self.at else None

    def _finished(self, event: dict) -> None:
        recorded = event["session"]["recorded"] or {}
        self.line()
        self.line()
        self.line(
            f"{recorded.get('model', '')} · {recorded.get('date', '')} · {recorded.get('how', '')}", DIM
        )
        self.line(self.words("made.up"), DIM)

    def _error(self, event: dict) -> None:
        self.line()
        self.line(self.words("error." + event["code"]), PUSH)
        if event.get("detail"):
            self.line(event["detail"], DIM)
