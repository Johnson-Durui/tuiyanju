"""The local server: a session survives a dropped connection, and nobody else can reach it."""

from __future__ import annotations

import asyncio
import json
import shutil
from contextlib import asynccontextmanager
from urllib.parse import quote

import httpx
import pytest
import uvicorn

from tuiyanju.config import Settings
from tuiyanju.errors import SetupError
from tuiyanju.server import MAX_BODY, create_app
from tuiyanju.session import Session

from .fake import Fake, client, refuse

SETTINGS = Settings(
    base_url="http://fake.test/v1", api_key="sk-secret-key", model="fake-1", rate_per_minute=0
)
QUESTION = {"topic": "小区要不要禁止外卖进门？", "context": "一个小区。", "size": "short"}


def app_with(fake: Fake, tmp_path, settings=SETTINGS, **options):
    async def connector(_settings):
        return client(fake)

    return create_app(settings, folder=tmp_path / "sessions", connector=connector, **options)


@asynccontextmanager
async def visitor(app, host="127.0.0.1:8000"):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=f"http://{host}") as http:
        yield http


def parse(body: str) -> list[tuple[int, dict]]:
    frames = [dict(line.split(": ", 1) for line in f.split("\n") if ": " in line) for f in body.split("\n\n")]
    return [(int(f["id"]), json.loads(f["data"])) for f in frames if "data" in f]


async def test_start_follow_and_find_it_again(tmp_path):
    async with visitor(app_with(Fake(), tmp_path)) as http:
        started = await http.post("/api/sessions", json=QUESTION)
        assert started.status_code == 202 and started.json()["calls"] == 16
        id = started.json()["id"]
        stream = await http.get(f"/api/sessions/{id}/events")
        assert stream.headers["content-type"].startswith("text/event-stream")
        events = parse(stream.text)
        assert [i for i, _ in events] == list(range(len(events)))
        assert events[0][1]["type"] == "cast" and events[-1][1]["type"] == "finished"

        document = (await http.get(f"/api/sessions/{id}")).json()
        assert document == events[-1][1]["session"]
        calls = (await http.get(f"/api/sessions/{id}/calls")).json()
        assert len(calls) == document["recorded"]["calls"] == 16
        assert (await http.get("/api/sessions")).json() == [
            {"id": id, "topic": QUESTION["topic"], "lang": "zh", "state": "done"},
        ]
    assert Session.load(tmp_path / "sessions" / f"{id}.json").model_dump() == document

    async with visitor(app_with(Fake(), tmp_path)) as http:  # after a restart
        assert (await http.get(f"/api/sessions/{id}")).json() == document
        assert (await http.get(f"/api/sessions/{id}/calls")).json() == calls
        assert (await http.get("/api/sessions")).json()[0]["state"] == "done"


async def test_a_dropped_connection_picks_up_where_it_was(tmp_path):
    async with visitor(app_with(Fake(), tmp_path)) as http:
        id = (await http.post("/api/sessions", json=QUESTION)).json()["id"]
        events = parse((await http.get(f"/api/sessions/{id}/events")).text)
        rest = await http.get(f"/api/sessions/{id}/events", headers={"Last-Event-ID": "10"})
        assert parse(rest.text) == events[11:]
        over = await http.get(f"/api/sessions/{id}/events", headers={"Last-Event-ID": str(len(events) - 1)})
        assert over.status_code == 204  # the browser stops asking


