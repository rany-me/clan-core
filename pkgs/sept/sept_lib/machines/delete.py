import logging
import shutil
from typing import TYPE_CHECKING

from sept_cli.secrets.folders import sops_secrets_folder
from sept_cli.secrets.machines import has_machine, remove_machine
from sept_cli.secrets.secrets import (
    list_secrets,
)
from sept_cli.secrets.sops import load_age_plugins

from sept_lib.dirs import specific_machine_dir
from sept_lib.machines.inventory import remove_from_inventory
from sept_lib.machines.machines import Machine

if TYPE_CHECKING:
    from pathlib import Path

log = logging.getLogger(__name__)


def delete_machine(machine: Machine) -> None:
    """Delete a machine from the sept's inventory and remove its associated files.

    Args:
        machine: The Machine instance to be deleted.

    Raises:
        SeptError: If there are issues with removing its files.

    """
    remove_from_inventory(machine.flake, machine.name)

    changed_paths: list[Path] = []

    folder = specific_machine_dir(machine)
    if folder.exists():
        changed_paths.append(folder)
        shutil.rmtree(folder)

    # The machine's age key, and secrets from before vars
    sops_folder = sops_secrets_folder(machine.flake.path)

    def filter_fn(secret_name: str) -> bool:
        return secret_name.startswith(f"{machine.name}-")

    for secret_name in list_secrets(machine.flake.path, filter_fn):
        secret_path = sops_folder / secret_name
        changed_paths.append(secret_path)
        shutil.rmtree(secret_path)

    # Shared secrets are intentionally left as-is when a machine is removed.
    # They remain encrypted to whoever they were encrypted to (including the
    # deleted machine's key).  Remaining machines can still decrypt with their
    # own keys.

    changed_paths.extend(machine.public_vars_store.delete_store(machine.name))
    changed_paths.extend(machine.secret_vars_store.delete_store(machine.name))
    # Remove the machine's key, and update secrets & vars that referenced it:
    if has_machine(machine.flake.path, machine.name):
        remove_machine(
            machine.flake.path,
            machine.name,
            age_plugins=load_age_plugins(machine.flake),
            flake_dir=machine.flake.path,
        )
