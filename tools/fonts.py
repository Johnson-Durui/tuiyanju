"""Cut the page's typeface down to the characters the page really uses.

Many systems have no Chinese serif, and a whole one is 25 MB. The recorded sessions and the interface
need about a thousand characters, so only those are shipped. Run this again after adding a session:

    uv run --with fonttools --with brotli python tools/fonts.py NotoSerifSC-VF.ttf

The source is Noto Serif SC (variable), from fonts.google.com or a current Windows. tests/page.test.mjs
fails when a recorded session uses a character that is missing here.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

WEB = Path(__file__).resolve().parent.parent / "web"
FONTS = WEB / "fonts"
FAMILY = "TYJ Serif"
ALWAYS = "".join(map(chr, range(0x20, 0x7F))) + "　、。《》〈〉「」『』【】（）！？：；，…—·“”‘’％～￥°×"


def characters() -> str:
    """Every character in the Chinese interface, the shelf and the Chinese recordings."""
    texts = [ALWAYS, *json.loads((WEB / "words.json").read_text("utf-8"))["zh"].values()]
    texts += [
        path.read_text("utf-8") for path in WEB.glob("runs/*.json") if not path.name.endswith(".calls.json")
    ]
    return "".join(sorted(set("".join(texts)) - set("\n\r\t")))


def main(source: str) -> None:
    text = characters()
    font = TTFont(source)
    missing = set(text) - {chr(code) for code in font.getBestCmap()}
    options = subset.Options()
    options.hinting = False
    options.notdef_outline = True
    options.name_IDs = [0, 1, 2, 4, 6, 13, 14]
    options.layout_features = [
        "ccmp",
        "kern",
        "liga",
        "locl",
        "halt",
        "chws",
    ]  # the last two close up punctuation
    cutter = subset.Subsetter(options)
    cutter.populate(text=text)
    cutter.subset(font)
    font = instancer.instantiateVariableFont(font, {"wght": (400, 600)})
    for record in font["name"].names:
        if record.nameID in (1, 4, 6):
            record.string = FAMILY.replace(" ", "") if record.nameID == 6 else FAMILY
    font.flavor = "woff2"
    FONTS.mkdir(exist_ok=True)
    font.save(FONTS / "serif.woff2")
    (FONTS / "characters.txt").write_text(
        "".join(c for c in text if c not in missing) + "\n", "utf-8", newline="\n"
    )
    size = (FONTS / "serif.woff2").stat().st_size
    print(
        f"{len(text) - len(missing)} characters, {size // 1024} KB"
        + (f", not in the source: {''.join(sorted(missing))}" if missing else "")
    )


if __name__ == "__main__":
    main(*sys.argv[1:])
