import argparse
import contextlib
import logging
import sys
from types import ModuleType

from sept_lib.custom_logger import setup_logging
from sept_lib.dirs import get_sept_flake_toplevel_or_env
from sept_lib.docs import guides_url
from sept_lib.errors import SeptError
from sept_lib.flake import Flake

from .arg_actions import AppendOptionAction
from .help import HelpFormatter
from .hyperlink import help_hyperlink
from .machines import cli as machines
from .profiler import profile
from .ssh import deploy_info as ssh_cli
from .state import cli as state_cli
from .vars import cli as vars_cli

log = logging.getLogger(__name__)

argcomplete: ModuleType | None = None
with contextlib.suppress(ImportError):
    import argcomplete  # type: ignore[no-redef]


def default_flake() -> str | None:
    val = get_sept_flake_toplevel_or_env()
    if val:
        return str(val)
    return None


def create_flake_from_args(args: argparse.Namespace) -> Flake:
    """Create a Flake object from parsed arguments, including nix_options."""
    flake_path_str = args.flake
    nix_options = getattr(args, "option", [])
    return Flake(flake_path_str, nix_options=nix_options)


def add_common_flags(parser: argparse.ArgumentParser) -> None:
    def argument_exists(parser: argparse.ArgumentParser, arg: str) -> bool:
        """Check if an argparse argument already exists.
        This is needed because the aliases subcommand doesn't *really*
        create an alias - it duplicates the actual parser in the tree
        making duplication inevitable while naively traversing.

        The error that would be thrown by argparse:
        - argparse.ArgumentError
        """
        return any(
            arg in action.option_strings
            for action in parser._actions  # noqa: SLF001
        )

    if not argument_exists(parser, "--debug"):
        parser.add_argument(
            "--debug",
            help="Enable debug logging",
            action="store_true",
            default=False,
        )

    if not argument_exists(parser, "--option"):
        parser.add_argument(
            "--option",
            help="Nix option to set",
            nargs=2,
            metavar=("name", "value"),
            action=AppendOptionAction,
            default=[],
        )

    if not argument_exists(parser, "--flake"):
        parser.add_argument(
            "--flake",
            help="path to the flake where the sept resides in, can be a remote flake or local, can be set through the [SEPT_DIR] environment variable",
            default=default_flake(),
            metavar="PATH",
        )


def register_common_flags(parser: argparse.ArgumentParser) -> None:
    has_subparsers = False
    for action in parser._actions:  # noqa: SLF001
        if isinstance(action, argparse._SubParsersAction):  # noqa: SLF001
            for child_parser in action.choices.values():
                has_subparsers = True
                register_common_flags(child_parser)

    if not has_subparsers:
        add_common_flags(parser)


def create_parser(prog: str | None = None) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=prog,
        usage="%(prog)s [-h] [SUBCOMMAND]",
        description="The sept cli tool",
        epilog=(
            f"""
For more detailed information, visit: {help_hyperlink("docs", guides_url("getting-started/quick-start"))}
        """
        ),
        formatter_class=HelpFormatter,
    )

    subparsers = parser.add_subparsers()

    parser_ssh = subparsers.add_parser(
        "ssh",
        help="Ssh to a remote machine",
        description="Ssh to a remote machine",
        epilog=(
            """
Opens a shell on a machine of your sept.

Examples:

  $ sept ssh berlin

  Will ssh in to the machine called `berlin`, using
  `inventory.machines.berlin.deploy.targetHost`
        """
        ),
        formatter_class=HelpFormatter,
    )
    ssh_cli.register_parser(parser_ssh)

    parser_vars = subparsers.add_parser(
        "vars",
        aliases=["va"],
        help="Manage vars",
        description="Manage vars",
        epilog=(
            f"""
This subcommand provides an interface to `vars` of sept machines.
Vars are values that generators in the NixOS configuration create.
Public vars, such as public keys, can be read by the configuration of any machine.
Secret vars, such as passwords and private keys, are encrypted.

Examples:

    $ sept vars generate
    Will generate vars for all machines.

    $ sept vars generate --generator [GENERATOR] --regenerate
    Will regenerate vars, if they are already generated for a specific generator.
    This is especially useful for resetting certain passwords while leaving the rest
    of the vars for a machine in place.

For more detailed information, visit: {help_hyperlink("secrets", guides_url("guides/vars/age/secrets"))}
        """
        ),
        formatter_class=HelpFormatter,
    )
    vars_cli.register_parser(parser_vars)

    parser_machine = subparsers.add_parser(
        "machines",
        aliases=["m"],
        help="Manage machines and their configuration",
        description="Manage machines and their configuration",
        epilog=(
            """
This subcommand provides an interface to machines managed by Sept.

Examples:

  $ sept machines list
  List all the machines managed by Sept.

  $ sept machines update [MACHINES]
  Will update the specified machines [MACHINES], if [MACHINES] is omitted, the command
  will update every machine that has a target host.

  $ sept machines install [MACHINE] --target-host [TARGET_HOST]
  Will install the specified machine [MACHINE] to the specified [TARGET_HOST].
  If the `--target-host` flag is omitted will try to find host information by
  checking `inventory.machines.[MACHINE].deploy.targetHost`.
        """
        ),
        formatter_class=HelpFormatter,
    )
    machines.register_parser(parser_machine)

    parser_state = subparsers.add_parser(
        "state",
        help="Show what survives a reboot",
        description="Show what survives a reboot",
        epilog=(
            f"""
Machines lose everything on reboot that their configuration does not declare.
This subcommand shows the state of machines and their containers. It only
evaluates the configuration and does not connect to the machines.

Examples:

  $ sept state list [MACHINES]
  Will list the state of the machines, where it is stored and what declares it.

  $ sept state check
  Will fail if a service on any machine has state that is lost on reboot.

For more detailed information, visit: {help_hyperlink("state", guides_url("guides/state"))}
        """
        ),
        formatter_class=HelpFormatter,
    )
    state_cli.register_parser(parser_state)

    register_common_flags(parser)

    if argcomplete:
        argcomplete.autocomplete(parser)

    return parser


# this will be the entrypoint under /bin/sept (see pyproject.toml config)
@profile
def main() -> None:
    parser = create_parser()
    args = parser.parse_args()

    if len(sys.argv) == 1:
        parser.print_help()

    if debug := getattr(args, "debug", False):
        setup_logging(logging.DEBUG)
        log.debug("Debug log activated")
    else:
        setup_logging(logging.INFO)

    if not hasattr(args, "func"):
        return

    # Convert flake path to Flake object with nix_options if flake argument exists
    if hasattr(args, "flake") and args.flake is not None:
        args.flake = create_flake_from_args(args)

    try:
        args.func(args)
    except SeptError as e:
        if debug:
            log.exception("Exited with error")
        else:
            log.error(e)  # noqa: TRY400
        sys.exit(1)
    except KeyboardInterrupt:
        log.warning("Interrupted by user")
        sys.exit(1)


if __name__ == "__main__":
    main()
