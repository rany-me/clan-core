import argparse
import logging
from typing import get_args

from clan_lib.machines.machines import Machine
from clan_lib.ssh.remote import HostKeyCheck

from clan_cli.completions import (
    add_dynamic_completer,
    complete_machines,
)

log = logging.getLogger(__name__)


def ssh_command(args: argparse.Namespace) -> None:
    remote = Machine(args.machine, args.flake).target_host()

    # Convert ssh_option list to dictionary
    ssh_options = dict(args.ssh_option) if args.ssh_option else {}

    remote = remote.override(
        host_key_check=args.host_key_check,
        ssh_options=ssh_options,
    )
    if args.remote_command:
        remote.interactive_ssh(args.remote_command)
    else:
        remote.interactive_ssh()


def register_parser(parser: argparse.ArgumentParser) -> None:
    machine_parser = parser.add_argument(
        "machine",
        type=str,
        metavar="MACHINE",
        help="Machine to ssh into (uses deploy.targetHost from the inventory).",
    )
    add_dynamic_completer(machine_parser, complete_machines)

    parser.add_argument(
        "--host-key-check",
        choices=list(get_args(HostKeyCheck)),
        default="tofu",
        help="Host key (.ssh/known_hosts) check mode.",
    )

    parser.add_argument(
        "--ssh-option",
        help="SSH option to set (can be specified multiple times)",
        nargs=2,
        metavar=("name", "value"),
        action="append",
        default=[],
    )

    parser.add_argument(
        "-c",
        "--remote-command",
        type=str,
        metavar="COMMAND",
        nargs=argparse.REMAINDER,
        help="Command to execute on the remote host, needs to be the LAST argument as it takes all remaining arguments.",
    )

    parser.set_defaults(func=ssh_command)
