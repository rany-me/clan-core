import argparse

from clan_cli.completions import add_dynamic_completer, complete_machines
from clan_cli.secrets.machines import add_machine
from clan_cli.secrets.sops import load_age_plugins
from clan_lib.api.directory import get_clan_dir
from clan_lib.cmd import RunOpts, run
from clan_lib.errors import ClanError
from clan_lib.flake import require_flake
from clan_lib.machines.inventory import get_machine
from clan_lib.nix import nix_shell


def check_age_public_key(key: str) -> None:
    """Raise a ClanError unless age can encrypt for the key."""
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
        raise ClanError(
            msg,
            description="Use ssh-to-age to convert the SSH host key of the machine.",
        )


def add_machine_key_command(args: argparse.Namespace) -> None:
    flake = require_flake(args.flake)
    # A key under a mistyped name would go unused, and Clan would generate another
    get_machine(flake, args.machine)
    check_age_public_key(args.key)
    add_machine(
        get_clan_dir(flake),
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
