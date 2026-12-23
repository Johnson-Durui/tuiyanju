"""A recording that has been touched does not add up, and a leak is found."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from tuiyanju import __main__ as cli
from tuiyanju.check import leaks, same_again
from tuiyanju.session import Session

from .fake import Fake, alone, perform, refuse, stream


async def test_an_honest_recording_adds_up():
    fake = Fake()
    session, _ = await perform(fake)
    assert len(fake.log) == 21
    assert await same_again(session, fake.log) == ""
    assert leaks(session, fake.log) == []


async def test_a_recording_with_trouble_in_it_adds_up_too():
    def trouble(kind, who, n):
        if (kind, who, n) == ("room", "何丽娟", 1):
            return stream("我说到一半", finish=None, done=False)
        if (kind, who) in (("room", "马德顺"), ("exit", "沈国华")):
            return refuse(500)
        if (kind, who, n) == ("exit", "田敏", 1):
            return stream("不想说")
        return None

    fake = Fake(trouble)
    fake.usual = lambda kind, who, text, usual=fake.usual: usual(
        "exit" if kind == "repair" else kind, who, text
    )
    session, _ = await perform(fake)
    assert session.person("p3").absent and session.person("p2").exit is None and session.person("p5").exit
    assert await same_again(session, fake.log) == ""


async def test_a_session_played_in_two_goes_adds_up():
    first = Fake(lambda kind, who, n: refuse(500) if kind == "report" else None)
    session, _ = await perform(first)
    second = Fake()
    session, _ = await perform(second, session=session)
    assert await same_again(session, first.log + second.log) == ""


async def test_a_changed_word_is_noticed():
    fake = Fake()
    session, _ = await perform(fake)

    touched = session.model_copy(deep=True)
    touched.person("p1").exit.unsaid = "我什么都说了。"
    assert await same_again(touched, fake.log) == "the session differs in: people"

    calls = copy.deepcopy(fake.log)
    calls[1]["answer"] = calls[1]["answer"].replace("屋里话", "别的话")
    assert "not in the log" in await same_again(session, calls)

    assert "did not make" in await same_again(session, [*fake.log, fake.log[3]])


@pytest.mark.parametrize("act", ["room", "turn", "exit"])
async def test_a_leak_is_found(act):
    fake = Fake()
    session, _ = await perform(fake)
    calls = copy.deepcopy(fake.log)
    call = next(c for c in calls if c["act"] == act)
    other = next(p for p in session.people if p.id != call["by"])
    call["messages"][-1]["content"] += f"\n顺便告诉你：{alone(other.name)}"
    [leak] = leaks(session, calls)
    assert (leak["act"], leak["by"], leak["of"]) == (act, call["by"], other.id)


async def test_before_the_doors_open_a_name_is_already_too_much():
    fake = Fake()
    session, _ = await perform(fake)
    calls = copy.deepcopy(fake.log)
    room = next(c for c in calls if c["act"] == "room" and c["by"] == "p1")
    turn = next(c for c in calls if c["act"] == "turn" and c["by"] == "p1")
    room["messages"][0]["content"] += "\n与沈国华形成正面冲突"  # what 2.0 did
    turn["messages"][0]["content"] += "\n与沈国华形成正面冲突"  # by now everybody knows the name
    assert [(k["act"], k["of"]) for k in leaks(session, calls)] == [("room", "p2")]


@pytest.mark.parametrize(
    ("card", "secret"),
    [
        ("每天早上遛狗从南门的岗亭前面经过", "那份名单我锁在办公室的抽屉里，跟谁也没提。"),
        ("Walks his dog past the pub every morning", "The list is in my bureau. I never told the council."),
    ],
)
async def test_what_is_on_the_card_is_no_secret(card, secret):
    """Everybody at the table knows who somebody is, also when that person repeats it alone."""
    fake = Fake()
    session, _ = await perform(fake)
    session.people[1].who = card
    session.people[1].room.text = f"{card}. {secret}"
    [room, turn] = [
        next(c for c in fake.log if c.get("by") == "p1" and c["act"] == act) for act in ("room", "turn")
    ]
    turn["messages"][-1]["content"] += f"\n- 沈国华，{card}"
    assert leaks(session, fake.log) == []

    turn["messages"][-1]["content"] += secret
    room["messages"][-1]["content"] += card  # with the doors shut the card is a secret too
    assert {(k["act"], k["of"]) for k in leaks(session, fake.log)} == {("room", "p2"), ("turn", "p2")}


async def test_words_said_aloud_are_no_leak():
    fake = Fake()
    session, _ = await perform(fake)
    session.turns[0].text += "我爱人让我别再吵了，说传出去不好听。"
    session.person(session.turns[0].by).knows = "我爱人让我别再吵了，说传出去不好听。"
    call = next(c for c in fake.log if c["act"] == "turn" and c["n"] == 3)
    call["messages"][-1]["content"] += session.turns[0].text
    assert leaks(session, [call]) == []


RUNS = Path(__file__).parent.parent / "web/runs"
RECORDED = [log.with_name(log.name.replace(".calls", "")) for log in sorted(RUNS.glob("*.calls.json"))]


@pytest.mark.parametrize("path", RECORDED, ids=lambda path: path.stem)
async def test_every_session_on_the_page_adds_up(path):
    session = Session.model_validate_json(path.read_text("utf-8"))
    calls = json.loads(path.with_suffix(".calls.json").read_text("utf-8"))
    assert len(calls) == session.recorded.calls
    assert await same_again(session, calls) == ""
    assert leaks(session, calls) == []


def test_an_english_session_has_no_chinese_signs_in_the_terminal(capsys):
    assert cli.main(["replay", str(RUNS / "pub.json")]) == 0
    shown = capsys.readouterr().out
    assert "Linda Marsh" in shown
    assert not [sign for sign in shown if "\u3000" <= sign <= "\uffef"]
