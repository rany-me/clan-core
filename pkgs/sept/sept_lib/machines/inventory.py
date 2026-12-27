"""The machines of a sept, as declared in Nix and in `inventory.json`."""

import json
from pathlib import Path
from typing import Any, NotRequired, TypedDict

from sept_lib.errors import SeptError
from sept_lib.flake import Flake
from sept_lib.git import commit_file
from sept_lib.nix_selectors import inventory_machines


class Deploy(TypedDict):
    targetHost: NotRequired[str | None]
    buildHost: NotRequired[str | None]
    forwardAgent: NotRequired[bool]


class InventoryMachine(TypedDict):
    """Must match modules/sept/inventory.nix."""

    deploy: Deploy
    installedAt: NotRequired[int | None]


def list_machines(flake: Flake) -> dict[str, InventoryMachine]:
    """List the machines of a sept"""
    return flake.select(inventory_machines())


def get_machine(flake: Flake, name: str) -> InventoryMachine:
    """Get a machine by name.

    Raises:
        SeptError: If the sept has no such machine

    """
    machine = list_machines(flake).get(name)
    if machine is None:
        msg = f"Machine {name} does not exist"
        raise SeptError(msg)
    return machine


def _inventory_file(flake: Flake) -> Path:
    return flake.path / "inventory.json"


def _read(flake: Flake) -> dict[str, Any]:
    file = _inventory_file(flake)
    if not file.exists():
        return {}
    try:
        return json.loads(file.read_text())
    except json.JSONDecodeError as e:
        msg = f"Error decoding inventory file: {e}"
        raise SeptError(msg) from e


def _write(flake: Flake, inventory: dict[str, Any], message: str) -> None:
    file = _inventory_file(flake)
    file.write_text(json.dumps(inventory, indent=2))
    commit_file(file, flake.path, commit_message=f"{file.name}: {message}")
    flake.invalidate_cache()


def set_installed_at(flake: Flake, name: str, timestamp: int) -> None:
    inventory = _read(flake)
    machine = inventory.setdefault("machines", {}).setdefault(name, {})
    machine["installedAt"] = timestamp
    _write(flake, inventory, f"update install time of {name}")


def remove_from_inventory(flake: Flake, name: str) -> None:
    """Remove what `inventory.json` says about a machine, if anything."""
    inventory = _read(flake)
    if inventory.get("machines", {}).pop(name, None) is not None:
        _write(flake, inventory, f"remove {name}")
