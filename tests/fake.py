"""A pretend OpenAI-compatible endpoint. It records every request and can be told to misbehave.

Each person has a password for every private thing about them, so a leak shows up as a plain
substring in somebody else's request.
"""

from __future__ import annotations

import json
from collections.abc import Callable

import httpx

from tuiyanju.engine import new_session, play
from tuiyanju.llm import LLM

NAMES = ["何丽娟", "沈国华", "马德顺", "罗建平", "田敏", "丁小雨"]
MARKS = [(-2, -2, -1), (-1, -1, -2), (1, 1, 0), (0, 1, 1), (2, 1, 2), (1, -2, 0)]
PRIVATE = ("stake", "fear", "knows", "blind", "voice", "why")


def cast_answer(count: int) -> dict:
    people = [
        {"name": name, "age": 30 + i, "who": f"公开身份{name[0]}"}
        | {field: f"密{field}{name[0]}" for field in PRIVATE}
        for i, name in enumerate(NAMES[:count])
    ]
    axes = [{"left": f"左{i}", "right": f"右{i}"} for i in "一二三"]
    return {"surface": "表面", "real": "其实", "axes": axes, "people": people}


def alone(name: str) -> str:
    return f"屋里话{name[0]}，我只在这里讲。"


def aloud(name: str, n: int) -> str:
    return f"桌上话{name[0]}{n}，大家都听见了。"


class Fake:
    """`rules` may answer a request first: given its kind and the person, return a response or None."""

    def __init__(self, rule: Callable[[str, str, int], httpx.Response | None] | None = None) -> None:
        self.rule = rule
        self.requests: list[dict] = []  # {kind, who, text, body}
        self.transport = httpx.MockTransport(self.answer)

    def of(self, kind: str) -> list[dict]:
        return [r for r in self.requests if r["kind"] == kind]

    def answer(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "fake-1"}, {"id": "fake-embedding"}]})
        body = json.loads(request.content)
        text = "\n".join(m["content"] for m in body["messages"])
        kind = kind_of(body["messages"][-1]["content"])
        who = next((n for n in NAMES if f"你是{n}" in text), "")
        self.requests.append(
            {"kind": kind, "who": who, "text": text, "body": body, "headers": request.headers}
        )
        count = len([r for r in self.requests if r["kind"] == kind and r["who"] == who])
        special = self.rule(kind, who, count) if self.rule else None
        return special or stream(self.usual(kind, who, text))

    def usual(self, kind: str, who: str, text: str) -> str:
        if kind == "cast":
            count = next(n for n in (4, 5, 6) if f"选 {n} 个人上场" in text)
            return json.dumps(cast_answer(count), ensure_ascii=False)
        mark = MARKS[NAMES.index(who)] if who else ()
        if kind == "room":
            stance = dict(zip(("a1", "a2", "a3"), mark, strict=True))
            tail = json.dumps({"stance": stance, "line": f"底线{who[0]}"}, ensure_ascii=False)
            return f"{alone(who)}\n\n===立场===\n{tail}"
        if kind == "open":
            return aloud(who, 1)
        if kind == "answer":
            said = text.split("桌上到现在说过的话：\n")[1].split("\n\n轮到你说话")[0].splitlines()
            to, words = said[-1].split(". ", 1)[1].split("：", 1)
            tail = json.dumps({"to": to, "move": "顶", "quote": words[:6]}, ensure_ascii=False)
            return f"{aloud(who, len(said) + 1)}\n===动作===\n{tail}"
        if kind == "exit":
            stance = dict(zip(("a1", "a2", "a3"), mark, strict=True))
            leaving = {"stance": stance, "moved_by": None, "moved_quote": None}
            return json.dumps(
                leaving | {"unsaid": f"没说的{who[0]}，回到家才敢写。", "next": "回家"}, ensure_ascii=False
            )
        return "# 一句话\n在争谁来扛。\n\n# 表面在吵，其实在争\n正文。"


def kind_of(prompt: str) -> str:
    for kind, sign in {
        "repair": "你刚才的回答不能用",
        "cast": "你在为一场多视角推演选人",
        "room": "===立场===",
        "answer": "===动作===",
        "open": "你第一个说",
        "exit": "现在散场了",
        "report": "你是推演局的局长",
    }.items():
        if sign in prompt:
            return kind
    raise AssertionError(f"unknown request: {prompt[:80]}")


def stream(text: str, *, finish: str | None = "stop", done: bool = True, step: int = 3) -> httpx.Response:
    """A streamed answer in small pieces, with a keep-alive comment in between."""
    packets = [{"choices": [{"delta": {"content": text[i : i + step]}}]} for i in range(0, len(text), step)]
    if finish:
        packets.append({"choices": [{"delta": {}, "finish_reason": finish}]})
    lines = [": waiting"] + [f"data: {json.dumps(p, ensure_ascii=False)}" for p in packets]
    lines += ["data: [DONE]"] if done else []
    head = {"content-type": "text/event-stream"}
    return httpx.Response(200, headers=head, content="\n\n".join(lines).encode() + b"\n\n")


def refuse(status: int, message: str = "no", **headers: str) -> httpx.Response:
    return httpx.Response(status, json={"error": {"message": message}}, headers=headers)


async def no_sleep(_: float) -> None:
    pass


def client(fake: Fake, **options) -> LLM:
    options = {"api_key": "sk-secret-key", "sleep": no_sleep} | options
    return LLM("http://fake.test/v1", "fake-1", transport=fake.transport, **options)


async def perform(fake: Fake, topic="小区要不要禁止外卖进门？", size="normal", *, session=None, **options):
    """Play a whole session against the fake. Returns the session and all its events."""
    session = session or new_session(topic, "一个小区。", size)
    llm = client(fake, **options)
    happened = [event async for event in play(session, llm)]
    await llm.close()
    fake.log = llm.log
    return session, happened
