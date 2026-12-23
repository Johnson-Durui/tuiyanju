"""The ways in which a session can fail to go on. Codes are translated by the interface (web/words.json)."""

from __future__ import annotations


class SetupError(RuntimeError):
    """Nothing can start yet: no key, no model, or nobody at the other end."""

    def __init__(self, code: str, choices: list[str] | None = None) -> None:
        super().__init__(code)
        self.code, self.choices = code, choices or []


class LLMError(RuntimeError):
    """A call that failed for good, or, with `again`, one worth repeating after `wait` seconds."""

    def __init__(self, code: str, detail: str = "", *, again: bool = False, wait: float = 0) -> None:
        super().__init__(detail or code)
        self.code, self.detail, self.again, self.wait = code, detail, again, wait

    @property
    def for_all(self) -> bool:
        """Nobody else would get through either. The session stops here and can go on later."""
        return self.code in ("unreachable", "denied", "busy")


class CannotSave(OSError):
    """A session cannot be written down: no permission, a full disk, something else in the way."""
