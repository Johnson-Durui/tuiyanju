"""Turns data/*.json into numbers and one picture. Asks no model anything.

    python study/analyse.py      writes result.json, chart.*.svg and the results in README*.md

What is measured, and why, was written down in README.md before the first call was made.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from html import escape
from itertools import combinations
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]

from run import ARMS, Case  # noqa: E402

from tuiyanju.check import leaks  # noqa: E402
from tuiyanju.session import Session, load_log  # noqa: E402
from tuiyanju.text import fold  # noqa: E402

RUN = 6  # characters in a row that make two texts "say the same"
WROTE = {"apart": ("room", "turn"), "together": ("all rooms", "all turns")}  # the calls behind each arm

# ── what is counted in the monologues ────────────────────────────────────────


def runs(*texts: str) -> set[str]:
    """All runs of six letters. Punctuation and spaces do not count."""
    found = set()
    for text in texts:
        letters = re.sub(r"[\W_]", "", fold(text)[0])
        found |= {letters[i : i + RUN] for i in range(len(letters) - RUN + 1)}
    return found


def same_words(scene: Session) -> float:
    """How much of a monologue somebody else said in the same words, in percent.

    Words of the question, its background and the axes do not count: everybody was given those.
    """
    given = runs(scene.topic, scene.context, *(end for axis in scene.axes for end in (axis.left, axis.right)))
    said = [runs(person.room.text) - given for person in scene.people]
    shares = []
    for i, mine in enumerate(said):
        others = set().union(*said[:i], *said[i + 1 :])
        shares.append(100 * len(mine & others) / max(len(mine), 1))
    return mean(shares)


def distance(scene: Session) -> float:
    """How far apart two people stand on an axis, on average. 0 is the same place, 4 the two ends."""
    apart = []
    for one, other in combinations(scene.people, 2):
        for axis in scene.axes:
            marks = one.room.stance.get(axis.id), other.room.stance.get(axis.id)
            if None not in marks:
                apart.append(abs(marks[0] - marks[1]))
    return mean(apart) if apart else 0.0


# 五点四十, 六十八块, 1200 户 — but not 一个, 几天 or 有点, which are only manners of speaking.
UNIT = "点分秒天号月年岁块元毛万千百人个家层栋楼次回趟单斤米里平页张份遍台辆双条包件顿句户级成"
NUMBER = re.compile(rf"\d+(?:\.\d+)?|[零〇一二两三四五六七八九十百千万半]+(?=[{UNIT}])")
VAGUE = {"一", "半", "百", "千", "万"}
IDIOM = re.compile("十分(?!钟|之)|千万(?=别|不|要)|万一|乱七八糟|七上八下|三三两两|三番五次|一五一十")


def numbers(texts: list[str]) -> float:
    """Exact numbers for every hundred characters: a rough sign of how concrete somebody is."""
    found = sum(1 for text in texts for hit in NUMBER.findall(IDIOM.sub("", text)) if hit not in VAGUE)
    return 100 * found / max(sum(map(len, texts)), 1)


def overheard(scene: Session) -> int:
    """Monologues with somebody else's name or private words in them. Nobody could know those."""
    before = scene.bare()  # the people as they were cast, before anybody spoke
    said = [
        {"act": "room", "by": person.id, "messages": [{"content": person.room.text}]}
        for person in scene.people
    ]
    return len({leak["by"] for leak in leaks(before, said)})


# ── and in the conversation ──────────────────────────────────────────────────


def yields(scene: Session) -> float:
    """Lines that give way, in percent. The first line answers nobody."""
    answered = scene.turns[1:]
    return 100 * sum(turn.move == "yield" for turn in answered) / len(answered)


def quotes(scene: Session) -> float:
    """Lines whose quote is word for word what that person said before, in percent."""
    answered = scene.turns[1:]
    return 100 * sum(bool(turn.quote) for turn in answered) / len(answered)


def measure(case: Case, arm: str) -> dict[str, float]:
    rooms, table = case.scene("rooms", arm), case.scene("table", arm)
    alone, aloud = [p.room.text for p in rooms.people], [turn.text for turn in table.turns]
    evidence = case.checked[arm]
    return {
        "strange": len(evidence["strange"]),
        "told": 100 * len(evidence["told"]) / len(table.people),
        "yields": yields(table),
        "same_words": same_words(rooms),
        "distance": distance(rooms),
        "numbers": numbers(alone),
        "overheard": overheard(rooms),
        "quotes": quotes(table),
        "numbers_table": numbers(aloud),
        "length": mean(map(len, alone)),
        "length_table": mean(map(len, aloud)),
    }


