"""A thin client for any OpenAI-compatible endpoint: OpenAI, a relay, vLLM, LM Studio, Ollama.

It sends only `model`, `messages`, `stream` and, for JSON answers, `response_format`. Everything
else (max_tokens, temperature, …) is refused by some endpoint somewhere, so it is left out.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from typing import TypeVar
from urllib.parse import urlsplit

import httpx

from .config import LOOPBACK, Settings
from .errors import LLMError, SetupError
from .prompts import fill
from .text import first_object, objects

T = TypeVar("T")

AGAIN = object()  # the answer broke off and is being asked for again: forget what came so far
CUT = object()  # the endpoint stopped at its own length limit: the answer has no proper end


async def connect(settings: Settings, **options: object) -> LLM:
    """A client that is ready to talk. Without a chosen model it takes the only one on offer."""
    settings.check()
    options |= {"timeout": settings.timeout, "concurrency": settings.concurrency}
    try:
        llm = LLM(settings.base_url, settings.model, settings.api_key, **options)
    except httpx.InvalidURL as error:
        raise SetupError("bad_url") from error
    if not llm.model:
        try:
            offered = await llm.models()
        except LLMError as error:
            await llm.close()
            raise SetupError(error.code) from error
        if len(offered) != 1:
            await llm.close()
            raise SetupError("no_model", offered)
        llm.model = offered[0]
    return llm


class LLM:
    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "",
        *,
        timeout: float = 300,
        attempts: int = 3,
        concurrency: int = 6,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable = asyncio.sleep,
    ) -> None:
        self.model = model
        self.attempts = attempts
        self.log: list[dict] = []  # every request and answer, word for word, repeats included
        self._key = api_key
        self._sleep = sleep
        self._gate = asyncio.Semaphore(concurrency)
        # Structured output is tried in the strictest form first. When an endpoint refuses one,
        # the next is used for the rest of the session.
        self._formats = ["json_schema", "json_object", None]
        self._http = httpx.AsyncClient(
            base_url=base_url.rstrip("/") + "/",
            headers={"Authorization": f"Bearer {api_key}"} if api_key else {},
            timeout=httpx.Timeout(30, read=timeout, pool=None),
            transport=transport,
            # A system proxy must not swallow requests to a model on this very machine.
            trust_env=urlsplit(base_url).hostname not in LOOPBACK,
        )

    async def close(self) -> None:
        await self._http.aclose()

    async def models(self) -> list[str]:
        """The models this endpoint offers for conversation, as far as their names tell."""
        try:
            answer = await self._http.get("models", timeout=15)
            if answer.status_code >= 400:
                raise self._refusal(answer.status_code, answer.content)
            listed = answer.json().get("data") or []
        except httpx.HTTPError as error:
            raise self._broken(error) from error
        except (ValueError, AttributeError):
            return []
        other = ("embed", "whisper", "tts", "dall-e", "image", "moderation", "rerank", "audio")
        names = [str(m["id"]) for m in listed if isinstance(m, dict) and m.get("id")]
        return [n for n in names if not any(word in n.lower() for word in other)]

    async def stream(self, messages: list[dict], schema: dict | None = None, **label) -> AsyncIterator:
        """The answer, piece by piece. May yield AGAIN or CUT between pieces.

        `label` says whose request this is; it goes into the log and nowhere else.
        """
        for attempt in range(1, self.attempts + 1):
            entry = {**label, "messages": messages, "answer": "", "error": "stopped"}
            try:
                async with self._gate:
                    self.log.append(entry)
                    async for piece in self._once(messages, schema):
                        if isinstance(piece, str):
                            entry["answer"] += piece
                        yield piece
                entry["error"] = ""
                return
            except LLMError as error:
                entry["error"] = error.code
                if not error.again or attempt == self.attempts:
                    raise
                await self._sleep(max(error.wait, 2 ** (attempt - 1)))
                yield AGAIN

    async def ask(self, messages: list[dict], schema: dict | None = None, **label) -> str:
        parts: list[str] = []
        async for piece in self.stream(messages, schema, **label):
            if piece is AGAIN:
                parts.clear()
            elif piece is not CUT:
                parts.append(piece)
        return "".join(parts)

    async def ask_json(self, messages: list[dict], schema: dict, read: Callable[[dict], T], **label) -> T:
        """Ask for JSON and read it strictly. A bad answer gets one chance to be repaired."""
        answer = await self.ask(messages, schema, **label)
        try:
            return read(first_object(answer))
        except ValueError as problem:
            repair = [
                *messages,
                {"role": "assistant", "content": answer},
                {"role": "user", "content": fill("repair", problem=str(problem))},
            ]
        answer = await self.ask(repair, schema, **label)
        try:
            return read(first_object(answer))
        except ValueError as problem:
            raise LLMError("not_json", str(problem)) from problem

    # ── one request ──────────────────────────────────────────────────────────

    async def _once(self, messages: list[dict], schema: dict | None) -> AsyncIterator:
        while True:
            body: dict = {"model": self.model, "messages": messages, "stream": True}
            kind = self._formats[0] if schema else None
            if kind == "json_schema":
                shape = {"name": "answer", "strict": True, "schema": schema}
                body["response_format"] = {"type": kind, "json_schema": shape}
            elif kind:
                body["response_format"] = {"type": kind}
            try:
                async with self._http.stream("POST", "chat/completions", json=body) as answer:
                    if answer.status_code in (400, 404, 415, 422, 501) and kind:
                        await answer.aread()
                        if self._formats[0] == kind:
                            self._formats.pop(0)
                        continue
                    if answer.status_code >= 400:
                        after = answer.headers.get("retry-after", "")
                        raise self._refusal(answer.status_code, await answer.aread(), after)
                    async for piece in self._read(answer):
                        yield piece
                return
            except httpx.HTTPError as error:
                raise self._broken(error) from error

    async def _read(self, answer: httpx.Response) -> AsyncIterator:
        spoke, finish = False, None
        whole = "json" in answer.headers.get("content-type", "")  # it ignored stream: true
        async for packet in _whole(answer) if whole else _packets(answer):
            if packet.get("done"):
                finish = finish or "stop"
            if packet.get("error"):
                raise LLMError("server", self._hide(_message(packet["error"])), again=True)
            for choice in objects(packet.get("choices")):
                piece = _content(choice.get("delta") or choice.get("message"))
                if piece:
                    spoke = True
                    yield piece
                finish = choice.get("finish_reason") or finish
        if finish is None:
            raise LLMError("cut", "the answer broke off", again=True)
        if finish == "content_filter":
            raise LLMError("filtered", "the endpoint filtered the answer", again=True)
        if not spoke:
            raise LLMError("empty", "the model returned no text", again=True)
        if finish == "length":
            yield CUT

    # ── errors ───────────────────────────────────────────────────────────────

    def _hide(self, text: str) -> str:
        """Endpoints like to quote the key they were given. Never pass that on."""
        return (text.replace(self._key, "***") if self._key else text)[:400]

    def _refusal(self, status: int, body: bytes, after: str = "") -> LLMError:
        try:
            detail = _message(json.loads(body).get("error"))
        except (ValueError, AttributeError):
            detail = body.decode("utf-8", "replace")
        detail = self._hide(f"HTTP {status} {detail}".strip())
        if status in (401, 403):
            return LLMError("denied", detail)
        if status == 429:
            return LLMError("busy", detail, again=True, wait=min(float(after), 60) if after.isdigit() else 4)
        if status in (408, 409) or status >= 500:
            return LLMError("server", detail, again=True)
        return LLMError("rejected", detail)

    def _broken(self, error: httpx.HTTPError) -> LLMError:
        if isinstance(error, httpx.TimeoutException) and not isinstance(error, httpx.ConnectTimeout):
            return LLMError("timeout", "no answer in time", again=True)
        if isinstance(error, (httpx.ConnectError, httpx.ConnectTimeout, httpx.UnsupportedProtocol)):
            return LLMError("unreachable", self._hide(str(error)), again=True)
        return LLMError("cut", self._hide(str(error)), again=True)


async def _whole(answer: httpx.Response) -> AsyncIterator[dict]:
    """The one packet of an answer that did not come as a stream."""
    try:
        packet = json.loads(await answer.aread())
    except ValueError:
        packet = None
    if not isinstance(packet, dict):
        raise LLMError("server", "the endpoint sent something that is not an answer", again=True)
    yield packet


async def _packets(answer: httpx.Response) -> AsyncIterator[dict]:
    """The JSON packets of a server-sent event stream. Comments and keep-alives are skipped."""
    async for line in answer.aiter_lines():
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            yield {"done": True}
            return
        try:
            packet = json.loads(data)
        except ValueError:
            continue
        if isinstance(packet, dict):
            yield packet


def _content(message: object) -> str:
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, list):
        return "".join(part.get("text") or "" for part in content if isinstance(part, dict))
    return content if isinstance(content, str) else ""


def _message(error: object) -> str:
    return str(error.get("message") or error) if isinstance(error, dict) else str(error or "")
