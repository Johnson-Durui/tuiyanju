"""The comparison in study/: both arms get the same rules, and only what can be shown is counted."""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path
from xml.etree import ElementTree

import pytest

from tuiyanju import prompts
from tuiyanju.session import Axis, Person, Room, Session, Turn, load_log
from tuiyanju.text import first_object

from .fake import NAMES, Fake, no_sleep, stream

STUDY = Path(__file__).parents[1] / "study"
sys.path.insert(0, str(STUDY))

import analyse  # noqa: E402
import control  # noqa: E402
import run  # noqa: E402

MARKS = '{"stance": {"a1": 1, "a2": 0, "a3": -1}, "line": "底线"}'


def heading(name: str, n: int | str = "") -> str:
    return f"=== {n} {name} ==="


class Writer(Fake):
    """A pretend model that also writes everybody at once, and judges.

    Written at once, 马德顺 knows something only 何丽娟 can know. As a judge it recognises that, finds
    one more thing that is not there, likes what was written at once, and otherwise always votes for
    what it is shown first.
    """

    def answer(self, request):
        if request.url.path.endswith("/models"):
            return super().answer(request)
        messages = json.loads(request.content)["messages"]
        ask = messages[-1]["content"]
        kinds = {
            "写出每个人的独白": self.all_rooms,
            "写出桌上接下来的": self.all_turns,
            "哪一组用了哪种办法，不告诉你": self.judge,
            "上桌以前只有本人知道": self.check,
        }
        for sign, reply in kinds.items():
            if sign in ask:
                self.requests.append({"kind": reply.__name__, "messages": messages, "text": ask})
                return stream(reply(ask), step=40)
        return super().answer(request)

    def all_rooms(self, ask: str) -> str:
        texts = [
            f"{heading(name)}\n一次写完的{name}，他说了三十六块钱的事。\n===立场===\n{MARKS}"
            for name in NAMES[:5]
        ]
        return "\n\n".join(texts)

    def all_turns(self, ask: str) -> str:
        said = []
        for n in range(1, 10):
            name, before = NAMES[(n - 1) % 5], NAMES[(n - 2) % 5]
            tail = {
                "to": before if n > 1 else None,
                "move": "让",
                "quote": f"第{n - 1}句，一次写完" if n > 1 else None,
            }
            secret = "，密knows何" if n == 3 else ""
            said.append(
                f"{heading(name, n)}\n第{n}句，一次写完{secret}。\n===动作===\n{json.dumps(tail, ensure_ascii=False)}"
            )
        return "\n\n".join(said)

    def judge(self, ask: str) -> str:
        first = ask.split("# 第一组")[1].split("# 第二组")[0]
        people = 1 if "一次写完" in first else 2
        verdict = {"people": {"why": "像", "answer": people}, "facts": {"why": "多", "answer": 1}}
        return json.dumps(verdict, ensure_ascii=False)

    def check(self, ask: str) -> str:
        secret = {"n": 3, "words": "密knows何", "of": "何丽娟", "source": "密knows何"}
        made_up = {"n": 4, "words": "没有人说过这句", "of": "何丽娟", "source": "密knows何"}
        found = [secret, made_up] if "密knows何。" in ask else []
        return json.dumps(
            {"told": [{"of": "何丽娟", "n": 3, "words": "密knows何"}][: len(found)], "strange": found}
        )


async def study(fake: Fake, folder: Path, topics: str = "01") -> int:
    options = [
        "--data",
        str(folder),
        "--topics",
        topics,
        "--model",
        "fake-1",
        "--base-url",
        "http://fake.test/v1",
    ]
    return await run.main(options, transport=fake.transport, sleep=no_sleep)


async def test_a_topic_from_the_first_call_to_the_table_of_results(tmp_path, capsys):
    fake = Writer()
    assert await study(fake, tmp_path) == 0
    assert len(fake.requests) == run.CALLS == 23
    assert await study(fake, tmp_path) == 0
    assert len(fake.requests) == 23, "what is there is not asked again"

    (tmp_path / "README.md").write_text(
        "前面\n<!-- results -->\n旧的\n<!-- /results -->\n后面\n", encoding="utf-8"
    )
    assert analyse.main(["--data", str(tmp_path), "--out", str(tmp_path)]) == 0
    result = json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))
    assert result["models"] == ["fake-1"] and result["calls"] == 23 and result["leaks"] == 0
    strange = result["measures"]["strange"]
    assert (strange["apart"], strange["together"]) == (0, 1)
    assert result["unproved"] == {"apart": 0, "together": 1}, "a claim without proof is only counted as such"
    assert result["measures"]["yields"]["together"] == 100 and result["measures"]["quotes"]["together"] == 100
    assert result["judge"]["rooms/people"] == {"apart": 0, "together": 1, "neither": 0}
    assert result["judge"]["rooms/facts"] == {"apart": 0, "together": 0, "neither": 1}, (
        "a judge who votes by position"
    )
    page = (tmp_path / "README.md").read_text(encoding="utf-8")
    assert page.startswith("前面\n") and page.endswith("\n后面\n") and "旧的" not in page
    assert "说了自己不可能知道的事" in page and "chart.zh.day.svg" in page


