"""Small, pure text rules: what may be shown, how it is punctuated, whether a quote is real."""

from __future__ import annotations

import json
import re
import unicodedata

HAN = "\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
WIDE = HAN + "\u3000-\u303f\uff01-\uff60“”‘’…—"


def guess_lang(text: str) -> str:
    """zh, ja, ko or en: enough to pick a typeface, a reading speed and a punctuation rule.

    en stands for everything else as well; `is_english` knows more.
    """
    if re.search("[\u3040-\u30ff]", text):
        return "ja"
    if re.search("[\uac00-\ud7af]", text):
        return "ko"
    return "zh" if re.search(f"[{HAN}]", text) else "en"


# Words that hardly a question in English does without, and hardly one in another language has.
_ENGLISH = re.compile(
    r"\b(?:the|and|should|would|could|our|your|you|what|how|why|who|which|with|this|that|does)\b", re.I
)


def is_english(text: str) -> bool:
    """Whether a text is surely English. If in doubt, no."""
    return bool(_ENGLISH.search(text))


# ── punctuation ──────────────────────────────────────────────────────────────

_FULL = dict(zip(",?!:;()", "，？！：；（）", strict=True))
_MARK = re.compile(rf"(?<=[{WIDE}])([,?!:;()])[ \t]*|([,?!:;()])[ \t]*(?=[{WIDE}])")
_DOTS = re.compile(rf"(?<=[{WIDE}])\.{{3,}}|\.{{3,}}(?=[{WIDE}])")
_STOP = re.compile(rf"(?<=[{HAN}”）])\.(?=\s|$|[{WIDE}])")


def tidy(text: str, lang: str = "zh") -> str:
    """Give Chinese sentences Chinese punctuation.

    Models drop half-width commas between Chinese characters. A mark is widened only where it
    touches one, so 10:30, 3,000 and an address like a@b.com stay as they are. Other languages
    are returned untouched.
    """
    if lang != "zh":
        return text
    text = _DOTS.sub("……", text)
    text = _MARK.sub(lambda m: _FULL[m[1] or m[2]], text)
    text = _STOP.sub("。", text)
    curly = iter("“”" * text.count('"'))
    return re.sub('"', lambda _: next(curly), text)


# ── quotes ───────────────────────────────────────────────────────────────────

_SAME = {"“": '"', "”": '"', "„": '"', "「": '"', "」": '"', "『": '"', "』": '"',
         "‘": "'", "’": "'", "。": ".", "–": "-", "—": "-"}  # fmt: skip
_EDGE = " \t\n\"',.!?:;-()…"


def fold(text: str) -> tuple[str, list[int]]:
    """The text without spaces, width or quote style, and where each kept character came from."""
    kept, origin = [], []
    for i, char in enumerate(text):
        for c in unicodedata.normalize("NFKC", char):
            c = _SAME.get(c, c).lower()
            if not c.isspace():
                kept.append(c)
                origin.extend([i] * len(c))
    return "".join(kept), origin


def find_quote(quote: object, said: str) -> str | None:
    """The exact words in `said` that `quote` claims to repeat, or None if nobody said them.

    Spaces and full-width or half-width punctuation do not matter; every word does. What comes
    back is cut from `said`, so what is shown is always what was said.
    """
    if not isinstance(quote, str):
        return None
    folded, origin = fold(said)
    claimed = fold(quote)[0]
    # First with its own punctuation at the ends, then without: models like to add a full stop.
    for wanted in (claimed.strip("\"'"), claimed.strip(_EDGE)):
        at = folded.find(wanted)
        if at >= 0 and len(wanted.strip(_EDGE)) >= 4:
            return said[origin[at] : origin[at + len(wanted) - 1] + 1]
    return None


# ── the machine-readable tail ────────────────────────────────────────────────

# A room or a turn ends with a marker line and a line of JSON. Nobody should ever see either.
_TAIL = re.compile(
    r"""[\s*#]*[=＝]{3,}                                   # ===立场===
      | \n[\s*#【\[「—-]*(?:立场|动作)[\s*#】\]」:：—-]*\n       # a bare 立场 on its own line
      | \s*```                                            # a code fence
      | \s*\{\s*["“]                                       # the JSON itself
    """,
    re.X,
)
# Anything at the end that could still turn into a tail, or whose punctuation is not settled yet.
_MAYBE = re.compile(r"(?:\n[\s*#【\[「—-]*(?:立|立场|动|动作)?[\s*#】\]」:：—-]*|[\s*#=＝`{,.?!:;()\"“-]*)$")
_THINK = re.compile(r"^\s*<think>.*?(?:</think>\s*|$)", re.S)
_FENCE = re.compile(r"\s*```[^\n`]*(?:\n|$)")  # opens a code fence around the whole answer


class Spoken:
    """Turns a raw model stream into the words that may be shown.

    Feed it pieces as they arrive and show whatever it returns. A <think> block, the tail, and
    anything that might still become a tail are held back. A report has no tail: with `tail=False`
    everything in it is kept.
    """

    def __init__(self, lang: str = "zh", *, tail: bool = True) -> None:
        self.lang, self.tail = lang, tail
        self.raw = ""
        self.shown = ""

    def _split(self) -> tuple[str, str]:
        """The words so far and the tail, without a <think> block or a fence around it all."""
        text = _THINK.sub("", self.raw)
        if fence := _FENCE.match(text):
            text = re.sub(r"\n\s*```\s*$", "", text[fence.end() :])
        tail = _TAIL.search(text) if self.tail else None
        return (text[: tail.start()], text[tail.start() :]) if tail else (text, "")

    def feed(self, piece: str) -> str:
        self.raw += piece
        words, tail = self._split()
        if words.strip() in ("<", "<t", "<th", "<thi", "<thin", "<think", "`", "``"):
            return ""  # may still become a <think> block or a fence
        if not tail:
            words = words[: _MAYBE.search(words).start()]
        words = tidy(words.lstrip(), self.lang)
        fresh = words[len(self.shown) :] if words.startswith(self.shown) else ""
        self.shown += fresh
        return fresh

    def close(self) -> tuple[str, dict]:
        """The finished words, and whatever could be read from the tail ({} if nothing could)."""
        words, tail = self._split()
        try:
            data = first_object(tail) if tail else {}
        except ValueError:
            data = {}
        return tidy(words.strip(), self.lang), data


def objects(value: object) -> list[dict]:
    """The objects in a list. Whatever else a model or an endpoint puts there counts as nothing."""
    return [one for one in value if isinstance(one, dict)] if isinstance(value, list) else []


def first_object(text: str) -> dict:
    """The first complete JSON object in the text. Raises ValueError saying what is wrong."""
    text = _THINK.sub("", text)
    start = text.find("{")
    if start < 0:
        raise ValueError("回答里没有 JSON 对象")
    body = text[start:]
    for candidate in (body, re.sub(r",(\s*[}\]])", r"\1", body)):
        try:
            data, _ = json.JSONDecoder(strict=False).raw_decode(candidate)
        except json.JSONDecodeError as error:
            problem = f"{error.msg}, line {error.lineno} column {error.colno}"
        else:
            if isinstance(data, dict):
                return data
            problem = "not an object"
    raise ValueError(f"JSON 读不出来：{problem}")
