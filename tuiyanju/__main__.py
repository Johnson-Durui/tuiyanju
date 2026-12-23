"""python -m tuiyanju "question"   |   serve   |   replay, resume or check a session file"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import threading
import webbrowser
from pathlib import Path

from . import __version__
from .check import leaks, same_again
from .config import LOOPBACK, Settings
from .engine import new_session, play
from .errors import CannotSave, SetupError
from .llm import LLM, connect
from .session import SIZES, Session, load_log, save_log
from .terminal import Terminal, say

GUIDE = """
  python -m tuiyanju "小区要不要禁止外卖骑手进门？"
  python -m tuiyanju "要不要招应届生？" --context "140 人的软件公司……" --save out.json
  python -m tuiyanju serve                                 打开网页版
  python -m tuiyanju replay out.json                       把存下来的一场再放一遍
  python -m tuiyanju resume out.json                       断在半路的，接着往下走
  python -m tuiyanju check  out.json                       拿调用记录把这一场从头核对一遍
"""


def parser(command: str) -> argparse.ArgumentParser:
    made = argparse.ArgumentParser(
        prog=f"tuiyanju {command}".strip(),
        description="推演局：先各自关起门来说，再坐到一张桌上说，散场后再单独问一遍。",
        epilog=GUIDE,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    made.add_argument("--version", action="version", version=__version__)
    if command in ("replay", "resume", "check"):
        made.add_argument("file", type=Path, help="一场推演的记录（.json）")
    if command == "check":
        return made
    if command == "replay":
        made.add_argument("--speed", type=float, default=0, help="每秒多少个字；不写就一次放完")
        return made
    if command == "serve":
        made.add_argument("--host", default="127.0.0.1", help="默认只有这台电脑能打开")
        made.add_argument("--allow-host", action="append", default=[], metavar="NAME",
                          help="允许别人用这个地址访问；监听本机以外的地址时必须写")  # fmt: skip
        made.add_argument("--port", type=int, default=8000)
        made.add_argument("--no-open", action="store_true", help="不要自动打开浏览器")
        made.add_argument("--keep", type=Path, default=Path("sessions"), help="推演记录存在哪个文件夹")
    elif not command:
        made.add_argument("question", help="要放上桌的问题")
        made.add_argument("--context", default="", help="一两句背景")
        made.add_argument("--size", choices=SIZES, default="normal",
                          help="short 4 人 6 句，normal 5 人 9 句，long 6 人 14 句")  # fmt: skip
        made.add_argument("--save", type=Path, metavar="FILE", help="存到哪里，默认 sessions/ 下面")
    made.add_argument("--model", default="", help="模型名，默认读 OPENAI_MODEL")
    made.add_argument("--base-url", default="", help="OpenAI 兼容接口，默认读 OPENAI_BASE_URL")
    made.add_argument("--timeout", type=float, default=0, help="一次调用最多等多少秒没有动静，默认 300")
    return made


async def perform(session: Session, llm: LLM, path: Path) -> bool:
    """Play a session in the terminal and write it down step by step."""
    terminal, last = Terminal(), {}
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
    terminal = Terminal(speed=args.speed)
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

    if args.host not in LOOPBACK and not args.allow_host:
        print(
            f"{args.host} 会让别的电脑也能打开。确定的话，加上 --allow-host <别人访问用的地址>。",
            file=sys.stderr,
        )
        return False
    app = create_app(settings, folder=args.keep, hosts=LOOPBACK | set(args.allow_host))
    address = f"http://{'127.0.0.1' if args.host in ('0.0.0.0', '::') else args.host}:{args.port}/"
    print(f"\n  推演局  {address}\n  Ctrl+C 停下\n", flush=True)
    if not args.no_open:
        threading.Timer(0.8, webbrowser.open, [address]).start()
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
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
    try:
        if command in ("replay", "check"):
            return 0 if asyncio.run({"replay": replay, "check": check}[command](args)) else 1
        settings = Settings.read().using(model=args.model, base_url=args.base_url, timeout=args.timeout)
        if command == "serve":
            return 0 if serve(args, settings) else 2
        return 0 if asyncio.run((resume if command else ask)(args, settings)) else 1
    except SetupError as error:
        print(say("zh", "error." + error.code), *error.choices, sep="\n  ", file=sys.stderr)
    except CannotSave as error:
        print(say("zh", "error.disk", detail=error), file=sys.stderr)
    except (OSError, ValueError) as error:
        print(f"{say('zh', 'error.file')}\n{error}", file=sys.stderr)
    except KeyboardInterrupt:
        return 130
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