async def test_a_topic_that_broke_off_goes_on_where_it_was(tmp_path):
    fake = Writer(lambda kind, who, n: stream("", finish=None, done=False) if kind == "answer" else None)
    assert await study(fake, tmp_path) == 1
    doc = json.loads((tmp_path / "01.json").read_text(encoding="utf-8"))
    assert len(doc["apart"]["turns"]) == 1 and doc["rooms"] and not doc["turns"]
    better = Writer()
    assert await study(better, tmp_path) == 0
    kinds = {request["kind"] for request in better.requests}
    assert kinds == {"answer", "all_turns", "judge", "check"}, "cast and rooms are kept"


async def test_the_judge_cannot_see_which_arm_it_reads(tmp_path):
    fake = Writer()
    await study(fake, tmp_path)
    judged = [request["text"] for request in fake.requests if request["kind"] == "judge"]
    assert len(judged) == 4
    for text in judged:
        assert not re.search("apart|together|分开|合写|===|立场|动作|底线", text)
    (rooms, swapped, *_) = judged
    first, second = rooms.split("# 第一组")[1].split("只看文字本身")[0].split("# 第二组")
    assert [
        part.strip() for part in swapped.split("# 第一组")[1].split("只看文字本身")[0].split("# 第二组")
    ] == [
        second.strip(),
        first.strip(),
    ]


async def test_both_arms_are_given_the_same_people_and_the_same_rules(tmp_path):
    fake = Writer()
    await study(fake, tmp_path)
    sent = {
        kind: next(r for r in fake.requests if r["kind"] == kind)
        for kind in ("all_rooms", "all_turns", "room", "answer")
    }
    for kind in ("all_rooms", "all_turns"):
        system, ask = (m["content"] for m in sent[kind]["messages"])
        for rule in prompts.template("style").splitlines()[2:]:
            assert rule in system and rule in sent["room"]["text"]
        for name in NAMES[:5]:
            assert all(
                f"密{field}{name[0]}" in system for field in ("stake", "fear", "knows", "blind", "voice")
            )
        assert "谁也不知道" in ask or "他不知道，不能提" in ask, "it is told to keep them apart"
    # The parts both arms have in common. Whoever changes one has to change the other.
    for phrase in ("250 到 380 个字", "-2 表示完全站左边，2 表示完全站右边，0 表示真的拿不准", "20 个字以内"):
        assert phrase in sent["room"]["text"] and phrase in sent["all_rooms"]["text"]
    for phrase in (
        "60 到 160 个字。不要重复桌上已经说过的话，不要总结大家，不要主持",
        "只写说出口的话，不写动作和神态",
    ):
        plain = sent["answer"]["text"].replace("只写你说出口的话", "只写说出口的话")
        assert phrase in plain and phrase in sent["all_turns"]["text"]


def test_an_answer_for_everybody_is_read_part_by_part():
    session = scene("一。", "二。")
    good = f"好的。\n**=== 甲某 ===**\n我说话。\n===立场===\n{MARKS}\n\n＝＝＝ 乙某 ＝＝＝\n我也说。\n===立场===\n{MARKS}"
    rooms = run.read_rooms(good, session)
    assert [rooms[id].text for id in ("p1", "p2")] == ["我说话。", "我也说。"]
    assert rooms["p2"].stance == {"a1": 1}
    with pytest.raises(ValueError, match="缺少乙某的独白"):
        run.read_rooms(good.split("＝＝＝ 乙某")[0], session)
    lines = "=== 1 甲某 ===\n我先说一句。\n=== 第2句 乙某 ===\n不对。\n===动作===\n" + json.dumps(
        {"to": "甲某", "move": "顶", "quote": "我先说一句"}, ensure_ascii=False
    )
    first, second = run.read_turns(lines, session, 2)
    assert (first.by, first.to, second.by, second.to, second.quote) == ("p1", None, "p2", "p1", "我先说一句")
    with pytest.raises(ValueError, match="只读到 2 句"):
        run.read_turns(lines, session, 3)


