"""Command-line entry (design §6)."""

import argparse
import sys

from . import config
from .project import ProjectError, resolve, scope_dirs
from .search import GLOBAL_TYPES, recall


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mnemo", description="Shared memory and handoff for coding agents.")
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("recall", help="search memories")
    p.add_argument("query", nargs="+", help="space-separated keywords")
    p.add_argument("--project", default=".", help="project path, or a name under a configured root (default: .)")
    p.add_argument("--scope", choices=["project", "global", "all"], default="project")
    args = parser.parse_args(argv)

    cfg = config.load()
    try:
        project = resolve(args.project, cfg)
    except ProjectError as e:
        print(f"mnemo: {e}", file=sys.stderr)
        return 2
    types = GLOBAL_TYPES if args.scope == "global" else None
    hits = recall(" ".join(args.query), scope_dirs(args.scope, project, cfg), types)
    for s, entry in hits:
        print(f"{s:>3}  {entry.name}  [{entry.type or '-'}]  {entry.description}\n     {entry.path}")
    if not hits:
        print("no matches", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
