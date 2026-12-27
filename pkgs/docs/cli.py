"""Write the help of every sept command to Markdown, one file per top-level command."""

import argparse
import re
import sys
from collections.abc import Iterator
from pathlib import Path

from sept_cli.cli import create_parser

# Terminal hyperlinks, which show their URL as text
HYPERLINK_ESCAPE = re.compile(r"\x1b]8;;.*?\x1b\\")


def subcommands(
    parser: argparse.ArgumentParser,
) -> Iterator[tuple[str, argparse.ArgumentParser]]:
    for action in parser._actions:  # noqa: SLF001
        if isinstance(action, argparse._SubParsersAction):  # noqa: SLF001
            seen = set()
            for name, subparser in action.choices.items():
                # Aliases follow the name they stand for and share its parser
                if id(subparser) not in seen:
                    seen.add(id(subparser))
                    yield name, subparser


def render(title: str, parser: argparse.ArgumentParser, level: int = 1) -> str:
    help_text = HYPERLINK_ESCAPE.sub("", parser.format_help()).strip()
    text = f"{'#' * level} {title}\n\n```text\n{help_text}\n```\n"
    for name, subparser in subcommands(parser):
        text += "\n" + render(f"{title} {name}", subparser, level + 1)
    return text


def main() -> None:
    out = Path(sys.argv[1])
    out.mkdir()
    for name, parser in subcommands(create_parser(prog="sept")):
        (out / f"{name}.md").write_text(render(f"sept {name}", parser))


if __name__ == "__main__":
    main()