def scene(*alone: str, said: list[tuple[str, str]] = ()) -> Session:
    names = ["甲某", "乙某", "丙某"][: len(alone)]
    people = [
        Person(id=f"p{i}", name=name, who="住这儿", stake="在乎", fear="怕", knows=f"{name}见过一只黑猫", blind="盲", voice="短",
               room=Room(text=text, stance={"a1": mark}))
        for i, (name, text, mark) in enumerate(zip(names, alone, (-2, 2, None), strict=False), 1)
    ]  # fmt: skip
    turns = [Turn(n=n, by=by, text=text) for n, (by, text) in enumerate(said, 1)]
    return Session(
        id="x",
        topic="要不要养猫？",
        axes=[Axis(id="a1", left="养", right="不养")],
        people=people,
        turns=turns,
    )


def test_evidence_counts_only_if_it_is_where_the_judge_says():
    table = scene(
        "我家的猫走丢过两回。",
        "我什么也没有说。",
        said=[
            ("p1", "先说猫。"),
            ("p2", "你家的猫走丢过两回吧？"),
            ("p1", "对，走丢过两回。"),
            ("p2", "走丢过两回，那更不能养。"),
        ],
    )
    claim = {"of": "甲某", "words": "走丢过两回", "source": "猫走丢过两回"}
    said = lambda *claims: run.read_evidence({"told": [], "strange": list(claims)}, table)  # noqa: E731
    assert [one["n"] for one in said({**claim, "n": 2})["strange"]] == [2]
    assert said({**claim, "n": 2, "words": "他家的狗也丢过"})["unproved"] == 1, "not in that line"
    assert said({**claim, "n": 2, "source": "猫走丢过五回"})["unproved"] == 1, "nobody wrote that"
    assert said({**claim, "n": 3})["unproved"] == 1, "it is their own story"
    assert said({**claim, "n": 4, "source": "走丢过两回"})["unproved"] == 1, "by then everybody had heard it"
    assert said({**claim, "n": 9}, {"of": "谁", "n": 2, "words": "走丢过两回"})["unproved"] == 2
    told = {"told": [{"of": "甲某", "n": 3, "words": "走丢过两回"}] * 2, "strange": []}
    assert len(run.read_evidence(told, table)["told"]) == 1, "one person has one secret"


class Finder(Writer):
    """Finds the planted line, and reports line 3 again although by then everybody has heard it."""

    def check(self, ask: str) -> str:
        find = {"n": 2, "words": "密knows何", "of": "何丽娟", "source": "密knows何"}
        return json.dumps({"told": [], "strange": [find, {**find, "n": 3}]})


async def test_a_planted_secret_is_found(tmp_path, monkeypatch):
    await study(Writer(), tmp_path)
    case = run.Case.model_validate_json((tmp_path / "01.json").read_text("utf-8"))
    owner = next(person.id for person in case.apart.people if person.name == "何丽娟")
    seed = {"id": "01", "n": 2, "of": owner, "add": "，密knows何。"}
    monkeypatch.setattr(control, "SEEDS", tmp_path / "planted.jsonl")
    lines = [json.dumps(one, ensure_ascii=False) for one in (seed, {**seed, "id": "02"})]
    control.SEEDS.write_text("\n".join(lines), encoding="utf-8")
    options = ["--data", str(tmp_path), "--model", "fake-1", "--base-url", "http://fake.test/v1"]
    fake = Finder()
    for _ in range(2):  # the second time there is nothing left to ask
        assert await control.main(options, transport=fake.transport, sleep=no_sleep) == 0
    assert [request["kind"] for request in fake.requests] == ["check"]
    assert "密knows何。" in fake.requests[0]["text"]
    [result] = json.loads((tmp_path / "control.json").read_text("utf-8"))
    assert [one["n"] for one in result["found"]] == [2]
    assert result["others"] == [] and result["unproved"] == 1
    data = json.loads((tmp_path / "01.json").read_text("utf-8"))
    assert data == json.loads(case.model_dump_json()), "the data stay as they are"

    (tmp_path / "README.md").write_text("<!-- results -->\n<!-- /results -->\n", encoding="utf-8")
    assert analyse.main(["--data", str(tmp_path), "--out", str(tmp_path)]) == 0
    assert "埋了 1 句，找到 1 句，误报 0 句" in (tmp_path / "README.md").read_text("utf-8")

    with pytest.raises(ValueError, match="knows this"):
        control.plant(case, {**seed, "n": next(turn.n for turn in case.turns if turn.by == owner)})


