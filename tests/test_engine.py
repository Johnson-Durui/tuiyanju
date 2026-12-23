"""What happens when things go wrong: people who never answer, broken JSON, picky endpoints."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from tuiyanju.check import same_again
from tuiyanju.config import Settings
from tuiyanju.engine import new_session, play
from tuiyanju.errors import SetupError
from tuiyanju.llm import connect
from tuiyanju.session import Session

from .fake import NAMES, Fake, cast_answer, client, no_sleep, perform, refuse, stream


def types(events: list[dict]) -> list[str]:
    return list(dict.fromkeys(e["type"] for e in events))


async def test_a_whole_session():
    session, events = await perform(Fake())
    assert types(events) == [
        "cast", "room.start", "room.delta", "room.done", "doors", "turn.start", "turn.delta", "turn.done",
        "home", "exit.done", "report.start", "report.delta", "report.done", "finished",
    ]  # fmt: skip
    assert Session.model_validate(events[-1]["session"]) == session
    assert session.recorded.model == "fake-1" and session.recorded.how.startswith("21 次")
    assert session.turns[0].to is None and all(t.to and t.move and t.quote for t in session.turns[1:])
    for turn in session.turns[1:]:
        earlier = [t.text for t in session.turns if t.by == turn.to and t.n < turn.n]
        assert any(turn.quote in text for text in earlier)


async def test_what_is_streamed_is_what_is_kept():
    session, events = await perform(Fake())
    for person in session.people:
        shown = "".join(e["text"] for e in events if e["type"] == "room.delta" and e["by"] == person.id)
        assert shown.strip() == person.room.text and "立场" not in shown and "{" not in shown
    for turn in session.turns:
        shown = "".join(e["text"] for e in events if e["type"] == "turn.delta" and e["n"] == turn.n)
        assert shown.strip() == turn.text and "动作" not in shown and "{" not in shown


@pytest.mark.parametrize("trouble", [None, ("room", "马德顺"), ("exit", "田敏")])
async def test_a_replay_needs_no_model_and_tells_the_same_story(trouble):
    fake = Fake(lambda kind, who, n: refuse(400) if (kind, who) == trouble else None)
    session, live = await perform(fake)
    before = session.model_dump()
    again = [event async for event in play(session)]

    def story(events: list[dict]) -> list[dict]:
        """Everything but the size of the pieces, the reason of a failure and who was faster."""
        kept = [e | {"code": "", "detail": ""} for e in events if not e["type"].endswith(".delta")]
        kept[0]["session"]["recorded"] = None  # the live one was sent before the end was known
        doors, home = ([e["type"] for e in kept].index(name) for name in ("doors", "home"))
        rooms = sorted(kept[1:doors], key=lambda e: (e["by"], e["type"] != "room.start"))
        slips = sorted((e for e in kept[home:] if "exit" in e["type"]), key=lambda e: e["by"])
        rest = [e for e in kept[home:] if "exit" not in e["type"]]
        # A replay does not repeat the attempt that failed, only that nobody came.
        rooms = [e for e in rooms if (e["type"], e["by"]) != ("room.start", trouble and "p3")]
        return kept[:1] + rooms + kept[doors:home] + slips + rest

    assert story(again) == story(live)
    assert session.model_dump() == before


async def test_a_late_failure_costs_only_the_last_step():
    session, events = await perform(Fake(lambda kind, who, n: refuse(500) if kind == "report" else None))
    assert events[-1]["type"] == "error" and not session.finished
    assert len(session.turns) == 9 and all(person.exit for person in session.people)
    assert session.recorded.calls == 23  # 20 good ones and three attempts at the report

    healthy = Fake()
    session, events = await perform(healthy, session=session)
    assert [r["kind"] for r in healthy.requests] == ["report"]
    assert events[-1]["type"] == "finished" and session.finished and session.report
    assert session.recorded.calls == 24 and session.recorded.how.startswith("24 次")


async def test_stopping_halfway_and_going_on():
    fake, session = Fake(), new_session("小区要不要禁止外卖进门？", "一个小区。")
    llm = client(fake)
    playing = play(session, llm)
    async for event in playing:
        if event["type"] == "turn.done" and event["turn"]["n"] == 4:
            break
    await playing.aclose()
    await llm.close()
    said = [turn.model_dump() for turn in session.turns]

    told = [event async for event in play(session)]  # without a model: told up to where it stopped
    assert told[-1] == {"type": "error", "code": "unfinished", "detail": ""}
    assert [e["turn"] for e in told if e["type"] == "turn.done"] == said

    rest = Fake()
    session, events = await perform(rest, session=session)
    assert [len(rest.of(k)) for k in ("cast", "room", "open", "answer", "exit", "report")] == [
        0,
        0,
        0,
        5,
        5,
        1,
    ]
    assert [turn.model_dump() for turn in session.turns[:4]] == said
    assert events[-1]["type"] == "finished" and len(session.turns) == 9


async def test_people_who_could_not_come_are_asked_again():
    tired = Fake(lambda kind, who, n: refuse(500) if kind == "room" and who in NAMES[2:] else None)
    session, events = await perform(tired)
    assert events[-1]["type"] == "error" and [p.absent for p in session.people] == [
        False,
        False,
        True,
        True,
        True,
    ]
    rest = Fake()
    session, events = await perform(rest, session=session)
    assert sorted(r["who"] for r in rest.of("room")) == sorted(NAMES[2:5])
    assert events[-1]["type"] == "finished" and len(session.present) == 5


async def test_the_document_says_which_models_wrote_it():
    session, _ = await perform(Fake(lambda kind, who, n: refuse(500) if kind == "report" else None))
    assert (session.recorded.model, session.finished) == ("fake-1", False)
    llm = client(Fake())
    llm.model = "fake-2"
    async for _ in play(session, llm):
        pass
    assert (session.recorded.model, session.finished) == ("fake-1 + fake-2", True)


async def test_a_missing_person_leaves_an_empty_chair():
    fake = Fake(lambda kind, who, n: refuse(500) if (kind, who) == ("room", "马德顺") else None)
    session, events = await perform(fake)
    assert [e["by"] for e in events if e["type"] == "absent"] == ["p3"]
    assert events[-1]["type"] == "finished"
    gone = session.person("p3")
    assert gone.absent and gone.room is None and gone.exit is None
    assert "p3" not in {t.by for t in session.turns} | {t.to for t in session.turns}
    assert not any("马德顺" in r["text"] for r in fake.of("answer") + fake.of("exit"))
    assert len([r for r in fake.of("room") if r["who"] == "马德顺"]) == 3  # it was asked three times
    assert len(session.turns) == 9


async def test_two_people_are_not_a_table():
    fake = Fake(lambda kind, who, n: refuse(500, "tired") if kind == "room" and who in NAMES[2:] else None)
    _, events = await perform(fake)
    assert events[-1] == {"type": "error", "code": "server", "detail": "HTTP 500 tired"}
    assert "doors" not in types(events)


async def test_someone_who_fails_at_the_table_is_passed_over():
    fake = Fake(lambda kind, who, n: refuse(503) if (kind, who) == ("answer", "田敏") else None)
    session, events = await perform(fake)
    assert [e["by"] for e in events if e["type"] == "turn.lost"] == ["p5"]
    assert "p5" not in {t.by for t in session.turns}
    assert [t.n for t in session.turns] == list(range(1, 10))  # the others take the time that is left
    assert events[-1]["type"] == "finished" and session.person("p5").exit


def unplugged(*_):
    raise httpx.ConnectError("nobody there")


@pytest.mark.parametrize("act", ["room", "answer", "exit"])
async def test_when_the_model_goes_away_the_session_waits(act):
    """It is not one person's failure, so nobody is declared absent for it and nothing is lost."""
    there = {"room": 3, "answer": 4, "exit": 2}[act]

    def rule(kind, who, n):
        if kind == act and len(fake.of(act)) > there:
            unplugged()

    fake = Fake(rule)
    session, events = await perform(fake)
    assert events[-1]["type"] == "error" and events[-1]["code"] == "unreachable"
    assert not session.finished and not fake.of("report")
    assert [e["type"] for e in events].count("turn.lost") == (act == "answer")  # nobody else is tried
    before = session.model_dump()

    rest = Fake()
    session, events = await perform(rest, session=session)
    assert events[-1]["type"] == "finished" and len(session.present) == 5 and len(session.turns) == 9
    assert all(person.exit for person in session.people)
    assert [t.text for t in session.turns][: len(before["turns"])] == [t["text"] for t in before["turns"]]
    assert len(rest.of(act)) == {"room": 5, "answer": 8, "exit": 5}[act] - there  # only what was missing
    assert await same_again(session, fake.log + rest.log) == ""


