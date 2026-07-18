"""Command-line entry point for AgentForge."""

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

from agentforge import __version__
from agentforge.observability import read_jsonl_traces


def main(argv: Sequence[str] | None = None) -> int:
    """Run the AgentForge command-line interface."""
    parser = argparse.ArgumentParser(prog="agentforge")
    parser.add_argument("--version", action="version", version=__version__)
    subparsers = parser.add_subparsers(dest="command")
    trace_parser = subparsers.add_parser("trace", help="Inspect persisted runtime traces.")
    trace_subparsers = trace_parser.add_subparsers(dest="trace_command", required=True)
    show_parser = trace_subparsers.add_parser("show", help="Print JSONL trace events.")
    show_parser.add_argument("path", type=Path, help="Path to a JSONL trace file.")
    show_parser.add_argument("--run-id", help="Only show events for one agent run.")

    args = parser.parse_args(argv)
    if args.command != "trace" or args.trace_command != "show":
        parser.print_help()
        return 0

    try:
        events = read_jsonl_traces(args.path, run_id=args.run_id)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(events, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
