"""Does a recording add up? Three checks against the log of its model calls.

    python -m tuiyanju check web/runs/delivery.json

The log (delivery.calls.json, next to the session) holds every request and every answer, word for
word. The engine plays the session again and is given the logged answers instead of a model:

1. every request it makes must be in the log, word for word, and none may be left over,
2. the session it arrives at must be the one in the file,
3. no request may carry words that another person kept to themselves.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from .engine import play
from .errors import LLMError
from .llm import LLM
from .session import Person, Session
from .text import fold

RUN = 10  # characters in a row, spaces and punctuation width ignored; shorter runs meet by chance
SHORT = 6
KEPT = ("stake", "fear", "knows", "blind", "voice", "why")  # what a person never says about themselves


class Tape(LLM):
    """Answers from the log. A request that was never made gets no answer."""

    def __init__(self, session: Session, calls: list[dict]) -> None:
        super().__init__("http://tape", session.recorded.model, attempts=99, sleep=self._at_once)
        self.left = list(calls)

    async def _at_once(self, _: float) -> None:
        pass

    async def _once(self, messages: list[dict], schema: dict | None) -> AsyncIterator[str]:
        call = next((c for c in self.left if c["messages"] == messages), None)
        if call is None:
            raise LLMError("unrecorded", messages[-1]["content"][:80])
        self.left.remove(call)
        yield call["answer"]
        if call["error"]:
            asked_again = any(c["messages"] == messages for c in self.left)
            raise LLMError(call["error"], again=asked_again)


async def same_again(session: Session, calls: list[dict]) -> str:
    """'' if the engine, given the logged answers, makes the same requests and the same session."""
    tape = Tape(session, calls)
    again = Session(**session.model_dump(include={"id", "lang", "topic", "context", "size"}))
    left = -1
    while tape.left and len(tape.left) != left:  # a session that broke off was played more than once
        left = len(tape.left)
        async for event in play(again, tape):
            if event.get("code") == "unrecorded":
                return f"a request that is not in the log: {event['detail']}"
    await tape.close()
    extra = [call for call in tape.left if not call["error"]]  # one that failed may never have been repeated
    if extra:
        return f"{len(extra)} logged calls the engine did not make"
    ours, theirs = again.model_dump(exclude={"recorded"}), session.model_dump(exclude={"recorded"})
    wrong = [field for field in ours if ours[field] != theirs[field]]
    return f"the session differs in: {', '.join(wrong)}" if wrong else ""


def leaks(session: Session, calls: list[dict]) -> list[dict]:
    """Private words of one person inside a request made for another.

    Before the doors open, a name or an occupation is already too much. At the table and afterwards
    both are known, also in the words somebody repeats when alone; what someone thinks, fears or said
    alone still is not, unless they said it aloud.
    """
    found = []
    for call in calls:
        me = session.person(call.get("by"))
        if not me:
            continue  # casting comes before the people, the report reads everything on purpose
        sent = fold("\n".join(m["content"] for m in call["messages"]))[0]
        heard = [turn.text for turn in session.turns if _heard(call, turn.n)]
        axes = [end for axis in session.axes for end in (axis.left, axis.right)]
        cards = [part for p in session.people for part in (p.name, p.who)] if call["act"] != "room" else []
        fair = fold("\n".join([session.topic, session.context, *axes, *cards, *heard, *_own(me)]))[0]
        for other in session.people:
            if other is me:
                continue
            hidden = _own(other)[2:] if call["act"] != "room" else _own(other)
            for text in hidden:
                words = fold(text)[0]
                if len(words) < SHORT and text != other.name:
                    continue  # "再说吧" is nobody's secret
                size = min(RUN, len(words))
                runs = (words[i : i + size] for i in range(len(words) - size + 1))
                shared = next((run for run in runs if run and run in sent and run not in fair), "")
                if shared:
                    found.append({"act": call["act"], "by": me.id, "of": other.id, "words": shared})
    return found


def _heard(call: dict, n: int) -> bool:
    return call["act"] == "exit" or (call["act"] == "turn" and n < call["n"])


def _own(person: Person) -> list[str]:
    """Everything that is this person's. The first two are known to all once the doors are open."""
    alone = [person.room.text, person.room.line] if person.room else []
    after = [person.exit.unsaid, person.exit.next] if person.exit else []
    return [person.name, person.who, *(getattr(person, field) for field in KEPT), *alone, *after]