async def test_two_failures_in_a_row_are_not_about_one_person():
    fake = Fake(lambda kind, who, n: refuse(500) if len(fake.of("answer")) > 3 else None)
    session, events = await perform(fake)
    assert [e["type"] for e in events].count("turn.lost") == 2
    assert events[-1]["type"] == "error" and len(session.turns) == 4 and not fake.of("exit")
    rest = Fake()
    session, events = await perform(rest, session=session)
    assert events[-1]["type"] == "finished" and len(session.turns) == 9
    assert await same_again(session, fake.log + rest.log) == ""


async def test_no_report_without_a_single_slip():
    fake = Fake(lambda kind, who, n: refuse(500) if kind == "exit" else None)
    session, events = await perform(fake)
    assert events[-1]["type"] == "error" and not fake.of("report") and len(session.turns) == 9


async def test_a_broken_line_starts_over():
    half = stream("我说到一半", finish=None, done=False)
    fake = Fake(lambda kind, who, n: half if (kind, who, n) == ("room", "何丽娟", 1) else None)
    session, events = await perform(fake)
    hers = [e for e in events if e.get("by") == "p1" and e["type"].startswith("room.")]
    assert [e["type"] for e in hers].count("room.start") == 2
    assert "一半" not in session.person("p1").room.text
    assert not session.person("p1").absent


