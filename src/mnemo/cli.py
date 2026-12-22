"""Command-line entry (design §6)."""

import argparse
import re
import sys

from . import config, hooks, install, state, sync
from .project import ProjectError, resolve, scope_dirs
from .search import GLOBAL_TYPES, format_hits, recall
from .text import language


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)

    if args.command == "serve":
        from .server import build  # the MCP SDK is imported only here, so session-start stays fast

        sync.sync_quietly()
        build(args.agent).run("stdio")
        return 0

    if args.command == "session-start":
        sync.sync_quietly()
        try:  # whatever happens, never block the agent's session from starting
            hook_input = "" if sys.stdin is None or sys.stdin.isatty() else sys.stdin.read()
            if output := hooks.session_start(args.agent, hook_input, config.load()):
                print(output)
        except Exception as e:
            print(f"mnemo session-start: {e}", file=sys.stderr)
        return 0

    if args.command == "sync":
        changed = sync.sync()
        print("\n".join(f"updated {p}" for p in changed) or "Generated sections are up to date.")
        return 0

    if args.command in ("install", "uninstall"):
        return _install(args.command, args.dry_run)

    cfg = config.load()
    try:
        if args.command == "recall":
            dirs = scope_dirs(args.scope, args.project, cfg)
        else:
            project = resolve(args.project, cfg)
    except ProjectError as e:
        print(f"mnemo: {e}", file=sys.stderr)
        return 2

    if args.command == "state":
        fields = {f: getattr(args, f) for f in state.FIELDS}
        if any(v is not None for v in fields.values()):
            print(state.update(project, args.agent, cfg, **{f: v or "" for f, v in fields.items()}), end="")
        else:
            print(state.get(project, cfg))
        return 0

    types = GLOBAL_TYPES if args.scope == "global" else None
    print(format_hits(recall(" ".join(args.query), dirs, types), language(cfg)))
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mnemo", description="Shared memory and handoff for coding agents.")
    commands = parser.add_subparsers(dest="command", required=True)

    serve = commands.add_parser("serve", help="run the MCP server on stdio")
    start = commands.add_parser("session-start", help="print the session-start injection (for hooks)")
    for sub in (serve, start):
        sub.add_argument("--agent", required=True, type=_agent, help="claude, codex, agy, or any other name")

    recall_cmd = commands.add_parser("recall", help="search memories")
    recall_cmd.add_argument("query", nargs="+", help="space-separated keywords")
    recall_cmd.add_argument("--scope", choices=["project", "global", "all"], default="project")

    state_cmd = commands.add_parser("state", help="show the handoff state, or rewrite it when any field is given")
    state_cmd.add_argument("--agent", default="cli", type=_agent, help="who is writing (default: cli)")
    for field in state.FIELDS:
        state_cmd.add_argument(f"--{field.replace('_', '-')}", dest=field, help="fields left out are written empty")

    for sub in (recall_cmd, state_cmd):
        sub.add_argument("--project", default=".", help="project path, or a name under a configured root (default: .); recall uses it only with --scope project")

    commands.add_parser("sync", help="copy ~/.mnemo/global.md into the agents' generated sections now")
    for name, help in [("install", "set up the built-in agents found on PATH"), ("uninstall", "remove what install added")]:
        sub = commands.add_parser(name, help=help)
        sub.add_argument("--dry-run", action="store_true", help="list every change and write nothing")
    return parser


def _install(command: str, dry_run: bool) -> int:
    try:
        steps, notes = install.plan(command)
        if not steps:
            print("Nothing to change: no built-in agent (claude, codex, agy) is on PATH, or all is already done.")
            return 0
        print(("Would make" if dry_run else "Making") + f" these changes ({command}):\n\n{install.show(steps)}\n")
        if not dry_run:
            print(f"Done. Each file was backed up first, to {install.apply(steps, command)}")
        for note in notes:
            print(f"Note: {note}")
        return 0
    except (OSError, ValueError, RuntimeError) as e:
        print(f"mnemo: {e}", file=sys.stderr)
        return 1


def _agent(name: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
        raise argparse.ArgumentTypeError("use letters, digits, '_', '.' or '-'")
    return name


if __name__ == "__main__":
    sys.exit(main())
