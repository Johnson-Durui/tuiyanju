"""The play, in five acts. Every line anyone says is a separate model call.

    cast    one call picks the people and the conflict
    rooms   everybody talks alone, at the same time, unheard
    table   the doors open; one line at a time, each spoken from its own private context
    leave   everybody goes home and is asked again, alone
    report  one call reads all three records side by side

`play` tells a session from its beginning, as a stream of events. What the document already holds is
told from the document; only what is missing is asked of the model. A new question, a session that
broke off halfway and the replay of a finished one are therefore the same function.
"""

from __future__ import annotations

import asyncio
import secrets
from collections.abc import AsyncIterator, Iterable, Iterator
from datetime import datetime

from . import answers, prompts
from .errors import LLMError
from .llm import AGAIN, CUT, LLM
from .moderator import next_speaker
from .session import QUORUM, SIZES, Person, Recorded, Session, today
from .text import Spoken, guess_lang

Events = AsyncIterator[dict]
PIECE = 4  # characters per step when words that are already written down are told again
HOW = {
    "zh": "{n} 次单独的模型调用：屋里的每段独白、桌上的每句话、散场后的每张纸条，各是一次。",
    "en": "{n} separate model calls: every monologue, every line at the table and every slip is its own.",
}


def new_session(topic: str, context: str = "", size: str = "normal", id: str = "") -> Session:
    topic, context = " ".join(topic.split()), context.strip()
    stamp = f"{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}"
    return Session(id=id or stamp, lang=guess_lang(topic), topic=topic, context=context, size=size)


async def play(session: Session, llm: LLM | None = None) -> Events:
    """Perform the session. Ends with `finished`, or with `error` when it cannot go on.

    After an error everything that was said is still in the document; play it again and it goes on
    from there. A finished session needs no model.
    """
    earlier = session.recorded.calls if session.recorded else 0
    unlogged = max(earlier - len(llm.log), 0) if llm else earlier

    def count() -> None:
        if llm:
            session.recorded.calls = unlogged + len(llm.log)

    if llm:
        sign(session, llm)
    try:
        for act in (cast, rooms, table, leave, report):
            async for event in act(session, llm):
                count()
                yield event
    except LLMError as error:
        yield {"type": "error", "code": error.code, "detail": error.detail}
        return
    finally:
        count()
    if not session.finished:
        how = HOW.get(session.lang, HOW["en"])
        session.recorded.how = how.format(n=session.recorded.calls)
        session.finished = True
    yield {"type": "finished", "session": session.model_dump()}


def sign(session: Session, llm: LLM) -> None:
    """Which model and which day: written into the document itself, never taken from a form later."""
    models = session.recorded.model.split(" + ") if session.recorded else []
    calls = session.recorded.calls if session.recorded else 0
    if llm.model not in models:
        models.append(llm.model)
    session.recorded = Recorded(model=" + ".join(models), date=today(), calls=calls)


def need(llm: LLM | None) -> LLM:
    """The model, where the document has nothing more to tell."""
    if llm is None:
        raise LLMError("unfinished")
    return llm


def told(kind: str, words: str, label: dict, **more: object) -> Iterator[dict]:
    """Words that are already in the document, told as if they were being said."""
    yield {"type": f"{kind}.start", **label, **more}
    for i in range(0, len(words), PIECE):
        yield {"type": f"{kind}.delta", **label, "text": words[i : i + PIECE]}


# ── the acts ─────────────────────────────────────────────────────────────────


async def cast(session: Session, llm: LLM | None) -> Events:
    if not session.people:
        count, tries = SIZES[session.size].people, 0

        def read(data: dict) -> dict:
            nonlocal tries
            tries += 1
            return answers.read_cast(data, count, session.lang, last_try=tries > 1)

        ask = need(llm).ask_json(prompts.cast(session, count), answers.CAST_SCHEMA, read, act="cast")
        for field, value in (await ask).items():
            setattr(session, field, value)
    yield {"type": "cast", "session": session.bare().model_dump()}


async def rooms(session: Session, llm: LLM | None) -> Events:
    """Everybody at once. No request mentions anybody else."""

    async def alone(person: Person) -> Events:
        spoken = Spoken(session.lang)
        yield {"type": "room.start", "by": person.id}
        try:
            async for piece in llm.stream(prompts.room(session, person), act="room", by=person.id):
                if piece is AGAIN:
                    spoken = Spoken(session.lang)
                    yield {"type": "room.start", "by": person.id}
                elif piece is not CUT and (text := spoken.feed(piece)):
                    yield {"type": "room.delta", "by": person.id, "text": text}
            text, tail = spoken.close()
            if not text:
                raise LLMError("empty", "nothing was said")
        except LLMError as error:
            person.absent = True
            yield {"type": "absent", "by": person.id, "code": error.code, "detail": error.detail}
            return
        person.room = answers.read_room(text, tail, session)
        yield {"type": "room.done", "by": person.id, "room": person.room.model_dump()}

    waiting = []
    for person in session.people:
        if person.room:
            for event in told("room", person.room.text, {"by": person.id}):
                yield event
            yield {"type": "room.done", "by": person.id, "room": person.room.model_dump()}
        elif session.turns or session.finished:
            yield {"type": "absent", "by": person.id, "code": "", "detail": ""}
        else:
            person.absent = False
            waiting.append(person)
    if waiting:
        need(llm)
    lost = []
    async for event in together(alone(person) for person in waiting):
        if event["type"] == "absent":
            lost.append(LLMError(event["code"], event["detail"]))
        yield event
    if len(session.present) < QUORUM or any(error.for_all for error in lost):
        raise lost[-1] if lost else LLMError("empty")


