"""Who speaks next. Plain rules, no model call.

1. Of the two people who stand farthest apart, the more outspoken one opens.
2. Everyone speaks once. The next voice is whoever stands farthest from the last one.
3. After that, whoever was just addressed answers,
4. unless the same two have gone back and forth four times, or they are already well ahead of
   the quietest person. Then the person who has said the least gets in.

What this guarantees, and tests/test_moderator.py proves: nobody speaks twice in a row, everybody
is heard in the first round, nobody ever gets more than two turns ahead of the quietest person.
"""

from __future__ import annotations

from .session import Person, Turn

BACK_AND_FORTH = 4


def distance(a: Person, b: Person) -> int:
    """How far apart two people stand. An unknown mark counts for nothing."""
    ours, theirs = a.room.stance, b.room.stance
    return sum(
        abs(ours[axis] - theirs[axis])
        for axis in ours
        if ours[axis] is not None and theirs.get(axis) is not None
    )


def outspoken(person: Person) -> int:
    return sum(abs(mark) for mark in person.room.stance.values() if mark is not None)


def next_speaker(people: list[Person], turns: list[Turn]) -> tuple[Person, str]:
    """Return who speaks next and why: opens, first, addressed or quiet."""
    if not turns:
        reach = {p.id: max((distance(p, q) for q in people if q is not p), default=0) for p in people}
        return max(people, key=lambda p: (reach[p.id], outspoken(p))), "opens"

    voices = [turn.by for turn in turns]
    last = turns[-1]
    said = {p.id: voices.count(p.id) for p in people}
    others = [p for p in people if p.id != last.by]
    before = next((p for p in people if p.id == last.by), None)

    unheard = [p for p in others if not said[p.id]]
    if unheard:
        return max(unheard, key=lambda p: distance(p, before) if before else 0), "first"

    recent = voices[-BACK_AND_FORTH:]
    duel = len(recent) == BACK_AND_FORTH and set(recent) == {last.by, last.to}
    for p in others:
        if p.id == last.to and not duel and said[p.id] <= min(said.values()) + 1:
            return p, "addressed"

    def quietness(p: Person) -> tuple[int, int]:
        return said[p.id], len(voices) - 1 - voices[::-1].index(p.id)

    rest = [p for p in others if not (duel and p.id == last.to)] or others
    return min(rest, key=quietness), "quiet"
