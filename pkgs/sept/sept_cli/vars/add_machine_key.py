import argparse

from sept_cli.completions import add_dynamic_completer, complete_machines
from sept_cli.secrets.machines import add_machine
from sept_cli.secrets.sops import load_age_plugins
from sept_lib.api.directory import get_sept_dir
from sept_lib.cmd import RunOpts, run
from sept_lib.errors import SeptError
from sept_lib.flake import require_flake
from sept_lib.machines.inventory import get_machine
from sept_lib.nix import nix_shell


def check_age_public_key(key: str) -> None:
    """Raise a SeptError unless age can encrypt for the key."""
    # age also takes SSH keys, but the machine's sops keys are in age's own format
    valid = (
        key.startswith("age1")
        and run(
            nix_shell(["age"], ["age", "--encrypt", "--recipient", key]),
            RunOpts(input=b"", check=False),
        ).returncode
        == 0
    )
    if not valid:
        msg = f"'{key}' is not an age public key"
        raise SeptError(
            msg,
            description="Use ssh-to-age to convert the SSH host key of the machine.",
        )


def add_machine_key_command(args: argparse.Namespace) -> None:
    flake = require_flake(args.flake)
    # A key under a mistyped name would go unused, and Sept would generate another
    get_machine(flake, args.machine)
    check_age_public_key(args.key)
    add_machine(
        get_sept_dir(flake),
        args.machine,
        args.key,
        args.force,
        age_plugins=load_age_plugins(flake),
        flake_dir=flake.path,
    )


def register_add_machine_key_parser(parser: argparse.ArgumentParser) -> None:
    machine_arg = parser.add_argument(
        "machine",
        help="The machine that has the private key",
    )
    add_dynamic_completer(machine_arg, complete_machines)

    parser.add_argument(
        "key",
        help="The age public key of the machine. Example: age1...",
    )
    parser.add_argument(
        "-f",
        "--force",
        help="Replace the existing key of the machine",
        action="store_true",
    )
    parser.set_defaults(func=add_machine_key_command)