def verdict(case: Case, what: str, question: str) -> str:
    """The arm that won whichever of the two was shown first. Anything else is `neither`."""
    winners = set()
    for first in ARMS:
        answer = case.judged[f"{what}/{first}"][question]["answer"]
        second = next(arm for arm in ARMS if arm != first)
        winners.add({0: "neither", 1: first, 2: second}[answer])
    return winners.pop() if len(winners) == 1 else "neither"


def cost(logs: list[list[dict]], arm: str) -> dict[str, float]:
    """What one topic takes: how many calls, and how many characters went in and out."""
    calls = [call for log in logs for call in log if call["act"] in WROTE[arm]]
    characters = sum(
        len(call["answer"] or "") + sum(len(part["content"]) for part in call["messages"]) for call in calls
    )
    return {"calls": round(len(calls) / len(logs), 1), "characters": round(characters / len(logs))}


def summarise(cases: list[Case], logs: list[list[dict]], control: list[dict] = ()) -> dict:
    values = {arm: [measure(case, arm) for case in cases] for arm in ARMS}
    measures = {}
    for name in values["apart"][0]:
        pairs = [(a[name], b[name]) for a, b in zip(values["apart"], values["together"], strict=True)]
        measures[name] = {
            "apart": round(mean(a for a, _ in pairs), 2),
            "together": round(mean(b for _, b in pairs), 2),
            "topics": [[round(a, 2), round(b, 2)] for a, b in pairs],
            "higher": {
                "apart": sum(a > b for a, b in pairs),
                "together": sum(b > a for a, b in pairs),
                "equal": sum(a == b for a, b in pairs),
            },
        }
    judged = {}
    for what in ("rooms", "table"):
        for question in ("people", "facts"):
            won = [verdict(case, what, question) for case in cases]
            judged[f"{what}/{question}"] = {arm: won.count(arm) for arm in (*ARMS, "neither")}
    recorded = [case.apart.recorded for case in cases]
    return {
        "models": sorted({one.model for one in recorded}),
        "dates": sorted({one.date for one in recorded}),
        "topics": [case.id for case in cases],
        "calls": sum(map(len, logs)),
        # Was the first arm really apart? Looked up in the requests themselves.
        "leaks": sum(len(leaks(case.apart, log)) for case, log in zip(cases, logs, strict=True)),
        "unproved": {arm: sum(case.checked[arm]["unproved"] for case in cases) for arm in ARMS},
        "control": {
            "planted": len(control),
            "found": sum(bool(one["found"]) for one in control),
            "others": sum(len(one["others"]) for one in control),
        },
        "cost": {arm: cost(logs, arm) for arm in ARMS},
        "measures": measures,
        "judge": judged,
    }


# ── words for people ─────────────────────────────────────────────────────────

