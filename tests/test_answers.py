"""Nothing the model says about itself is taken on trust."""

from __future__ import annotations

import pytest

from tuiyanju.answers import find_person, read_cast, read_exit, read_mark, read_room, read_turn
from tuiyanju.session import Axis, Person, Room, Session, Turn

from .fake import NAMES, cast_answer


def a_session() -> Session:
    session = Session(
        id="t", topic="要不要？", axes=[Axis(id=f"a{i}", left="左", right="右") for i in (1, 2, 3)]
    )
    blank = dict.fromkeys(("who", "stake", "fear", "knows", "blind", "voice"), "……")
    for i, name in enumerate(NAMES[:4], 1):
        room = Room(text="……", stance={"a1": -2, "a2": 0, "a3": None})
        session.people.append(Person(id=f"p{i}", name=name, room=room, **blank))
    session.turns = [
        Turn(n=1, by="p1", text="群里还有人说，又没大伤，至于吗。"),
        Turn(n=2, by="p2", text="这个要上会，咱们一条一条来。", to="p1"),
    ]
    return session


@pytest.mark.parametrize(
    ("value", "mark"),
    [
        (-2, -2), (2, 2), (0, 0), ("1", 1), ("+1", 1), (1.0, 1), ("−2", -2),
        (3, None), (-3, None), (1.5, None), (True, None), (None, None), ("左", None), ("", None), ([1], None),
    ],
)  # fmt: skip
def test_a_mark_is_an_integer_or_unknown(value, mark):
    assert read_mark(value) == mark


def test_a_missing_mark_stays_unknown():
    room = read_room("我说完了。", {"stance": {"a1": 1}}, a_session())
    assert room.stance == {"a1": 1, "a2": None, "a3": None}
    assert read_room("我说完了。", {}, a_session()).stance == {"a1": None, "a2": None, "a3": None}


def test_a_false_quote_is_dropped():
    session = a_session()
    speaker = session.people[2]
    true = {"to": "何丽娟", "move": "顶", "quote": "又没大伤,至于吗"}
    assert read_turn("……", true, session, speaker, "first").quote == "又没大伤，至于吗"
    for quote in (
        "伤得很重",
        "这个要上会",
        None,
        ["又没大伤"],
    ):  # invented; said by somebody else; not a text
        turn = read_turn("……", true | {"quote": quote}, session, speaker, "first")
        assert (turn.to, turn.move, turn.quote) == ("p1", "push", None)


def test_nobody_can_answer_someone_who_has_not_spoken():
    turn = read_turn("……", {"to": "罗建平", "move": "让"}, a_session(), a_session().people[2], "first")
    assert (turn.to, turn.move) == (None, None)


@pytest.mark.parametrize(
    ("said", "id"),
    [
        ("何丽娟", "p1"),
        ("何丽娟女士", "p1"),
        ("小何", "p1"),
        ("沈主任", "p2"),
        ("大家", None),
        ("", None),
        (None, None),
    ],
)
def test_who_a_name_means(said, id):
    found = find_person(said, a_session())
    assert (found.id if found else None) == id


LEAVING = {"unsaid": "我没敢说。", "next": "回家", "moved_by": "何丽娟", "moved_quote": "又没大伤"}


def test_changed_their_mind_is_worked_out_not_believed():
    session = a_session()
    person = session.people[2]
    person.exit = read_exit(LEAVING | {"stance": {"a1": -2, "a2": 0, "a3": 1}}, session, person)
    assert session.moved(person) == []  # a3 was unknown before, so nothing is known to have changed
    assert (person.exit.moved_by, person.exit.moved_quote) == (None, None)

    person.exit = read_exit(LEAVING | {"stance": {"a1": -1, "a2": 0, "a3": 1}}, session, person)
    assert session.moved(person) == ["a1"]
    assert (person.exit.moved_by, person.exit.moved_quote) == ("p1", "又没大伤")

    person.exit = read_exit(LEAVING | {"stance": {"a1": -1}, "moved_quote": "我编的一句"}, session, person)
    assert (person.exit.moved_by, person.exit.moved_quote) == ("p1", None)


def test_a_slip_without_the_unsaid_is_sent_back():
    with pytest.raises(ValueError, match="unsaid"):
        read_exit({"stance": {"a1": 1}}, a_session(), a_session().people[0])


def test_cast_names_what_is_wrong():
    good = cast_answer(5)
    assert [p.id for p in read_cast(good, 5, "zh")["people"]] == ["p1", "p2", "p3", "p4", "p5"]
    assert len(read_cast(cast_answer(6), 5, "zh")["people"]) == 5
    with pytest.raises(ValueError, match="5 个人，现在只有 4 个"):
        read_cast(cast_answer(4), 5, "zh")
    assert len(read_cast(cast_answer(4), 5, "zh", last_try=True)["people"]) == 4
    with pytest.raises(ValueError, match="缺少 fear"):
        read_cast(good | {"people": [good["people"][0] | {"fear": ""}]}, 5, "zh")
    with pytest.raises(ValueError, match="重名"):
        read_cast(good | {"people": [good["people"][0]] * 5}, 5, "zh")
    with pytest.raises(ValueError, match="axes"):
        read_cast(good | {"axes": []}, 5, "zh")


def test_a_description_that_names_somebody_else_is_sent_back_then_cleaned():
    cast = cast_answer(4)
    cast["people"][0]["knows"] = "她看见沈国华签了字。"
    cast["axes"][0]["left"] = "听马德顺的"
    with pytest.raises(ValueError, match="沈国华的名字写进了别处"):
        read_cast(cast, 4, "zh")
    cleaned = read_cast(cast, 4, "zh", last_try=True)
    assert cleaned["people"][0].knows == "她看见那个人签了字。"
    assert cleaned["axes"][0].left == "听那个人的"


def test_a_latin_name_inside_another_word_is_not_a_name():
    cast = cast_answer(4)
    cast["people"][0]["name"], cast["people"][1]["knows"] = "Dan", "She teaches a dance class."
    assert read_cast(cast, 4, "en")["people"][1].knows == "She teaches a dance class."


@pytest.mark.parametrize("wrong", [3, "x", {"left": "a"}, None, [3, "x"]])
@pytest.mark.parametrize("field", ["axes", "people"])
def test_a_cast_of_the_wrong_shape_is_sent_back(field, wrong):
    with pytest.raises(ValueError, match=field):
        read_cast(cast_answer(5) | {field: wrong}, 5, "zh")


def english_cast(*names: str, **card: str) -> dict:
    data = cast_answer(len(names))
    for person, name in zip(data["people"], names, strict=True):
        person["name"] = name
    data["people"][1] |= card
    return data


def test_a_first_name_is_a_name_too():
    names = ("Linda Marsh", "Geoff Pritchard", "Zhou Min", "Zhou Qian")
    told = "Linda remortgaged the pub and told me. So did Ms Marsh's bank."
    with pytest.raises(ValueError, match="Linda"):
        read_cast(english_cast(*names, knows=told), 4, "en")
    kept = read_cast(english_cast(*names, knows=told), 4, "en", last_try=True)["people"][1].knows
    assert kept == "someone remortgaged the pub and told me. So did Ms someone's bank."
    # What two of them share names nobody, and neither does a part of another word.
    fine = "The Zhou family lives in Marshfield, next to the mines."
    assert read_cast(english_cast(*names, knows=fine), 4, "en")["people"][1].knows == fine
