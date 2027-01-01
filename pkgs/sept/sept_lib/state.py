"""The state of machines, as their configuration declares it."""

from typing import Literal, TypedDict

from sept_lib.flake import Flake
from sept_lib.machines.inventory import list_machines
from sept_lib.machines.suggestions import validate_machine_names
from sept_lib.nix import current_system
from sept_lib.nix_selectors import state_report


class StateEntry(TypedDict):
    """Must match nixosModules/sept/state.nix."""

    container: str | None
    """The container that `path` is in, None for the machine itself"""
    path: str
    type: Literal["directory", "file"]
    source: str | None
    """Where the machine stores it, None if it is not stored"""
    status: Literal["kept", "volatile", "undeclared"]
    by: str
    """The option that declares it, or the unit that uses it if none does"""


class StateReport(TypedDict):
    impermanent: bool
    entries: list[StateEntry]


def get_state(flake: Flake, machines: list[str]) -> dict[str, StateReport]:
    """Get the state of the given machines, or of all if none are given.

    Raises:
        SeptError: If the sept has no such machine

    """
    names = validate_machine_names(machines, flake) or sorted(list_machines(flake))
    if not names:
        return {}
    # One evaluation for all machines
    reports = flake.select(state_report(current_system(), names))
    return {name: reports[name] for name in names}


def undeclared(reports: dict[str, StateReport]) -> dict[str, StateReport]:
    """Only what is lost on reboot without a decision, and the machines with any."""
    found: dict[str, StateReport] = {}
    for name, report in reports.items():
        entries = [e for e in report["entries"] if e["status"] == "undeclared"]
        if entries:
            found[name] = {"impermanent": report["impermanent"], "entries": entries}
    return found