SAY = {
    "zh": {
        "apart": "分开", "together": "合写", "neither": "分不出", "table": "桌上", "rooms": "屋里",
        "strange": ("说了自己不可能知道的事", "每场九句里有几句"),
        "told": ("把没人知道的那件事说了出来", "五个人里，占百分之几"),
        "yields": ("承认对方说得对", "占回应的百分之几"),
        "same_words": ("和别人用了同样的话", "占独白的百分之几"),
        "distance": ("两个人的立场隔多远", "0 是同一个位置，4 是两头"),
        "numbers": ("独白里的具体数字", "每一百个字里有几个"),
        "overheard": ("独白里出现了别人的名字或底细", "五段里有几段"),
        "quotes": ("引用的话逐字都对", "占回应的百分之几"),
        "numbers_table": ("桌上的具体数字", "每一百个字里有几个"),
        "length": ("独白长度", "平均多少个字"),
        "length_table": ("桌上每句的长度", "平均多少个字"),
        "rooms/people": "独白更像几个不同的人", "rooms/facts": "独白里具体的事更多",
        "table/people": "桌上更像几个不同的人", "table/facts": "桌上具体的事更多",
        "head": "| 代码数的 | 分开 | 合写 | {n} 个话题里 |", "more": "分开高 {apart}，合写高 {together}，一样 {equal}",
        "judged": "| 模型盲评，两种顺序都选它才算 | 分开 | 合写 | 分不出 |",
        "made": "{models}，{dates}，{n} 个话题，{calls} 次调用。",
        "control": "把别人的底细埋一句到合写的桌上，再照样找一遍：埋了 {planted} 句，找到 {found} 句，误报 {others} 句。",
        "cost": "写完一个话题的独白和对话，分开要 {apart[calls]:g} 次调用，来回 {apart[characters]:,} 个字；"
        "合写要 {together[calls]:g} 次，{together[characters]:,} 个字。",
        "alt": "六张小图比较分开调用和一次写完：",
        "lines": "每条细线是一个话题，粗线是 {n} 个话题的平均。",
    },
    "en": {
        "apart": "apart", "together": "together", "neither": "no difference", "table": "at the table", "rooms": "alone",
        "strange": ("Said what they could not know", "lines out of nine"),
        "told": ("Private fact came out at the table", "percent of the five people"),
        "yields": ("Admitted the other was right", "percent of the answers"),
        "same_words": ("Used the same words as others", "percent of a monologue"),
        "distance": ("Distance between two people", "0 same place, 4 opposite ends"),
        "numbers": ("Exact numbers in the monologues", "per hundred characters"),
        "overheard": ("Monologues naming others or their secrets", "out of five"),
        "quotes": ("Quotes that are word for word right", "percent of the answers"),
        "numbers_table": ("Exact numbers at the table", "per hundred characters"),
        "length": ("Length of a monologue", "characters"),
        "length_table": ("Length of a line at the table", "characters"),
        "rooms/people": "Monologues sound more like different people", "rooms/facts": "Monologues hold more facts",
        "table/people": "The table sounds more like different people", "table/facts": "The table holds more facts",
        "head": "| Counted by code | apart | together | of {n} topics |",
        "more": "apart higher in {apart}, together in {together}, equal in {equal}",
        "judged": "| Blind verdict, counted only if it holds in both orders | apart | together | no difference |",
        "made": "{models}, {dates}, {n} topics, {calls} calls.",
        "control": "With one private fact of somebody else planted in each table that came out of one call, and the "
        "same search again: {planted} planted, {found} found, {others} false alarms.",
        "cost": "Writing the monologues and the conversation of one topic takes {apart[calls]:g} calls apart, "
        "{apart[characters]:,} characters in and out, and {together[calls]:g} calls together, "
        "{together[characters]:,} characters.",
        "alt": "Six small charts comparing separate calls with one call:",
        "lines": "A thin line is one topic, the strong line the average of {n}.",
    },
}  # fmt: skip
SHOWN = ("strange", "told", "yields", "same_words", "distance", "numbers")  # in the picture


def short(value: float) -> str:
    return f"{value:.0f}" if value >= 10 or value == int(value) else f"{value:.1f}"


def table(result: dict, lang: str) -> str:
    say, n = SAY[lang], len(result["topics"])
    lines = [say["head"].format(n=n), "| --- | --: | --: | --- |"]
    for name, one in result["measures"].items():
        what, unit = say[name]
        numbers_ = f"{short(one['apart'])} | {short(one['together'])}"
        lines.append(f"| {what}<br><sub>{unit}</sub> | {numbers_} | {say['more'].format(**one['higher'])} |")
    lines += ["", say["judged"], "| --- | --: | --: | --: |"]
    for name, won in result["judge"].items():
        lines.append(f"| {say[name]} | {won['apart']} | {won['together']} | {won['neither']} |")
    facts = {
        "models": " + ".join(result["models"]),
        "dates": " – ".join(result["dates"]),
        "calls": result["calls"],
    }
    lines += ["", say["cost"].format(**result["cost"])]
    if result["control"]["planted"]:
        lines += ["", say["control"].format(**result["control"])]
    return "\n".join([*lines, "", say["made"].format(n=n, **facts)])


# ── the picture ──────────────────────────────────────────────────────────────

INKS = {
    "day": {"page": "#fffdf8", "ink": "#221d18", "soft": "#6b6155", "rule": "#d9d0c1", "one": "#b7ab9b", "all": "#a8281e"},
    "night": {"page": "#15110d", "ink": "#f3e8d6", "soft": "#b9a88f", "rule": "#45392e", "one": "#8a765f", "all": "#f0b35f"},
}  # fmt: skip
WIDE, TALL, GAP = 420, 330, 40


def ceiling(top: float) -> float:
    """The next round number above, for the end of a scale."""
    size = 10 ** (len(str(int(top))) - 1) if top >= 1 else 0.1
    return next(step * size for step in (1, 2, 3, 4, 5, 6, 8, 10, 20) if step * size >= top) if top else 1


