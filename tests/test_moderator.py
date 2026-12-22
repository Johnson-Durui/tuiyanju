"""Turn-taking, checked over thousands of random tables."""

from __future__ import annotations

import random
from itertools import pairwise

import pytest

from tuiyanju.moderator import BACK_AND_FORTH, distance, next_speaker
from tuiyanju.session import QUORUM, SIZES, Person, Room, Turn


def person(id: str, *marks: int | None) -> Person:
    stance = {f"a{i}": mark for i, mark in enumerate(marks, 1)}
    blank = dict.fromkeys(("who", "stake", "fear", "knows", "blind", "voice"), "")
    return Person(id=id, name=id, room=Room(text="…", stance=stance), **blank)


def turn(n: int, by: str, to: str | None = None) -> Turn:
    return Turn(n=n, by=by, text="…", to=to)


def test_the_most_outspoken_of_the_widest_pair_opens():
    people = [person("p1", 0, 1, 0), person("p2", -2, -2, -1), person("p3", 2, 1, 2)]
    speaker, why = next_speaker(people, [])
    assert (speaker.id, why) == ("p2", "opens")


def test_the_first_round_goes_to_whoever_stands_farthest_away():
    people = [person("p1", -2, -2, -2), person("p2", 0, 0, 0), person("p3", 2, 2, 2)]
    speaker, why = next_speaker(people, [turn(1, "p1")])
    assert (speaker.id, why) == ("p3", "first")


def test_after_the_first_round_the_person_addressed_answers():
    people = [person(f"p{i}", i - 2, 0, 0) for i in range(4)]
    turns = [turn(1, "p0"), turn(2, "p1", "p0"), turn(3, "p2", "p0"), turn(4, "p3", "p1")]
    speaker, why = next_speaker(people, turns)
    assert (speaker.id, why) == ("p1", "addressed")


def test_an_unknown_mark_is_not_a_zero():
    assert distance(person("p1", None, 2, 0), person("p2", 2, -2, None)) == 4


@pytest.mark.parametrize("count", range(QUORUM, 7))  # fewer than invited: some never came
@pytest.mark.parametrize("answers_last", [1.0, 0.7, 0.0])
def test_guarantees(count, answers_last):
    rng = random.Random(f"{count}{answers_last}")
    length = max(size.turns for size in SIZES.values())
    for _ in range(1000):
        people = [
            person(f"p{i}", *(rng.choice([None, -2, -1, 0, 1, 2]) for _ in "abc")) for i in range(count)
        ]
        turns: list[Turn] = []
        for n in range(1, length + 1):
            speaker, _ = next_speaker(people, turns)
            spoken = [t.by for t in turns if t.by != speaker.id]
            to = None
            if spoken and rng.random() > 0.1:  # now and then nobody can tell who was meant
                to = spoken[-1] if rng.random() < answers_last else rng.choice(spoken)
            turns.append(turn(n, speaker.id, to))
            said = [[t.by for t in turns].count(p.id) for p in people]
            if n >= count:
                assert min(said) >= 1, "someone was not heard in the first round"
                assert max(said) - min(said) <= 2, "someone ran ahead of the quietest person"
        voices = [t.by for t in turns]
        assert all(a != b for a, b in pairwise(voices)), "someone spoke twice in a row"
        run = 2
        for i in range(2, length):
            run = run + 1 if voices[i] == voices[i - 2] else 2
            assert run <= BACK_AND_FORTH + 1, "two people kept the table to themselves"


def test_same_table_same_order():
    people = [person("p1", 1, 0, 0), person("p2", -1, 2, 0), person("p3", 0, 0, 2)]
    turns = [turn(1, "p1"), turn(2, "p2", "p1")]
    assert {next_speaker(people, turns)[0].id for _ in range(20)} == {"p3"}
