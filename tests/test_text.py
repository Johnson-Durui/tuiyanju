"""What may be shown, how it is punctuated, and whether a quote is real."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tuiyanju.text import Spoken, find_quote, first_object, guess_lang, tidy


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("晚八分钟以内扣两块,再晚扣一半", "晚八分钟以内扣两块，再晚扣一半"),
        ("这四十秒谁跟他们要去?", "这四十秒谁跟他们要去？"),
        ("一单4.2,你算", "一单4.2，你算"),
        ("你听着: 十点半", "你听着：十点半"),
        ("我(去年)说过.", "我（去年）说过。"),
        ("等等...算了", "等等……算了"),
        ('他说"行",就走了', "他说“行”，就走了"),
        ("10:30 到 3,000 人，a@b.com", "10:30 到 3,000 人，a@b.com"),
        ("1. 第一条", "1. 第一条"),
    ],
)
def test_chinese_punctuation(raw, clean):
    assert tidy(raw) == clean
    assert tidy(clean) == clean


def test_other_languages_keep_their_punctuation():
    assert tidy("Well, he said “no”, so what?", "en") == "Well, he said “no”, so what?"


@pytest.mark.parametrize(
    ("question", "lang"),
    [("要不要招人？", "zh"), ("Should we hire?", "en"), ("採用するべき？", "ja"), ("뽑아야 할까?", "ko")],
)
def test_language_of_the_question(question, lang):
    assert guess_lang(question) == lang


QUOTES = json.loads(Path(__file__).with_name("shared").joinpath("quotes.json").read_text("utf-8"))


@pytest.mark.parametrize("case", QUOTES, ids=lambda case: str(case["quote"])[:20])
def test_a_quote_is_cut_from_what_was_said(case):
    """The same cases are read by tests/page.test.mjs, because the page checks quotes too."""
    assert find_quote(case["quote"], case["said"]) == case["found"]


TAILS = [
    '\n\n===立场===\n{"stance": {"a1": -2}, "line": "不让"}',
    '\n===立场=== {"stance": {"a1": -2}, "line": "不让"}',
    '\n**===立场===**\n```json\n{"stance": {"a1": -2}, "line": "不让"}\n```',
    '\n＝＝＝立场＝＝＝\n{"stance": {"a1": -2}, "line": "不让"}',
    '\n立场：\n{"stance": {"a1": -2}, "line": "不让"}',
    '\n【立场】\n{"stance": {"a1": -2}, "line": "不让"}',
    '\n```json\n{"stance": {"a1": -2}, "line": "不让"}\n```',
    '\n{"stance": {"a1": -2}, "line": "不让"}',
    '{"stance": {"a1": -2}, "line": "不让"}',
]


@pytest.mark.parametrize("tail", TAILS)
@pytest.mark.parametrize("step", [1, 2, 3, 7, 500])
def test_the_tail_is_never_shown_while_streaming(tail, step):
    words = "没看见就行了?那要是你家的呢?\n\n我立场就这样,一单 4.2 块。"
    clean = "没看见就行了？那要是你家的呢？\n\n我立场就这样，一单 4.2 块。"
    spoken, screen = Spoken(), ""
    for i in range(0, len(words + tail), step):
        screen += spoken.feed((words + tail)[i : i + step])
        assert clean.startswith(screen), f"showed {screen!r}"
    text, data = spoken.close()
    assert text == clean
    assert data == {"stance": {"a1": -2}, "line": "不让"}


@pytest.mark.parametrize("step", [1, 4, 500])
def test_thinking_out_loud_is_never_shown(step):
    raw = "<think>他应该先生气。\n{…}</think>\n\n那天是星期四。"
    spoken, screen = Spoken(), ""
    for i in range(0, len(raw), step):
        screen += spoken.feed(raw[i : i + step])
        assert "生气" not in screen and "<" not in screen
    assert spoken.close() == ("那天是星期四。", {})


def test_an_unreadable_tail_loses_the_marks_but_not_the_words():
    spoken = Spoken()
    spoken.feed('我说完了。\n===立场===\n{"stance": {"a1": ')
    assert spoken.close() == ("我说完了。", {})


def test_first_object():
    assert first_object('好的：```json\n{"a": [1, 2,],}\n``` 以上') == {"a": [1, 2]}
    assert first_object('{"a": "两行\n字"} {"b": 1}') == {"a": "两行\n字"}
    for bad in ("没有", '{"a": "他说"行""}', "[1, 2]"):
        with pytest.raises(ValueError):
            first_object(bad)


@pytest.mark.parametrize("step", [1, 4, 1000])
@pytest.mark.parametrize("fence", ["```markdown\n", "```\n", "\n```md \n", ""])
def test_a_report_has_no_tail_and_may_come_in_a_code_fence(fence, step):
    body = '# 一句话\n在争谁来扛。\n\n标题\n===\n\n## 动作\n先这样。\n\n```\n一张表\n```\n\n{"a"}结尾。'
    raw = f"{fence}{body}" + ("\n```\n" if fence else "")
    spoken = Spoken("en", tail=False)
    shown = "".join(spoken.feed(raw[i : i + step]) for i in range(0, len(raw), step))
    assert spoken.close() == (body, {})
    assert len(shown) > 40 and body.startswith(shown)


def test_words_in_a_code_fence_are_words_too():
    spoken = Spoken("zh")
    assert spoken.feed("```") == spoken.feed("text") == ""
    spoken.feed('\n我先说。\n===立场===\n{"line": "不退"}\n```')
    assert spoken.close() == ("我先说。", {"line": "不退"})
