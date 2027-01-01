"""Trees and colors for what commands print to stdout."""

import os
import sys

from sept_lib.colors import AnsiColor, color

# https://no-color.org
DISABLE_COLOR = not sys.stdout.isatty() or os.environ.get("NO_COLOR", "") != ""


def colored(text: str, fg: AnsiColor) -> str:
    if DISABLE_COLOR:
        return text
    return color(text, fg=fg)


def tree_branch(is_last: bool) -> tuple[str, str]:
    """Return the branch symbol of an entry and the prefix for its children."""
    if is_last:
        return "└── ", "    "
    return "├── ", "│   "
