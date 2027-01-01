import argparse
import logging

from sept_cli.completions import add_dynamic_completer, complete_machines
from sept_lib.flake import require_flake
from sept_lib.state import get_state, undeclared

from .render import render_state

log = logging.getLogger(__name__)


def check_command(args: argparse.Namespace) -> None:
    lost = undeclared(get_state(require_flake(args.flake), args.machines))
    if not lost:
        log.info("All known state is declared")
        return
    print("\n".join(render_state(lost)))
    log.error(
        "This state is lost on reboot. Add each path to `directories` in sept.state to "
        "keep it, or to `volatile` to accept the loss. A mount must come from a file "
        "system on disk."
    )
    raise SystemExit(1)


def register_check_parser(parser: argparse.ArgumentParser) -> None:
    machines_arg = parser.add_argument(
        "machines",
        nargs="*",
        default=[],
        help="Machines to check. Without any, all machines are checked",
    )
    add_dynamic_completer(machines_arg, complete_machines)
    parser.set_defaults(func=check_command)
