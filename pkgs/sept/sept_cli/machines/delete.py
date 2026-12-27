import argparse
import logging

from sept_lib.machines.delete import delete_machine
from sept_lib.machines.machines import Machine
from sept_lib.machines.suggestions import validate_machine_names

from sept_cli.completions import add_dynamic_completer, complete_machines

log = logging.getLogger(__name__)


def delete_command(args: argparse.Namespace) -> None:
    validate_machine_names([args.name], args.flake)
    delete_machine(Machine(flake=args.flake, name=args.name))


def register_delete_parser(parser: argparse.ArgumentParser) -> None:
    machines_parser = parser.add_argument("name", type=str)
    add_dynamic_completer(machines_parser, complete_machines)

    parser.set_defaults(func=delete_command)
