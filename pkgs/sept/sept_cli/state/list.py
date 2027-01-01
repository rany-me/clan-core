import argparse
import json

from sept_cli.completions import add_dynamic_completer, complete_machines
from sept_cli.output import colored
from sept_lib.colors import AnsiColor
from sept_lib.flake import require_flake
from sept_lib.state import get_state

from .render import LEGEND, render_state


def list_command(args: argparse.Namespace) -> None:
    reports = get_state(require_flake(args.flake), args.machines)
    if args.json:
        print(json.dumps(reports, indent=2))
        return
    if not reports:
        print("No machines found")
        return
    print("\n".join([colored(LEGEND, AnsiColor.CYAN), "", *render_state(reports)]))


def register_list_parser(parser: argparse.ArgumentParser) -> None:
    machines_arg = parser.add_argument(
        "machines",
        nargs="*",
        default=[],
        help="Machines to list the state of. Without any, all machines are listed",
    )
    add_dynamic_completer(machines_arg, complete_machines)
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print JSON, by machine",
    )
    parser.set_defaults(func=list_command)
