"""A session is written down after every step. Nothing that happens to the file may cost what is already there."""

from __future__ import annotations

import errno
import threading
from pathlib import Path

import pytest

from tuiyanju.errors import CannotSave
from tuiyanju.session import Session, write

RECORDED = Path(__file__).parents[1] / "web" / "runs" / "delivery.json"


@pytest.fixture
def saved(tmp_path):
    session = Session.load(RECORDED)
    return session, session.save(tmp_path / "sessions" / "one.json")


def test_a_saved_session_comes_back_as_it_was(saved):
    session, path = saved
    assert Session.load(path) == session
    assert [one.name for one in path.parent.iterdir()] == ["one.json"]


def test_a_file_that_somebody_holds_for_a_moment_is_saved_all_the_same(saved):
    session, path = saved
    session.topic = "换一个问题？"
    held = path.open("rb")  # as a virus scanner or a sync client does; Windows refuses to replace it now
    threading.Timer(0.3, held.close).start()
    session.save(path)
    assert Session.load(path).topic == "换一个问题？"


def test_a_file_that_is_refused_a_few_times_is_saved_all_the_same(tmp_path, monkeypatch):
    refused, put = [], Path.replace

    def replace(self, target):
        if len(refused) < 3:
            refused.append(target)
            raise PermissionError(errno.EACCES, "Permission denied", str(target))
        return put(self, target)

    monkeypatch.setattr(Path, "replace", replace)
    write(tmp_path / "one.json", "{}")
    assert len(refused) == 3 and (tmp_path / "one.json").read_text("utf-8") == "{}\n"


def test_a_full_disk_leaves_what_was_saved_before(saved, monkeypatch):
    session, path = saved

    def half(self, text, **options):
        with self.open("w", encoding="utf-8") as file:
            file.write(text[: len(text) // 2])
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(Path, "write_text", half)
    with pytest.raises(CannotSave, match="No space left"):
        session.model_copy(update={"topic": "换一个问题？"}).save(path)
    assert Session.load(path) == session
