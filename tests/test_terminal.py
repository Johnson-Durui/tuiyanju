"""The command line: one voice at a time, tidy lines, no Markdown left over."""

from __future__ import annotations

import io
import re
import socket
import time

import pytest

from tuiyanju import __main__ as cli
from tuiyanju.session import write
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


def spoken(*pieces: str, columns: str = "34", monkeypatch) -> list[str]:
    """What is printed when somebody says these pieces, one after the other."""
    monkeypatch.setenv("COLUMNS", columns)
    out = io.StringIO()
    terminal = Terminal(out, colour=False)
    for piece in pieces:
        terminal.speak(piece)
    terminal.line("→")
    return [line.strip() for line in out.getvalue().splitlines()]


@pytest.mark.parametrize(
    "pieces",
    [
        ("so I bring the cra", "tes up two bottles at a time"),
        ("so I bring the c", "r", "ates up two bottles at a time"),
        ("so I bring the crates", " up two bottles at a time"),
        ("so I bring the crates up two bottles at a t", "ime"),
    ],
)
def test_a_word_is_never_broken_in_two(pieces, monkeypatch):
    """A streamed piece may end anywhere, also in the middle of a word at the end of a line."""
    for columns in range(24, 48):
        lines = spoken(*pieces, columns=str(columns), monkeypatch=monkeypatch)
        assert lines.pop() == "→"  # the last word came out before the next line began
        assert " ".join(lines) == "so I bring the crates up two bottles at a time", columns
        assert all(len(line) <= columns for line in lines)


def test_pounds_and_apostrophes_belong_to_the_word(monkeypatch):
    for columns in range(24, 48):
        lines = spoken(
            "she can’t rent it for £140,000 or “cheap”", columns=str(columns), monkeypatch=monkeypatch
        )
        assert " ".join(lines[:-1]) == "she can’t rent it for £140,000 or “cheap”", columns


def test_chinese_breaks_anywhere_but_not_before_a_closing_mark(monkeypatch):
    lines = spoken(
        "上个月十七号下午四点五十，",
        "我儿子放学，在单元门口让送餐的车",
        "撞了。",
        columns="24",
        monkeypatch=monkeypatch,
    )
    assert "".join(lines) == "上个月十七号下午四点五十，我儿子放学，在单元门口让送餐的车撞了。→"
    assert len(lines) > 3 and not any(line[0] in "，。" for line in lines)


async def test_an_english_session_has_english_punctuation():
    def trouble(kind, who, n):
        return refuse(500) if (kind, who) in (("room", "丁小雨"), ("exit", "何丽娟")) else None

    _, events = await perform(Fake(trouble), topic="Should the pub be sold?", size="long")
    out = io.StringIO()
    terminal = Terminal(out, colour=False)
    for event in events:
        terminal.show(event)
    text = out.getvalue()
    assert "丁小雨: did not come" in text and "何丽娟: " in text
    assert "Won't give up: 底线" in text and re.search(r"↳ pushes back on \S+: “", text)
    assert not re.search(
        "[：；！？　（）]", text
    )  # the people of the fake speak Chinese, with commas and stops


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

    write(path, path.read_text(encoding="utf-8").replace("没说的", "都说了"))
    assert cli.main(["check", str(path)]) == 1
    assert "✗ 16 次调用" in capsys.readouterr().out


def test_a_place_that_cannot_be_written_to_is_named(endpoint, tmp_path, capsys):
    (tmp_path / "taken").write_text("a file, not a folder", encoding="utf-8")
    assert cli.main(["要不要？", "--size", "short", "--save", str(tmp_path / "taken" / "door.json")]) == 2
    err = capsys.readouterr().err
    assert "记录存不进文件" in err and "taken" in err
    assert [r["kind"] for r in endpoint.fake.requests] == ["cast"]  # nothing more is paid for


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


def test_a_wrong_key_or_address_is_explained(monkeypatch, capsys):
    monkeypatch.setenv("OPENAI_API_KEY", "你的key")
    assert cli.main(["要不要？"]) == 2
    assert "不是 key" in capsys.readouterr().err
    assert cli.main(["要不要？", "--base-url", "http://localhost:80a/v1"]) == 2
    assert "地址" in capsys.readouterr().err


@pytest.fixture
def speaks(monkeypatch):
    """Sets the language of the system."""

    def to(name: str) -> None:
        for one in ("LC_ALL", "LC_MESSAGES"):
            monkeypatch.delenv(one, raising=False)
        monkeypatch.setenv("LANG", name)

    return to


def test_the_question_decides_the_language_of_an_error_and_the_system_that_of_the_help(
    speaks, monkeypatch, capsys
):
    monkeypatch.setattr(cli.Settings, "read", classmethod(lambda cls: cls()))
    han = re.compile("[\u4e00-\u9fff]")
    speaks("zh_CN.UTF-8")
    assert cli.main(["Should our building pay for a lift?"]) == 2
    error = capsys.readouterr().err
    assert "OPENAI_API_KEY" in error and not han.search(error)
    speaks("en_US.UTF-8")
    assert cli.main(["要不要？"]) == 2
    assert "还没有接上模型" in capsys.readouterr().err

    for command in ([], ["serve"], ["replay"], ["resume"], ["check"]):
        for name, chinese in (("en_US.UTF-8", False), ("zh_CN.UTF-8", True)):
            speaks(name)
            with pytest.raises(SystemExit):
                cli.main([*command, "--help"])
            assert bool(han.search(capsys.readouterr().out)) == chinese
    speaks("de_DE.UTF-8")
    assert cli.main(["replay", "nowhere.json"]) == 2
    assert not han.search(capsys.readouterr().err)


def test_an_english_question_that_fails_at_once_fails_in_english(monkeypatch, capsys, tmp_path):
    async def connect(_settings):
        return client(Fake(lambda *_: refuse(401)))

    monkeypatch.setattr(cli, "connect", connect)
    monkeypatch.chdir(tmp_path)
    assert cli.main(["Should our building pay for a lift?"]) == 1
    assert "does not accept this key" in capsys.readouterr().out


def test_a_port_that_is_taken_opens_nobody_elses_page(monkeypatch, capsys):
    opened = []
    monkeypatch.setattr(cli.webbrowser, "open", opened.append)
    with socket.create_server(("127.0.0.1", 0)) as other:
        port = other.getsockname()[1]
        assert cli.main(["serve", "--port", str(port)]) == 2
        time.sleep(1.2)
    assert not opened and f"--port {port + 1}" in capsys.readouterr().err


def test_it_will_not_open_to_the_network_by_accident(monkeypatch, capsys):
    monkeypatch.setattr(cli.Settings, "read", classmethod(lambda cls: cls()))
    assert cli.main(["serve", "--host", "0.0.0.0", "--no-open"]) == 2
    assert "--allow-host" in capsys.readouterr().err


@pytest.mark.parametrize("content", ["", "{}", '{"version": 2}'])
def test_a_file_that_is_not_a_session(tmp_path, capsys, content):
    path = tmp_path / "x.json"
    path.write_text(content, encoding="utf-8")
    assert cli.main(["replay", str(path)]) == 2