async def test_a_report_in_a_code_fence_is_kept_whole():
    text = "# 一句话\n在争谁来扛。\n\n## 动作\n先这样。\n\n```\n一张表\n```\n\n结尾。"
    fake = Fake(lambda kind, who, n: stream(f"```markdown\n{text}\n```") if kind == "report" else None)
    session, events = await perform(fake)
    assert session.finished and session.report == text and events[-1]["type"] == "finished"
    assert not await same_again(session, fake.log)


async def test_a_session_without_a_report_is_not_finished():
    fake = Fake(
        lambda kind, who, n: stream("<think>写好了。</think>") if (kind, n) == ("report", 1) else None
    )
    session, events = await perform(fake)
    assert not session.finished and events[-1] == {"type": "error", "code": "empty", "detail": "no report"}
    session, events = await perform(fake, session=session)
    assert session.finished and session.report and len(fake.of("report")) == 2


@pytest.mark.parametrize("answer", [b"[]", b"oops", b'"yes"', b'{"choices": 3}', b'{"choices": [3]}', b'{"choices": [{"message": "x"}]}'])  # fmt: skip
async def test_an_answer_of_the_wrong_shape_costs_one_room_and_not_the_session(answer):
    def rule(kind, who, n):
        head = {"content-type": "application/json"}
        return (
            httpx.Response(200, headers=head, content=answer) if (kind, who) == ("room", NAMES[1]) else None
        )

    session, _ = await perform(Fake(rule))
    assert session.finished and [p.name for p in session.people if p.absent] == [NAMES[1]]


async def test_malformed_json_gets_one_repair():
    broken = '{"surface": "他们说"不行"", "axes": ['
    fake = Fake(lambda kind, who, n: stream(broken) if (kind, n) == ("cast", 1) else None)
    fake.usual = lambda kind, who, text, usual=fake.usual: usual(
        "cast" if kind == "repair" else kind, who, text
    )
    session, events = await perform(fake)
    assert events[-1]["type"] == "finished" and len(session.people) == 5
    [repair] = fake.of("repair")
    assert broken in repair["text"] and "JSON 读不出来" in repair["text"]


