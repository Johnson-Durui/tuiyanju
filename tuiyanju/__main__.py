"""python -m tuiyanju "question"   |   serve   |   replay, resume or check a session file"""

from __future__ import annotations

import argparse
import asyncio
import os
import socket
import sys
import threading
import webbrowser
from contextlib import suppress
from pathlib import Path

from . import __version__
from .check import leaks, same_again
from .config import LOOPBACK, Settings
from .engine import new_session, play
from .errors import CannotSave, SetupError
from .llm import LLM, connect
from .session import SIZES, Session, load_log, save_log
from .terminal import Terminal, say, system_lang
from .text import guess_lang


def parser(command: str) -> argparse.ArgumentParser:
    def tell(key: str) -> str:
        return say(system_lang(), f"cli.{key}")

    made = argparse.ArgumentParser(
        prog=f"tuiyanju {command}".strip(),
        description=tell("about"),
        epilog=tell("guide"),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    made.add_argument("--version", action="version", version=__version__)
    if command in ("replay", "resume", "check"):
        made.add_argument("file", type=Path, help=tell("file"))
    if command == "check":
        return made
    if command == "replay":
        made.add_argument("--speed", type=float, default=0, help=tell("speed"))
        return made
    if command == "serve":
        made.add_argument("--host", default="127.0.0.1", help=tell("host"))
        made.add_argument("--allow-host", action="append", default=[], metavar="NAME", help=tell("allow"))
        made.add_argument("--port", type=int, default=8000)
        made.add_argument("--no-open", action="store_true", help=tell("no_open"))
        made.add_argument("--keep", type=Path, default=Path("sessions"), help=tell("keep"))
    elif not command:
        made.add_argument("question", help=tell("question"))
        made.add_argument("--context", default="", help=tell("context"))
        made.add_argument("--size", choices=SIZES, default="normal", help=tell("size"))
        made.add_argument("--save", type=Path, metavar="FILE", help=tell("save"))
    made.add_argument("--model", default="", help=tell("model"))
    made.add_argument("--base-url", default="", help=tell("base_url"))
    made.add_argument("--timeout", type=float, default=0, help=tell("timeout"))
    return made


async def perform(session: Session, llm: LLM, path: Path) -> bool:
    """Play a session in the terminal and write it down step by step."""
    terminal, last = Terminal(lang=session.lang), {}
    try:
        async for last in play(session, llm):
            terminal.show(last)
            if session.people and not last["type"].endswith((".start", ".delta")):
                save_log(session.save(path), llm.log)
    finally:
        await llm.close()
        if session.people:
            save_log(session.save(path), llm.log)
            terminal.line()
            terminal.line(str(path), "2")
            if not session.finished:
                terminal.line(say(session.lang, "about.resume", file=path), "2")
    return last.get("type") == "finished"


async def ask(args: argparse.Namespace, settings: Settings) -> bool:
    llm = await connect(settings)
    session = new_session(args.question, args.context, args.size, id=args.save.stem if args.save else "")
    size = SIZES[args.size]
    about = say(session.lang, "about.run", people=size.people, turns=size.turns, calls=size.calls)
    print(f"\n  {about} · {llm.model}")
    return await perform(session, llm, args.save or Path("sessions") / f"{session.id}.json")


async def resume(args: argparse.Namespace, settings: Settings) -> bool:
    session = Session.load(args.file)
    llm = await connect(settings)
    llm.log.extend(load_log(args.file))
    return await perform(session, llm, args.file)


async def replay(args: argparse.Namespace) -> bool:
    session, last = Session.load(args.file), {}
    terminal = Terminal(lang=session.lang, speed=args.speed)
    async for last in play(session):
        terminal.show(last)
    return last["type"] == "finished"


async def check(args: argparse.Namespace) -> bool:
    session, calls = Session.load(args.file), load_log(args.file)
    lang = session.lang
    if not calls:
        print("  " + say(lang, "check.translated" if session.translated_from else "check.nothing"))
        return False
    leaked, trouble = leaks(session, calls), ""
    good, bad = "✓", "✗"
    if session.finished:
        trouble = await same_again(session, calls)
        print(f"  {bad if trouble else good} {say(lang, 'check.same', n=len(calls))}")
    else:
        print(f"  {bad} {say(lang, 'check.unfinished', file=args.file)}")
    if trouble:
        print(f"    {trouble}")
    print(f"  {bad if leaked else good} {say(lang, 'check.alone')}")
    for leak in leaked:
        me, other = session.person(leak["by"]).name, session.person(leak["of"]).name
        print(f"    {leak['act']} {me} ← {other}: {leak['words']}")
    return session.finished and not (trouble or leaked)


def serve(args: argparse.Namespace, settings: Settings) -> bool:
    import uvicorn

    from .server import create_app

    lang = system_lang()
    if args.host not in LOOPBACK and not args.allow_host:
        print(say(lang, "cli.network", host=args.host), file=sys.stderr)
        return False
    try:
        family = socket.AF_INET6 if ":" in args.host else socket.AF_INET
        door = socket.create_server((args.host, args.port), family=family)
    except (OSError, OverflowError):  # first the port, then the browser: it must not open a stranger's page
        print(say(lang, "cli.port", port=args.port, other=args.port + 1), file=sys.stderr)
        return False
    app = create_app(settings, folder=args.keep, hosts=LOOPBACK | set(args.allow_host))
    address = f"http://{'127.0.0.1' if args.host in ('0.0.0.0', '::') else args.host}:{args.port}/"
    print(f"\n  {say(lang, 'brand')}  {address}\n  {say(lang, 'cli.stop')}\n", flush=True)
    if not args.no_open:
        threading.Timer(0.3, webbrowser.open, [address]).start()
    with door, suppress(KeyboardInterrupt):
        uvicorn.Server(uvicorn.Config(app, log_level="warning")).run(sockets=[door])
    return True


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    if os.name == "nt":
        os.system("")  # switches colours on in the classic Windows console

    command = argv[0] if argv and argv[0] in ("serve", "replay", "resume", "check") else ""
    args = parser(command).parse_args(argv[1:] if command else argv or ["--help"])
    lang = (
        system_lang()
        if command or guess_lang(args.question) not in ("zh", "en")
        else guess_lang(args.question)
    )
    try:
        if command in ("replay", "check"):
            return 0 if asyncio.run({"replay": replay, "check": check}[command](args)) else 1
        settings = Settings.read().using(model=args.model, base_url=args.base_url, timeout=args.timeout)
        if command == "serve":
            return 0 if serve(args, settings) else 2
        return 0 if asyncio.run((resume if command else ask)(args, settings)) else 1
    except SetupError as error:
        print(say(lang, "error." + error.code), *error.choices, sep="\n  ", file=sys.stderr)
    except CannotSave as error:
        print(say(lang, "error.disk", detail=error), file=sys.stderr)
    except (OSError, ValueError) as error:
        print(f"{say(lang, 'error.file')}\n{error}", file=sys.stderr)
    except KeyboardInterrupt:
        return 130
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
