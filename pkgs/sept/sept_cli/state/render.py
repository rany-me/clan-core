from sept_cli.output import colored, tree_branch
from sept_lib.colors import AnsiColor
from sept_lib.state import StateEntry, StateReport

STYLES = {
    "kept": ("●", AnsiColor.GREEN),
    "volatile": ("○", AnsiColor.YELLOW),
    "undeclared": ("✗", AnsiColor.RED),
}

LEGEND = "● kept  ○ lost on reboot, as declared  ✗ lost on reboot, undeclared"

# Space between 2 columns.
GAP = "  "


def _by_location(entries: list[StateEntry]) -> list[tuple[str, list[StateEntry]]]:
    """Group entries into the machine itself, which comes first, and its containers."""
    locations: dict[str | None, list[StateEntry]] = {}
    for entry in entries:
        locations.setdefault(entry["container"], []).append(entry)
    ordered = sorted(locations.items(), key=lambda item: (item[0] is not None, item[0]))
    return [
        (
            "machine" if container is None else f"container {container}",
            sorted(found, key=lambda entry: entry["path"]),
        )
        for container, found in ordered
    ]


def _source(entry: StateEntry) -> str:
    return entry["source"] or "-"


def render_state(reports: dict[str, StateReport]) -> list[str]:
    """Render state as a tree of machines and containers, with aligned columns."""
    entries = [entry for report in reports.values() for entry in report["entries"]]
    path_width = max((len(entry["path"]) for entry in entries), default=0)
    source_width = max((len(_source(entry)) for entry in entries), default=0)

    lines: list[str] = []
    for name, report in reports.items():
        note = "" if report["impermanent"] else " (persistent root)"
        lines.append(colored(name, AnsiColor.GREEN) + note)
        locations = _by_location(report["entries"])
        for i, (location, found) in enumerate(locations):
            branch, prefix = tree_branch(i == len(locations) - 1)
            lines.append(f"{branch}{colored(location, AnsiColor.BLUE)}")
            for j, entry in enumerate(found):
                leaf, _ = tree_branch(j == len(found) - 1)
                glyph, fg = STYLES[entry["status"]]
                lines.append(
                    f"{prefix}{leaf}{colored(glyph, fg)} "
                    f"{entry['path']:<{path_width}}{GAP}"
                    f"{_source(entry):<{source_width}}{GAP}"
                    f"{entry['by']}"
                )
    return lines