async def test_json_that_stays_broken_ends_the_session_politely():
    fake = Fake(lambda kind, who, n: stream("我不会写 JSON") if kind in ("cast", "repair") else None)
    _, events = await perform(fake)
    assert events == [{"type": "error", "code": "not_json", "detail": "回答里没有 JSON 对象"}]
    assert len(fake.requests) == 2


async def test_a_slip_that_cannot_be_read_is_missing_not_invented():
    bad = lambda kind, who, n: stream("不想说") if who == "沈国华" and kind in ("exit", "repair") else None  # noqa: E731
    session, events = await perform(Fake(bad))
    assert [e["by"] for e in events if e["type"] == "exit.lost"] == ["p2"]
    assert session.person("p2").exit is None and events[-1]["type"] == "finished"


@pytest.mark.parametrize("accepted", ["json_schema", "json_object", None])
async def test_endpoints_that_refuse_response_format(accepted):
    refused = {"json_schema": 0, "json_object": 1, None: 2}[accepted]

    class Picky(Fake):
        def answer(self, request: httpx.Request) -> httpx.Response:
            kind = (json.loads(request.content).get("response_format") or {}).get("type")
            if kind and kind != accepted:
                self.refused = getattr(self, "refused", 0) + 1
                return refuse(400, f"response_format {kind} is not supported")
            return super().answer(request)

    fake = Picky()
    session, events = await perform(fake)
    assert events[-1]["type"] == "finished"
    assert getattr(fake, "refused", 0) == refused  # learned once, not on every call
    assert session.recorded.how.startswith("21 次")
    for request in fake.of("cast") + fake.of("exit"):
        assert (request["body"].get("response_format") or {}).get("type") == accepted


async def test_only_what_every_endpoint_understands_is_sent():
    fake = Fake()
    await perform(fake)
    for request in fake.requests:
        assert set(request["body"]) <= {"model", "messages", "stream", "response_format"}


async def test_the_key_never_comes_back():
    fake = Fake(lambda *_: refuse(401, "bad key sk-secret-key"))
    _, events = await perform(fake)
    assert events == [{"type": "error", "code": "denied", "detail": "HTTP 401 bad key ***"}]
    assert fake.requests[0]["headers"]["authorization"] == "Bearer sk-secret-key"


async def test_no_key_sends_no_header():
    fake = Fake()
    await perform(fake, api_key="")
    assert "authorization" not in fake.requests[0]["headers"]


async def test_a_busy_endpoint_is_given_the_time_it_asks_for():
    waits = []

    async def sleep(seconds: float) -> None:
        waits.append(seconds)

    fake = Fake(
        lambda kind, who, n: refuse(429, **{"retry-after": "7"}) if (kind, n) == ("cast", 1) else None
    )
    _, events = await perform(fake, sleep=sleep)
    assert waits == [7] and events[-1]["type"] == "finished"


async def test_an_endpoint_that_ignores_streaming_still_works():
    def whole(kind, who, n):
        text = fake.usual(kind, who, fake.requests[-1]["text"])
        return httpx.Response(
            200, json={"choices": [{"message": {"content": text}, "finish_reason": "stop"}]}
        )

    fake = Fake(whole)
    session, events = await perform(fake)
    assert events[-1]["type"] == "finished" and len(session.turns) == 9


async def test_a_report_cut_short_says_so():
    fake = Fake(
        lambda kind, who, n: stream("# 一句话\n写到这里", finish="length") if kind == "report" else None
    )
    session, events = await perform(fake)
    assert {"type": "warning", "code": "report_cut"} in events
    assert session.report == "# 一句话\n写到这里"