async def table(session: Session, llm: LLM | None) -> Events:
    """One line at a time. The speaker sees their own monologue and what was said out loud."""
    yield {"type": "doors"}
    for turn in session.turns:
        for event in told("turn", turn.text, {"n": turn.n}, by=turn.by, why=turn.why):
            yield event
        yield {"type": "turn.done", "turn": turn.model_dump()}
    if session.finished or any(person.exit for person in session.people):
        return  # everybody has already gone home

    silent: dict[str, int] = {}  # people whose call failed at the table, and at which line: not asked again
    while len(session.turns) < SIZES[session.size].turns:
        seated = [p for p in session.present if p.id not in silent]
        if len(seated) < 2:
            return
        need(llm)
        speaker, why = next_speaker(seated, session.turns)
        n = len(session.turns) + 1
        spoken = Spoken(session.lang)
        yield {"type": "turn.start", "n": n, "by": speaker.id, "why": why}
        try:
            words = llm.stream(prompts.turn(session, speaker), act="turn", by=speaker.id, n=n)
            async for piece in words:
                if piece is AGAIN:
                    spoken = Spoken(session.lang)
                    yield {"type": "turn.start", "n": n, "by": speaker.id, "why": why}
                elif piece is not CUT and (text := spoken.feed(piece)):
                    yield {"type": "turn.delta", "n": n, "text": text}
            text, tail = spoken.close()
            if not text:
                raise LLMError("empty", "nothing was said")
        except LLMError as error:
            yield {"type": "turn.lost", "n": n, "by": speaker.id, "code": error.code, "detail": error.detail}
            if error.for_all or n in silent.values():
                raise  # two people in a row: this is not about one of them
            silent[speaker.id] = n
            continue
        turn = answers.read_turn(text, tail, session, speaker, why)
        session.turns.append(turn)
        yield {"type": "turn.done", "turn": turn.model_dump()}


async def leave(session: Session, llm: LLM | None) -> Events:
    """Home again. Each is asked separately; whether they moved is worked out from the marks."""
    yield {"type": "home"}

    async def alone(person: Person) -> Events:
        try:
            person.exit = await llm.ask_json(
                prompts.exit(session, person),
                answers.exit_schema(session.axes),
                lambda data: answers.read_exit(data, session, person),
                act="exit",
                by=person.id,
            )
        except LLMError as error:
            yield {"type": "exit.lost", "by": person.id, "code": error.code, "detail": error.detail}
            return
        yield {"type": "exit.done", "by": person.id, "exit": person.exit.model_dump()}

    for person in session.present:
        if person.exit:
            yield {"type": "exit.done", "by": person.id, "exit": person.exit.model_dump()}
        elif session.finished:
            yield {"type": "exit.lost", "by": person.id, "code": "", "detail": ""}
    waiting = [p for p in session.present if not (p.exit or session.finished)]
    if waiting:
        need(llm)
    lost = []
    async for event in together(alone(person) for person in waiting):
        if event["type"] == "exit.lost":
            lost.append(LLMError(event["code"], event["detail"]))
        yield event
    if lost and (any(error.for_all for error in lost) or not any(person.exit for person in session.people)):
        raise lost[-1]


async def report(session: Session, llm: LLM | None) -> Events:
    if session.report:
        for event in told("report", session.report, {}):
            yield event
    else:
        spoken = Spoken(session.lang, tail=False)
        yield {"type": "report.start"}
        async for piece in need(llm).stream(prompts.report(session), act="report"):
            if piece is AGAIN:
                spoken = Spoken(session.lang, tail=False)
                yield {"type": "report.start"}
            elif piece is CUT:
                yield {"type": "warning", "code": "report_cut"}
            elif text := spoken.feed(piece):
                yield {"type": "report.delta", "text": text}
        session.report, _ = spoken.close()
        if not session.report:
            raise LLMError("empty", "no report")
    yield {"type": "report.done", "report": session.report}


async def together(streams: Iterable[Events]) -> Events:
    """Run several event streams at the same time and pass their events on as they come."""
    queue: asyncio.Queue = asyncio.Queue()

    async def drain(stream: Events) -> None:
        try:
            async for event in stream:
                queue.put_nowait(event)
        except Exception as error:  # noqa: BLE001  handed to the reader below
            queue.put_nowait(error)
        finally:
            queue.put_nowait(None)

    tasks = [asyncio.create_task(drain(stream)) for stream in streams]
    try:
        for _ in tasks:
            while (event := await queue.get()) is not None:
                if isinstance(event, Exception):
                    raise event
                yield event
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
