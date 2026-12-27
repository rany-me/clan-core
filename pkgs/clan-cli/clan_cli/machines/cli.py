# !/usr/bin/env python3
import argparse

from clan_lib.docs import guides_url

from clan_cli.help import HelpFormatter

from .build import register_build_parser
from .delete import register_delete_parser
from .generations import register_generations_parser
from .hardware import register_init_hardware_config, register_update_hardware_config
from .install import register_install_parser
from .list import register_list_parser
from .update import register_update_parser


# takes a (sub)parser and configures it
def register_parser(parser: argparse.ArgumentParser) -> None:
    subparser = parser.add_subparsers(
        title="command",
        description="the command to run",
        help="the command to run",
        required=True,
        # Explicit subcommands (ignore b, u shortcuts)
        metavar="{build,update,delete,list,init-hardware-config,update-hardware-config,install,generations}",
    )

    build_parser = subparser.add_parser(
        "build",
        aliases=["b"],
        help="Build machine configurations",
        epilog=(
            """
This subcommand provides an interface to build machines managed by Clan.

Examples:

  $ clan machines build
  Will build all machines in the flake.

  $ clan machines build machine1 machine2
  Will build only the specified machines.
        """
        ),
        formatter_class=HelpFormatter,
    )
    register_build_parser(build_parser)

    update_parser = subparser.add_parser(
        "update",
        aliases=["u"],
        help="Update one or more machines",
        epilog=(
            """
This subcommand provides an interface to update machines managed by Clan.

Examples:

  $ clan machines update [MACHINES]
  Will update the specified machines [MACHINES], if [MACHINES] is omitted, the command
  will update every machine that has a target host.
        """
        ),
        formatter_class=HelpFormatter,
    )
    register_update_parser(update_parser)

    delete_parser = subparser.add_parser("delete", help="Delete a machine")
    register_delete_parser(delete_parser)

    list_parser = subparser.add_parser(
        "list",
        help="List machines",
        epilog=(
            """
This subcommand lists all machines managed by this clan.

Examples:

  $ clan machines list
  Lists the names of all machines.
        """
        ),
        formatter_class=HelpFormatter,
    )
    register_list_parser(list_parser)

    init_hardware_config_parser = subparser.add_parser(
        "init-hardware-config",
        help="Generate hardware specifics for a machine",
        description="""

This command will use kexec to boot the target into a minimal NixOS environment to gather the hardware information.
If you want to manually ssh into the target after this command use `ssh root@<ip> -i ~/.config/clan/nixos-anywhere/keys/id_ed25519`


The target must be a Linux based system reachable via SSH.


        """,
        epilog=(
            """
Examples:

  $ clan machines init-hardware-config [MACHINE] --target-host `root@<ip>`
  Will generate the facter.json hardware report for `[TARGET_HOST]` and place the result in facter.json for the given machine `[MACHINE]`.
"""
        ),
        formatter_class=HelpFormatter,
    )
    register_init_hardware_config(init_hardware_config_parser)

    update_hardware_config_parser = subparser.add_parser(
        "update-hardware-config",
        help="Generate hardware specifics for a machine",
        description="""
Generates hardware specifics for a machine.
Such as the host platform, available kernel modules, etc.
The target must be a Linux based system reachable via SSH.
        """,
        formatter_class=HelpFormatter,
        epilog=(
            """
Examples:

  $ clan machines update-hardware-config [MACHINE] --target-host root@`<ip>`
  Will generate a hardware report for `[TARGET_HOST]` and place it in
  the subdirectory for the given machine `[MACHINE]`.
        """
        ),
    )
    register_update_hardware_config(update_hardware_config_parser)

    install_parser = subparser.add_parser(
        "install",
        help="Install a machine",
        description="""
Install a configured machine over the network.
The target must be a Linux based system reachable via SSH.
Installing a machine means overwriting the target's disk.
        """,
        epilog=(
            f"""
This subcommand provides an interface to install machines managed by Clan.

Examples:

  $ clan machines install [MACHINE] --target-host [TARGET_HOST]
  Will install the specified machine [MACHINE] to the specified [TARGET_HOST].
  If the `--target-host` flag is omitted will try to find host information by
  checking `inventory.machines.[MACHINE].deploy.targetHost`.

Further references:

- {guides_url("getting-started/quick-start")}
        """
        ),
        formatter_class=HelpFormatter,
    )
    register_install_parser(install_parser)

    generations_parser = subparser.add_parser(
        "generations",
        help="list generations of machines",
        description="list generations of machines",
        epilog=(
            """
  List NixOS generations of the machine.
  The generations are the different versions of the machine that are installed on the target host.
  Examples:
  $ clan machines generations [MACHINE]
            """
        ),
        formatter_class=HelpFormatter,
    )
    register_generations_parser(generations_parser)