async def test_a_proxy_does_not_swallow_a_model_on_this_machine(monkeypatch):
    async def answer(reader, writer):
        await reader.readuntil(b"\r\n\r\n")
        body = b'{"data": [{"id": "qwen3"}]}'
        writer.write(b"HTTP/1.1 200 OK\r\nconnection: close\r\ncontent-length: %d\r\n\r\n" % len(body) + body)
        await writer.drain()
        writer.close()

    for name in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.setenv(name, "http://127.0.0.1:9")  # nobody answers there
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)
    async with await asyncio.start_server(answer, "127.0.0.1", 0) as ollama:
        port = ollama.sockets[0].getsockname()[1]
        llm = await connect(Settings(base_url=f"http://127.0.0.1:{port}/v1"), sleep=no_sleep)
        assert llm.model == "qwen3"
        await llm.close()


async def test_the_question_decides_the_language():
    fake = Fake()
    session, _ = await perform(fake, topic="Should we ban delivery riders?")
    assert session.lang == "en" and session.recorded.how.startswith("21 separate")
    assert all("都用自然的英文" in r["text"] for r in fake.requests)
    fake = Fake()
    await perform(fake)
    assert not any("英文写的" in r["text"] for r in fake.requests)


@pytest.mark.parametrize("topic", ["¿Debemos vender la casa de la abuela?", "Faut-il interdire les voitures dans la rue ?", "Sollen wir die Kneipe verkaufen?", "Стоит ли продавать дачу?", "Skal vi spise and til jul?"])  # fmt: skip
async def test_other_languages_are_answered_in_themselves(topic):
    fake = Fake()
    session, _ = await perform(fake, topic=topic)
    assert session.finished
    assert all(
        "用提问的人写这个问题用的那种语言" in r["text"] and "英文写的" not in r["text"] for r in fake.requests
    )


async def test_choosing_a_model():
    fake = Fake()
    options = {"transport": fake.transport, "sleep": no_sleep}
    llm = await connect(Settings(base_url="http://fake.test/v1"), **options)
    assert llm.model == "fake-1"  # the only one on offer; the embedding model does not count
    with pytest.raises(SetupError, match="no_key"):
        await connect(Settings())

    many = httpx.MockTransport(lambda _: httpx.Response(200, json={"data": [{"id": "a"}, {"id": "b"}]}))
    with pytest.raises(SetupError, match="no_model") as caught:
        await connect(Settings(base_url="http://fake.test/v1"), transport=many)
    assert caught.value.choices == ["a", "b"]


def test_old_setting_names_still_work():
    env = {"API_KEY": " k ", "BASE_URL": "https://relay.example", "MODEL": "m", "OPENAI_TIMEOUT": "abc"}
    settings = Settings.read(env)
    assert (settings.api_key, settings.base_url, settings.model) == ("k", "https://relay.example/v1", "m")
    assert settings.timeout == 300 and settings.endpoint == "relay.example"
    assert Settings.read({"OPENAI_API_KEY": "sk-your-relay-key"}).api_key == ""


@pytest.mark.parametrize("key", ["你的key", "sk-abc 123", "sk-abc—"])
async def test_what_is_no_key_is_never_sent(key):
    settings = Settings.read(
        {"OPENAI_API_KEY": key, "OPENAI_BASE_URL": "https://relay.example", "MODEL": "m"}
    )
    with pytest.raises(SetupError, match="bad_key"):
        await connect(settings)


@pytest.mark.parametrize("url", ["http://localhost:80a/v1", "localhost:99999", "http://[::1", "ftp://relay.example", "http://"])  # fmt: skip
def test_what_is_no_address_is_said_to_be_none(url):
    with pytest.raises(SetupError, match="bad_url"):
        Settings.read({"OPENAI_BASE_URL": url})
    with pytest.raises(SetupError, match="bad_url"):
        Settings().using(base_url=url)


async def test_too_many_people_are_cut_and_cast_is_checked():
    fake = Fake(lambda kind, who, n: stream(json.dumps(cast_answer(6))) if kind == "cast" else None)
    session, _ = await perform(fake, size="short")
    assert len(session.people) == 4
