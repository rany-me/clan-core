import argparse

from sept_cli.completions import add_dynamic_completer, complete_machines
from sept_cli.secrets.age import load_age_plugins
from sept_cli.secrets.machines import add_machine
from sept_lib.api.directory import get_sept_dir
from sept_lib.cmd import Log, RunOpts, run
from sept_lib.errors import SeptError
from sept_lib.flake import require_flake
from sept_lib.machines.inventory import get_machine
from sept_lib.nix import nix_shell


def parse_public_key(value: str) -> str:
    """Return the key as age takes it, or raise a SeptError if it cannot use it.

    An SSH key may be given as in a `.pub` file or as printed by `ssh-keyscan`.
    """
    key = value.strip()
    words = key.split()
    if "ssh-ed25519" in words[:-1]:
        # Without the host name before it and the comment after it
        start = words.index("ssh-ed25519")
        key = " ".join(words[start : start + 2])
    valid = (
        key.startswith(("age1", "ssh-ed25519 "))
        and run(
            nix_shell(["age"], ["age", "--encrypt", "--recipient", key]),
            RunOpts(input=b"", check=False, log=Log.NONE),
        ).returncode
        == 0
    )
    if not valid:
        msg = f"'{value}' is not an Ed25519 SSH key or an age public key"
        raise SeptError(msg)
    return key


def add_machine_key_command(args: argparse.Namespace) -> None:
    flake = require_flake(args.flake)
    # A key under a mistyped name would go unused, and Sept would generate another
    get_machine(flake, args.machine)
    key = parse_public_key(args.key)
    add_machine(
        get_sept_dir(flake),
        args.machine,
        key,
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
        help="The SSH host key of the machine, or an age public key. Example: ssh-ed25519 AAAA...",
    )
    parser.add_argument(
        "-f",
        "--force",
        help="Replace the existing key of the machine",
        action="store_true",
    )
    parser.set_defaults(func=add_machine_key_command)