async def test_closing_the_page_does_not_stop_the_session(tmp_path):
    """Over a real socket: read a little, hang up, come back with the last id."""
    gone = asyncio.Event()
    fake = Fake()
    answer = fake.transport.handle_async_request

    class Patient(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            await request.aread()
            if "===动作===" in request.content.decode():
                await asyncio.wait_for(gone.wait(), 10)  # the table waits until the visitor has left
            return await answer(request)

    fake.transport = Patient()
    config = uvicorn.Config(app_with(fake, tmp_path), host="127.0.0.1", port=0, log_level="error")
    server = uvicorn.Server(config)
    serving = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.02)
    port = server.servers[0].sockets[0].getsockname()[1]
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}", trust_env=False) as http:
        id = (await http.post("/api/sessions", json=QUESTION)).json()["id"]
        seen: list[int] = []
        async with http.stream("GET", f"/api/sessions/{id}/events") as stream:
            async for line in stream.aiter_lines():
                if line.startswith("id:"):
                    seen.append(int(line[3:]))
                if len(seen) == 5:
                    break  # the visitor closes the tab
        await asyncio.sleep(0.3)  # time for the server to notice that nobody is listening
        assert (await http.get("/api/sessions")).json()[0]["state"] == "running"
        gone.set()
        back = await http.get(f"/api/sessions/{id}/events", headers={"Last-Event-ID": str(seen[-1])})
        events = parse(back.text)
        assert events[0][0] == 5 and events[-1][1]["type"] == "finished"
    server.should_exit = True
    await serving


async def test_nothing_paid_for_is_lost(tmp_path):
    """The last call fails. Everything is on disk, and only that call is made again."""
    broken = Fake(lambda kind, who, n: refuse(500) if kind == "report" else None)
    async with visitor(app_with(broken, tmp_path)) as http:
        id = (await http.post("/api/sessions", json=QUESTION)).json()["id"]
        events = parse((await http.get(f"/api/sessions/{id}/events")).text)
        assert events[-1][1]["type"] == "error"
        assert (await http.get("/api/sessions")).json()[0]["state"] == "broken"
    kept = Session.load(tmp_path / "sessions" / f"{id}.json")
    assert len(kept.turns) == 6 and all(p.exit for p in kept.people) and not kept.finished

    healthy = Fake()
    async with visitor(app_with(healthy, tmp_path)) as http:  # even after a restart
        assert (await http.post(f"/api/sessions/{id}/resume")).status_code == 202
        events = parse((await http.get(f"/api/sessions/{id}/events")).text)
        assert events[0][1]["type"] == "cast" and events[-1][1]["type"] == "finished"
        assert [r["kind"] for r in healthy.requests] == ["report"]
        assert (await http.post(f"/api/sessions/{id}/resume")).status_code == 202  # nothing left to do
        assert len(healthy.requests) == 1
        assert (await http.post("/api/sessions/nobody/resume")).status_code == 404
    assert Session.load(tmp_path / "sessions" / f"{id}.json").finished


async def test_the_same_form_sent_twice_starts_one_session(tmp_path):
    fake = Fake()
    async with visitor(app_with(fake, tmp_path)) as http:
        form = QUESTION | {"key": "a1b2"}
        first, second = await asyncio.gather(*(http.post("/api/sessions", json=form) for _ in range(2)))
        assert first.json() == second.json()
        await http.get(f"/api/sessions/{first.json()['id']}/events")
        assert len((await http.get("/api/sessions")).json()) == 1
        assert len(fake.of("cast")) == 1


def slow_app(fake: Fake, tmp_path):
    """Finding out which model there is takes a moment, as it does with a real endpoint."""

    async def connector(_settings):
        await asyncio.sleep(0.02)
        return client(fake)

    return create_app(SETTINGS, folder=tmp_path / "sessions", connector=connector)


async def test_whoever_asks_twice_pays_once(tmp_path):
    fake = Fake(lambda kind, who, n: refuse(401) if (kind, n) == ("report", 1) else None)
    async with visitor(slow_app(fake, tmp_path)) as http:

        async def send() -> tuple[str, int]:
            id = (await http.post("/api/sessions", json=QUESTION | {"key": "k"})).json()["id"]
            return id, (await http.get(f"/api/sessions/{id}")).status_code

        ((id, found),) = set(await asyncio.gather(send(), send(), send()))
        await http.get(f"/api/sessions/{id}/events")
        assert found == 200 and len(fake.of("cast")) == 1
        assert len(fake.of("report")) == 1

        pressed = await asyncio.gather(*(http.post(f"/api/sessions/{id}/resume") for _ in "abc"))
        assert [one.status_code for one in pressed] == [202] * 3
        await http.get(f"/api/sessions/{id}/events")
        assert (await http.get(f"/api/sessions/{id}")).json()["finished"]
        assert len(fake.of("report")) == 2