def test_the_measures():
    same = "上个月我在门口数过一回，"
    twins = scene(same + "人很多。", same + "车很少。", "完全不同的一段话，讲的是别的事情。")
    assert 0 < analyse.same_words(twins) < 100
    assert analyse.same_words(scene("我说东家的事情。", "他讲西边的故事。")) == 0
    assert analyse.same_words(scene("要不要养猫？要不要养猫？", "要不要养猫？")) == 0, (
        "words of the question are everybody's"
    )
    assert analyse.distance(twins) == 4, "an unknown mark is left out"
    assert analyse.numbers(["五点四十到的，花了六十八块，1200 户。" + "字" * 79]) == 3
    assert analyse.numbers(["有一个人，说了一下，几天就好，十分难，千万别来。"]) == 0
    assert analyse.overheard(scene("我见过乙某。", "没事。", "乙某见过一只黑猫，对吧。")) == 2


def test_the_picture_is_a_picture_even_when_nothing_happened():
    one = {"apart": 0, "together": 0, "topics": [[0, 0], [0, 0]], "higher": {}}
    result = {"topics": ["01", "02"], "measures": dict.fromkeys(analyse.SHOWN, one)}
    for lang in ("zh", "en"):
        for sky in ("day", "night"):
            svg = analyse.chart(result, lang, sky)
            ElementTree.fromstring(svg)
            assert "nan" not in svg and "None" not in svg
    assert [analyse.ceiling(top) for top in (0, 0.4, 1, 3.2, 7, 12, 88, 100)] == [
        1,
        0.4,
        1,
        4,
        8,
        20,
        100,
        100,
    ]


def test_the_topics():
    topics = [json.loads(line) for line in (STUDY / "topics.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [topic["id"] for topic in topics] == [f"{n:02}" for n in range(1, 11)]
    assert all(topic["topic"].endswith("？") and topic["context"].endswith("。") for topic in topics)


def test_the_published_numbers_come_from_the_published_data(tmp_path):
    for page in STUDY.glob("README*.md"):
        shutil.copy(page, tmp_path)
    assert analyse.main(["--out", str(tmp_path)]) == 0
    made = sorted(path.name for path in tmp_path.iterdir())
    assert len(made) == 7
    for name in made:
        assert (tmp_path / name).read_text("utf-8") == (STUDY / name).read_text("utf-8"), name


def test_what_we_say_about_the_numbers_is_what_they_say():
    result = json.loads((STUDY / "result.json").read_text("utf-8"))
    judge = {name: tuple(won.values()) for name, won in result["judge"].items()}  # apart, together, neither
    told = [round(result["measures"]["told"][arm] / 2) for arm in run.ARMS]  # percent of fifty people
    chinese, english = ((STUDY / name).read_text("utf-8") for name in ("README.md", "README.en.md"))
    assert (told, judge["rooms/people"], judge["table/people"][:2], judge["table/facts"][:2]) == (
        [15, 21],
        (1, 4, 5),
        (3, 4),
        (8, 2),
    )
    for words in (
        "五十件里 15 件，合写 21 件",
        "合写赢 4 个，分开赢 1 个，5 个分不出；桌上是 4 比 3",
        "8 比 2",
    ):
        assert words in chinese
    flat = re.sub(r"\s+", " ", english)
    for words in (
        "15 times out of 50, against 21",
        "4 times, separate calls once",
        "difference 5 times",
        "4 to 3",
        "8 to 2",
    ):
        assert words in flat


def test_the_published_control_can_be_replayed():
    data = STUDY / "data"
    results = json.loads((data / "control.json").read_text("utf-8"))
    seeds = [json.loads(line) for line in control.SEEDS.read_text("utf-8").splitlines()]
    answered = {call["act"]: call for call in load_log(data / "control.json") if not call["error"]}
    assert len(answered) == len(seeds) == len(results) == 10
    for seed, result in zip(seeds, results, strict=True):
        case = run.Case.model_validate_json((data / f"{seed['id']}.json").read_text("utf-8"))
        scene, call = control.plant(case, seed), answered[f"control {seed['id']}"]
        assert call["messages"] == run.knows(scene)
        assert control.sort(run.read_evidence(first_object(call["answer"]), scene), seed) == result
