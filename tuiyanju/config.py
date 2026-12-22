"""Settings from the environment or a .env file, and where the prompts and the page live."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

from .errors import SetupError

PACKAGE = Path(__file__).resolve().parent
OPENAI = "https://api.openai.com/v1"
LOOPBACK = frozenset({"127.0.0.1", "localhost", "::1"})
# Values people leave in .env after copying .env.example.
PLACEHOLDERS = {"sk-your-relay-key", "your-api-key", "your_api_key_here", "sk-xxx", "changeme"}


def asset(name: str) -> Path:
    """`prompts` or `web`: inside the installed package, or next to it in a clone."""
    inside = PACKAGE / "files" / name
    return inside if inside.is_dir() else PACKAGE.parent / name


@dataclass(frozen=True)
class Settings:
    base_url: str = OPENAI
    api_key: str = ""
    model: str = ""
    timeout: float = 300
    concurrency: int = 6
    rate_per_minute: int = 20

    @classmethod
    def read(cls, env: Mapping[str, str] | None = None) -> Settings:
        """Read the environment. The names 2.0 used still work."""
        if env is None:
            for folder in dict.fromkeys((Path.cwd(), PACKAGE.parent)):
                load_dotenv(folder / ".env")
            env = os.environ

        def first(*names: str) -> str:
            return next((env[n].strip() for n in names if env.get(n, "").strip()), "")

        def number(name: str, default: int, low: int, high: int) -> int:
            try:
                return max(low, min(int(first(name)), high))
            except ValueError:
                return default

        key = first("OPENAI_API_KEY", "API_KEY")
        url = first("OPENAI_BASE_URL", "BASE_URL", "OPENAI_API_BASE", "API_BASE_URL")
        return cls(
            base_url=full_url(url),
            api_key="" if key.lower() in PLACEHOLDERS else key,
            model=first("OPENAI_MODEL", "MODEL"),
            timeout=number("OPENAI_TIMEOUT", 300, 5, 7200),
            concurrency=number("MAX_CONCURRENT_AGENTS", 6, 1, 10),
            rate_per_minute=number("RATE_LIMIT_PER_MINUTE", 20, 0, 1000),
        )

    def using(self, **changes: object) -> Settings:
        """The same settings with whatever was given on the command line."""
        changes = {name: value for name, value in changes.items() if value}
        if "base_url" in changes:
            changes["base_url"] = full_url(str(changes["base_url"]))
        return replace(self, **changes)

    @property
    def endpoint(self) -> str:
        """Host only: safe to show, and it cannot carry a key."""
        parts = urlsplit(self.base_url)
        return parts.hostname + (f":{parts.port}" if parts.port else "") if parts.hostname else ""

    def check(self) -> None:
        """A key may be missing only when a different endpoint was chosen, such as a local Ollama."""
        if not self.api_key and self.base_url == OPENAI:
            raise SetupError("no_key")


def full_url(url: str) -> str:
    """A bare host gets /v1, which is what nearly every endpoint expects."""
    url = url.strip().rstrip("/")
    if not url:
        return OPENAI
    if "://" not in url:
        url = "http://" + url
    return url if urlsplit(url).path.strip("/") else url + "/v1"