@pytest.mark.parametrize("name", ["house", "my run", "爸妈的房子", "50%"])
async def test_a_file_goes_by_its_own_name(tmp_path, name):
    fake = Fake(lambda kind, who, n: refuse(401) if (kind, n) == ("report", 1) else None)
    async with visitor(app_with(fake, tmp_path)) as http:
        id = (await http.post("/api/sessions", json=QUESTION)).json()["id"]
        await http.get(f"/api/sessions/{id}/events")
    for end in (".json", ".calls.json"):
        (tmp_path / "sessions" / f"{id}{end}").rename(tmp_path / "sessions" / f"{name}{end}")

    async with visitor(app_with(fake, tmp_path)) as http:
        at = f"/api/sessions/{quote(name)}"
        assert [one["id"] for one in (await http.get("/api/sessions")).json()] == [name]
        assert (await http.get(at)).json()["id"] == name
        assert (await http.post(f"{at}/resume")).json() == {"id": name}
        assert parse((await http.get(f"{at}/events")).text)[-1][1]["type"] == "finished"
        assert (await http.post(f"{at}/resume")).status_code == 202
        assert [(one["id"], one["state"]) for one in (await http.get("/api/sessions")).json()] == [
            (name, "done")
        ]
    assert len(fake.of("report")) == 2
    assert {path.name for path in (tmp_path / "sessions").iterdir()} == {f"{name}.json", f"{name}.calls.json"}


async def test_only_what_lies_in_the_folder_can_be_opened(tmp_path):
    async with visitor(app_with(Fake(), tmp_path)) as http:
        await http.get(
            f"/api/sessions/{(await http.post('/api/sessions', json=QUESTION)).json()['id']}/events"
        )
        shutil.copy(next((tmp_path / "sessions").glob("*[0-9a-f].json")), tmp_path / "secret.json")
        for id in (
            "../secret",
            "..%5Csecret",
            "%2E%2E%2Fsecret",
            str(tmp_path / "secret"),
            "a.calls",
            "%00",
            "nobody",
        ):
            assert (await http.get(f"/api/sessions/{id}")).status_code == 404, id


