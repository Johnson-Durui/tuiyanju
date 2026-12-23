"""The claim the whole project rests on: who gets to see what, checked on the real requests."""

from __future__ import annotations

import shutil

import pytest

from tuiyanju import prompts

from .fake import NAMES, PRIVATE, Fake, alone, perform


def secrets_of(name: str) -> list[str]:
    """Everything about a person that nobody else at the table may know."""
    return [f"密{field}{name[0]}" for field in PRIVATE] + [
        alone(name)[:4],
        f"底线{name[0]}",
        f"没说的{name[0]}",
    ]


@pytest.mark.parametrize(("size", "people", "turns"), [("short", 4, 6), ("normal", 5, 9), ("long", 6, 14)])
async def test_every_line_is_its_own_call(size, people, turns):
    fake = Fake()
    session, events = await perform(fake, size=size)
    assert events[-1]["type"] == "finished"
    assert [len(fake.of(k)) for k in ("cast", "room", "open", "answer", "exit", "report")] == [
        1, people, 1, turns - 1, people, 1,
    ]  # fmt: skip
    assert len(session.turns) == turns
    assert all(r["body"]["model"] == "fake-1" for r in fake.requests)


async def test_a_room_knows_nothing_about_anyone_else():
    fake = Fake()
    await perform(fake)
    rooms = fake.of("room")
    assert sorted(r["who"] for r in rooms) == sorted(NAMES[:5])
    for request in rooms:
        assert request["who"] in request["text"]
        for other in set(NAMES[:5]) - {request["who"]}:
            assert other not in request["text"]
            assert f"公开身份{other[0]}" not in request["text"]
            for secret in secrets_of(other):
                assert secret not in request["text"], f"{request['who']} was shown {secret}"


async def test_at_the_table_you_know_your_own_words_and_what_was_said_aloud():
    fake = Fake()
    session, _ = await perform(fake)
    requests = fake.of("open") + fake.of("answer")
    for request, turn in zip(requests, session.turns, strict=True):
        who = request["who"]
        assert session.person(turn.by).name == who
        assert alone(who) in request["text"]
        for earlier in session.turns[: turn.n - 1]:
            assert earlier.text in request["text"]
        for later in session.turns[turn.n - 1 :]:
            assert later.text not in request["text"]
        for other in set(NAMES[:5]) - {who}:
            assert f"公开身份{other[0]}" in request["text"]
            for secret in secrets_of(other):
                assert secret not in request["text"], f"{who} was shown {secret}"


async def test_everyone_leaves_alone():
    fake = Fake()
    session, _ = await perform(fake)
    exits = fake.of("exit")
    assert sorted(r["who"] for r in exits) == sorted(NAMES[:5])
    for request in exits:
        assert alone(request["who"]) in request["text"]
        assert all(turn.text in request["text"] for turn in session.turns)
        for other in set(NAMES[:5]) - {request["who"]}:
            for secret in secrets_of(other):
                assert secret not in request["text"], f"{request['who']} was shown {secret}"


async def test_only_the_report_reads_everything():
    fake = Fake()
    await perform(fake)
    [report] = fake.of("report")
    for name in NAMES[:5]:
        assert alone(name) in report["text"]
        assert f"没说的{name[0]}" in report["text"]


async def test_a_question_cannot_open_a_door():
    """Placeholders typed into the question stay text; they are never filled in."""
    fake = Fake()
    await perform(fake, topic="要不要 {knows} {transcript} {roster}？")
    for request in fake.of("room"):
        assert "要不要 {knows} {transcript} {roster}？" in request["text"]


def test_a_changed_prompt_counts_from_the_next_request(tmp_path, monkeypatch):
    shutil.copytree(prompts.asset("prompts"), tmp_path / "prompts")
    monkeypatch.setattr(prompts, "asset", lambda name: tmp_path / name)
    assert "英文" in prompts.fill("language", language="英文")
    (tmp_path / "prompts/language.md").write_text("只说{language}。", encoding="utf-8")
    assert prompts.fill("language", language="英文") == "只说英文。"
