"""What the engine tells the page, kept as a file so that the page's own tests can read it.

If the engine's events change on purpose: UPDATE_SHARED=1 pytest tests/test_shared.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from tuiyanju.check import leaks

from .fake import Fake, perform

SHARED = Path(__file__).with_name("shared")


def steady(data: object) -> object:
    """The same data without the parts that depend on the clock."""
    if isinstance(data, dict):
        return {key: "2026-01-01" if key == "date" else steady(value) for key, value in data.items()}
    return [steady(item) for item in data] if isinstance(data, list) else data


async def test_the_page_is_tested_with_what_the_engine_really_sends():
    fake = Fake()
    session, events = await perform(fake, size="short")
    session.id = "shared"
    for event in events:
        if "session" in event:
            event["session"]["id"] = "shared"
    told = {"events": events, "calls": fake.log, "leaks": leaks(session, fake.log)}
    told = steady(json.loads(json.dumps(told, ensure_ascii=False)))
    path = SHARED / "session.json"
    if os.environ.get("UPDATE_SHARED"):
        path.write_text(json.dumps(told, ensure_ascii=False, indent=1) + "\n", "utf-8", newline="\n")
    assert told == json.loads(path.read_text("utf-8")), __doc__