def chart(result: dict, lang: str, sky: str) -> str:
    """One small chart per measure. A thin line is a topic, the strong one is the average."""
    say, ink = SAY[lang], INKS[sky]
    width, height = 2 * WIDE + 3 * GAP, 3 * TALL + 2 * GAP
    parts = []

    def text(x: float, y: float, size: int, words: str, color: str = "soft", anchor: str = "start") -> None:
        weight = 600 if color == "ink" else 400
        parts.append(
            f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" '
            f'fill="{ink[color]}">{escape(words)}</text>'
        )

    def line(path: str, color: str, wide: float) -> None:
        parts.append(f'<path d="{path}" stroke="{ink[color]}" stroke-width="{wide}" fill="none"/>')

    for i, name in enumerate(SHOWN):
        one, (what, unit) = result["measures"][name], say[name]
        x, y = GAP + (i % 2) * (WIDE + GAP), GAP + (i // 2) * TALL
        left, right, floor, high = x + 70, x + WIDE - 70, y + 256, 140
        top = ceiling(max(max(pair) for pair in one["topics"]))
        heights = [[round(floor - high * value / top, 1) for value in pair] for pair in one["topics"]]
        ends = [round(floor - high * one[arm] / top, 1) for arm in ARMS]

        text(x, y + 24, 25, what, "ink")
        text(x, y + 56, 20, unit)
        line(f"M{left} {floor}H{right}M{left} {floor - high}H{right}", "rule", 1)
        text((left + right) / 2, floor - high - 7, 17, short(top), anchor="middle")
        text((left + right) / 2, floor + 21, 17, "0", anchor="middle")
        line("".join(f"M{left} {a}L{right} {b}" for a, b in heights), "one", 1.5)
        line(f"M{left} {ends[0]}L{right} {ends[1]}", "all", 4)
        for px, py, arm, anchor, off in (
            (left, ends[0], "apart", "end", -14),
            (right, ends[1], "together", "start", 14),
        ):
            parts.append(
                f'<circle cx="{px}" cy="{py}" r="7" fill="{ink["all"]}" stroke="{ink["page"]}" stroke-width="2"/>'
            )
            text(px + off, py + 9, 26, short(one[arm]), "ink", anchor)
            text(px, floor + 30, 20, say[arm], anchor="middle")
    text(GAP, height - GAP, 20, say["lines"].format(n=len(result["topics"])))

    averages = "; ".join(
        f"{say[name][0]}: " + ", ".join(f"{say[arm]} {short(result['measures'][name][arm])}" for arm in ARMS)
        for name in SHOWN
    )
    fonts = "-apple-system, 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', 'Noto Sans CJK SC', sans-serif"
    return "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" font-family="{fonts}">',
            f"<title>{escape(say['alt'])} {escape(averages)}</title>",
            f'<rect width="{width}" height="{height}" fill="{ink["page"]}"/>',
            *parts,
            "</svg>\n",
        ]
    )


# ── writing it down ──────────────────────────────────────────────────────────


def put(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def between(page: str, text: str) -> str:
    """The page with the results between its two marks replaced."""
    return re.sub(
        r"(<!-- results -->\n).*?(<!-- /results -->)", lambda m: f"{m[1]}{text}\n{m[2]}", page, flags=re.S
    )


def show(result: dict, lang: str) -> str:
    alt = SAY[lang]["alt"].rstrip("：:")
    pictures = (
        f'<picture>\n  <source media="(prefers-color-scheme: dark)" srcset="chart.{lang}.night.svg">\n'
        f'  <img src="chart.{lang}.day.svg" alt="{alt}" width="880">\n</picture>'
    )
    return f"\n{pictures}\n\n{table(result, lang)}\n"


def main(argv: list[str] | None = None) -> int:
    made = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    made.add_argument("--data", type=Path, default=HERE / "data")
    made.add_argument("--out", type=Path, default=HERE)
    args = made.parse_args(argv)
    control = args.data / "control.json"
    files = sorted(path for path in args.data.glob("*.json") if "." not in path.stem and path != control)
    cases = [Case.model_validate_json(path.read_text(encoding="utf-8")) for path in files]
    whole = [case for case in cases if len(case.judged) == 4 and len(case.checked) == 2]
    for case in cases:
        if case not in whole:
            print(f"  {case.id} 还没跑完，这次不算它")
    if not whole:
        print("  没有可以算的数据。先跑 python study/run.py", file=sys.stderr)
        return 1
    logs = [load_log(path) for path, case in zip(files, cases, strict=True) if case in whole]
    result = summarise(whole, logs, json.loads(control.read_text("utf-8")) if control.is_file() else [])
    put(args.out / "result.json", json.dumps(result, ensure_ascii=False, indent=1) + "\n")
    for lang in SAY:
        for sky in INKS:
            put(args.out / f"chart.{lang}.{sky}.svg", chart(result, lang, sky))
        page = args.out / ("README.md" if lang == "zh" else f"README.{lang}.md")
        if page.is_file():
            put(page, between(page.read_text(encoding="utf-8"), show(result, lang)))
    print(re.sub(r"<br><sub>(.*?)</sub>", r"（\1）", table(result, "zh")))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
