"""The command line: one voice at a time, tidy lines, no Markdown left over."""

from __future__ import annotations

import io
import re

import pytest

from tuiyanju import __main__ as cli
from tuiyanju.terminal import Terminal, width

from .fake import NAMES, Fake, alone, client, perform, refuse, stream


async def printed(**options) -> str:
    _, events = await perform(Fake(), **options)
    out = io.StringIO()
    terminal = Terminal(out, colour=False)
    for event in events:
        terminal.show(event)
    return out.getvalue()


async def test_people_talk_at_once_but_are_read_one_by_one():
    text = await printed()
    places = [text.index(alone(name)) for name in NAMES[:5]]
    assert places == sorted(places)  # each monologue is whole, in casting order


async def test_nothing_machine_readable_and_no_ragged_lines(monkeypatch):
    monkeypatch.setenv("COLUMNS", "60")
    text = await printed()
    assert not re.search(r"===|\{|\*\*|^\s*#", text, re.M)
    assert "\n\n\n" not in text.strip("\n")
    assert all(sum(width(c) for c in line) <= 62 for line in text.splitlines())
    assert "↳ 顶 " in text and "一句话" in text and "21 次单独的模型调用" in text


async def test_starting_over_is_said_once_and_only_if_something_was_heard():
    def trouble(kind, who, n):
        if kind == "report" and n < 3:
            return refuse(500) if n == 1 else stream("# 一句话\n写到一半", finish=None, done=False)
        return refuse(500) if (kind, n) == ("room", 1) else None

    _, events = await perform(Fake(trouble))
    out = io.StringIO()
    terminal = Terminal(out, colour=False)
    for event in events:
        terminal.show(event)
    assert out.getvalue().count("── 报告") == 1
    assert out.getvalue().count("从头再说") == 1
    assert out.getvalue().count("公开身份何") == 1


@pytest.fixture
def endpoint(monkeypatch):
    """Lets the command line talk to a fake. Set `fake` to change who answers."""

    class Endpoint:
        fake = Fake()

    async def connect(_settings):
        return client(Endpoint.fake)

    monkeypatch.setattr(cli, "connect", connect)
    return Endpoint


def test_ask_replay_and_check(endpoint, tmp_path, capsys):
    path = tmp_path / "runs" / "door.json"
    assert cli.main(["要不要？", "--size", "short", "--save", str(path)]) == 0
    assert cli.Session.load(path).id == "door"
    said = capsys.readouterr().out
    assert cli.main(["replay", str(path)]) == 0
    assert capsys.readouterr().out.strip() in said  # word for word what was shown live
    assert cli.main(["check", str(path)]) == 0
    assert capsys.readouterr().out.count("✓") == 2

    path.write_text(path.read_text(encoding="utf-8").replace("没说的", "都说了"), encoding="utf-8")
    assert cli.main(["check", str(path)]) == 1
    assert "✗ 16 次调用" in capsys.readouterr().out


def test_what_broke_off_can_go_on(endpoint, tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    endpoint.fake = Fake(lambda kind, who, n: refuse(500) if kind == "report" else None)
    assert cli.main(["要不要？", "--size", "short"]) == 1
    [path] = [p for p in (tmp_path / "sessions").glob("*.json") if "." not in p.stem]
    assert "resume" in capsys.readouterr().out
    assert cli.main(["check", str(path)]) == 1  # half a session cannot be checked against its log
    assert "resume" in capsys.readouterr().out
    endpoint.fake = Fake()
    assert cli.main(["resume", str(path)]) == 0
    assert [r["kind"] for r in endpoint.fake.requests] == ["report"]
    assert cli.main(["check", str(path)]) == 0


def test_a_missing_key_is_explained(monkeypatch, capsys):
    monkeypatch.setattr(cli.Settings, "read", classmethod(lambda cls: cls()))
    assert cli.main(["要不要？"]) == 2
    assert "OPENAI_API_KEY" in capsys.readouterr().err


def test_it_will_not_open_to_the_network_by_accident(monkeypatch, capsys):
    monkeypatch.setattr(cli.Settings, "read", classmethod(lambda cls: cls()))
    assert cli.main(["serve", "--host", "0.0.0.0", "--no-open"]) == 2
    assert "--allow-host" in capsys.readouterr().err


@pytest.mark.parametrize("content", ["", "{}", '{"version": 2}'])
def test_a_file_that_is_not_a_session(tmp_path, capsys, content):
    path = tmp_path / "x.json"
    path.write_text(content, encoding="utf-8")
    assert cli.main(["replay", str(path)]) == 2
