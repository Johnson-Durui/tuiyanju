"""What the two README files promise: quotes that were really said, links that lead somewhere,
commands that exist, and numbers that come out of the code."""

from __future__ import annotations

import json
import re
import shlex
from pathlib import Path

import pytest

from tuiyanju.__main__ import parser
from tuiyanju.session import SIZES, Session

ROOT = Path(__file__).parents[1]
CHINESE, ENGLISH = "README.md", "README.en.md"
PAGE = "https://johnson-durui.github.io/tuiyanju/"


def read(name: str) -> str:
    return (ROOT / name).read_text("utf-8")


def bare(text: str) -> str:
    return re.sub(r"\s+", "", text)


def session(name: str) -> Session:
    return Session.load(ROOT / "web/runs" / name)


def everything(run: Session) -> str:
    """All that was said in a session, and its report."""
    said = [one.room.text for one in run.people if one.room]
    said += [one.exit.unsaid for one in run.people if one.exit]
    return bare("\n".join([*said, *(turn.text for turn in run.turns), run.report]))


def excerpt(text: str) -> list[str]:
    """The lines of the block quote that somebody says, without the headings and without who says them."""
    lines = [line[1:].strip() for line in text.splitlines() if line.startswith(">")]
    lines = [line for line in lines if line and not line.startswith("**")]
    return [re.sub(r"^[^：:。.，,]{2,30}[：:]\s*", "", line) for line in lines]


@pytest.mark.parametrize(
    ("name", "recording", "report"),
    [
        (CHINESE, "delivery.json", "报告把这几块拼到一起：“(.+?)”"),
        (ENGLISH, "pub.json", "“([^”]+)” says the report, “([^”]+)”"),
    ],
)
def test_the_excerpt_was_really_said(name, recording, report):
    run, text = everything(session(recording)), read(name)
    lines = excerpt(text)
    assert len(lines) == 3
    [ending] = re.findall(report, text)
    for line in [*lines, *([ending] if isinstance(ending, str) else ending)]:
        assert bare(line) in run, line


@pytest.mark.parametrize("name", [CHINESE, ENGLISH])
def test_the_numbers_of_the_study_are_the_measured_ones(name):
    result, text = json.loads(read("study/result.json")), read(name)
    people = len(result["topics"]) * SIZES["normal"].people
    told = {arm: round(result["measures"]["told"][arm] * people / 100) for arm in ("apart", "together")}
    sentence = {
        CHINESE: f"五十件里 {told['apart']} 件，一次写完是 {told['together']} 件",
        ENGLISH: f"{told['apart']} of 50, against {told['together']}",
    }
    assert people == 50 and sentence[name] in text
    strange, length, cost = result["measures"]["strange"], result["measures"]["length_table"], result["cost"]
    assert strange["apart"] == strange["together"] == 0
    assert result["judge"]["rooms/people"]["together"] >= result["judge"]["rooms/people"]["apart"]
    assert result["judge"]["table/people"]["together"] >= result["judge"]["table/people"]["apart"]
    assert result["judge"]["table/facts"]["apart"] > result["judge"]["table/facts"]["together"]
    assert length["apart"] > length["together"]
    assert cost["together"]["calls"] == 2
    assert cost["together"]["characters"] < 0.4 * cost["apart"]["characters"]


@pytest.mark.parametrize("name", [CHINESE, ENGLISH, "study/README.md", "study/README.en.md", "CHANGELOG.md"])
def test_every_link_leads_somewhere(name):
    text, folder = read(name), (ROOT / name).parent
    links = re.findall(r"\]\(([^)\s]+)\)", text) + re.findall(r'(?:src|srcset)="([^"]+)"', text)
    anchors = {
        re.sub(r"[^\w\- ]", "", head).strip().lower().replace(" ", "-")
        for head in re.findall(r"^#+ (.+)$", text, re.M)
    }
    runs = {run["id"] for run in json.loads(read("web/runs/index.json"))["zh"]}
    for link in links:
        if link.startswith("#"):
            assert link[1:] in anchors, link
        elif link.startswith(PAGE):
            assert link == PAGE or link.removeprefix(PAGE + "#").split("/")[0] in runs, link
        elif not link.startswith("https://"):
            assert (folder / link).exists(), link


@pytest.mark.parametrize("name", [CHINESE, ENGLISH])
def test_the_commands_exist(name):
    text = read(name)
    lines = [line for block in re.findall(r"```bash\n(.+?)```", text, re.S) for line in block.splitlines()]
    lines += re.findall(r"`((?:python -m )?tuiyanju [^`]+)`", text)
    commands = [
        line.removeprefix("python -m ")
        for line in lines
        if line.startswith(("tuiyanju ", "python -m tuiyanju "))
    ]
    assert len(commands) >= 4
    for command in commands:
        first, *rest = shlex.split(command)[1:]
        known = first in ("serve", "replay", "resume", "check")
        parser(first if known else "").parse_args(rest if known else [first, *rest])


@pytest.mark.parametrize("name", [CHINESE, ENGLISH])
def test_the_number_of_calls_is_what_the_code_makes(name):
    [calls] = re.findall(r"大约 (\d+) 次调用|about (\d+) calls", read(name))
    assert int("".join(calls)) == SIZES["normal"].calls


def test_both_languages_tell_the_same():
    def shape(text: str) -> dict:
        blocks = re.findall(r"```bash\n(.+?)```", text, re.S)
        return {
            "headings": len(re.findall(r"^## ", text, re.M)),
            "pictures": len(re.findall(r"!\[|<img", text)),
            "quotes": len(excerpt(text)),
            "limits": len(re.findall(r"^- ", text, re.M)),
            "commands": [
                line for block in blocks for line in block.splitlines() if not line.startswith("OPENAI_")
            ],
        }

    assert shape(read(CHINESE)) == shape(read(ENGLISH))


def test_ci_uses_the_locked_tools():
    locked = dict(re.findall(r'^name = "(.+)"\nversion = "(.+)"$', read("uv.lock"), re.M))
    assert f"pytest=={locked['pytest']} ruff=={locked['ruff']}" in read(".github/workflows/ci.yml")