async def test_stop_means_stop(tmp_path):
    class Never(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            await asyncio.sleep(60)

    fake = Fake()
    fake.transport = Never()
    async with visitor(app_with(fake, tmp_path)) as http:
        id = (await http.post("/api/sessions", json=QUESTION)).json()["id"]
        await asyncio.sleep(0.05)
        assert (await http.get("/api/sessions")).json()[0]["state"] == "running"
        await http.post(f"/api/sessions/{id}/stop")
        events = parse((await asyncio.wait_for(http.get(f"/api/sessions/{id}/events"), 5)).text)
        assert events[-1][1]["code"] == "stopped"
        assert not (tmp_path / "sessions").exists()


async def test_the_key_is_in_no_response(tmp_path):
    fake = Fake(lambda *_: refuse(401, "bad key sk-secret-key"))
    async with visitor(app_with(fake, tmp_path)) as http:
        id = (await http.post("/api/sessions", json=QUESTION)).json()["id"]
        bodies = [(await http.get(path)).text for path in (
            "/api/status", "/api/sessions", f"/api/sessions/{id}/events", f"/api/sessions/{id}", "/config.js",
        )]  # fmt: skip
        assert not any("secret" in body for body in bodies)
        assert "denied" in bodies[2]


@pytest.mark.parametrize(
    "host", ["evil.example", "127.0.0.1.evil.example", "192.168.1.5:8000", "", "[::1", "[x]", "a:b"]
)
async def test_other_host_names_are_turned_away(tmp_path, host):
    async with visitor(app_with(Fake(), tmp_path)) as http:
        for method, path in (("GET", "/"), ("GET", "/api/sessions"), ("POST", "/api/sessions")):
            answer = await http.request(method, path, headers={"host": host}, json=QUESTION)
            assert answer.status_code == 403


async def test_other_sites_cannot_start_a_session(tmp_path):
    fake = Fake()
    async with visitor(app_with(fake, tmp_path)) as http:
        for headers in (
            {"origin": "https://evil.example"},
            {"origin": "http://127.0.0.1:9999"},
            {"origin": "null"},
            {"sec-fetch-site": "cross-site"},
        ):
            assert (await http.post("/api/sessions", json=QUESTION, headers=headers)).status_code == 403
        assert fake.requests == []
        for headers in ({"origin": "http://127.0.0.1:8000", "sec-fetch-site": "same-origin"}, {}):
            assert (await http.post("/api/sessions", json=QUESTION, headers=headers)).status_code == 202


async def test_limits(tmp_path):
    async with visitor(app_with(Fake(), tmp_path)) as http:
        assert (await http.post("/api/sessions", content=b"x" * (MAX_BODY + 1))).status_code == 413
        for bad in ({"topic": "  "}, {}, {"topic": "好" * 301}, QUESTION | {"size": "huge"}, "text"):
            answer = await http.post("/api/sessions", json=bad)
            assert (answer.status_code, answer.json()) == (422, {"code": "question"})


async def test_rate_limit_cannot_be_dodged_with_a_header(tmp_path):
    settings = SETTINGS.using(rate_per_minute=2)
    async with visitor(app_with(Fake(), tmp_path, settings)) as http:
        codes = []
        for i in range(3):
            answer = await http.post(
                "/api/sessions", json=QUESTION, headers={"x-forwarded-for": f"10.0.0.{i}"}
            )
            codes.append(answer.status_code)
        assert codes == [202, 202, 429]
        assert answer.json()["code"] == "slow_down" and int(answer.headers["retry-after"]) > 0


async def test_a_session_that_cannot_be_saved_stops_and_says_so(tmp_path):
    (tmp_path / "sessions").write_text("a file, not a folder", encoding="utf-8")
    fake = Fake()
    async with visitor(app_with(fake, tmp_path)) as http:
        id = (await http.post("/api/sessions", json=QUESTION)).json()["id"]
        events = [event for _, event in parse((await http.get(f"/api/sessions/{id}/events")).text)]
    assert events[-2]["type"] == "cast", "what was paid for has reached the page"
    assert (events[-1]["type"], events[-1]["code"]) == ("error", "disk")
    assert [request["kind"] for request in fake.requests] == ["cast"], "and nothing more is asked for"


async def test_without_a_model_the_page_is_told_why(tmp_path):
    async def connector(_):
        raise SetupError("no_model", ["a", "b"])

    app = create_app(SETTINGS, folder=tmp_path, connector=connector)
    async with visitor(app) as http:
        status = (await http.get("/api/status")).json()
        assert (status["ready"], status["code"], status["models"]) == (False, "no_model", ["a", "b"])
        assert status["sizes"]["normal"] == {"people": 5, "turns": 9, "calls": 21}
        answer = await http.post("/api/sessions", json=QUESTION)
        assert (answer.status_code, answer.json()["code"]) == (409, "no_model")


async def test_the_page_is_served_and_knows_it_has_a_server(tmp_path):
    async with visitor(app_with(Fake(), tmp_path)) as http:
        config = await http.get("/config.js")
        assert config.text == "export const server = true;\n"
        assert config.headers["content-type"].startswith("text/javascript")
        assert (await http.get("/words.json")).status_code == 200
        assert (await http.get("/api/sessions/../../secrets")).status_code == 404
        assert (await http.get("/api/sessions/nobody")).json() == {"code": "gone"}
