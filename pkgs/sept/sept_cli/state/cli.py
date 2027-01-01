import argparse

from sept_cli.help import HelpFormatter

from .check import register_check_parser
from .list import register_list_parser


def register_parser(parser: argparse.ArgumentParser) -> None:
    subparser = parser.add_subparsers(
        title="command",
        description="The command to run",
        help="The command to run",
        required=True,
    )

    list_parser = subparser.add_parser(
        "list",
        help="List the state of machines and their containers",
        epilog=(
            """
The columns are the path, where the machine stores it, and what declares it. For
undeclared state, the last column is the unit that uses it.

Examples:

  $ sept state list
  Will list the state of all machines.

  $ sept state list [MACHINE] --json
  Will print the state of the machine as JSON.
        """
        ),
        formatter_class=HelpFormatter,
    )
    register_list_parser(list_parser)

    check_parser = subparser.add_parser(
        "check",
        help="Fail if undeclared state is lost on reboot",
        epilog=(
            """
Prints the state that is lost on reboot without being declared as volatile, and
exits with status 1 if there is any. Services that keep state outside of their
systemd StateDirectory are not noticed.

Examples:

  $ sept state check
  Will check all machines.

  $ sept state check [MACHINE]
  Will check the specified machine.
        """
        ),
        formatter_class=HelpFormatter,
    )
    register_check_parser(check_parser)
