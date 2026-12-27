import argparse

from clan_lib.flake import require_flake


def list_command(args: argparse.Namespace) -> None:
    for name in sorted(require_flake(args.flake).list_machines()):
        print(name)


def register_list_parser(parser: argparse.ArgumentParser) -> None:
    parser.set_defaults(func=list_command)
