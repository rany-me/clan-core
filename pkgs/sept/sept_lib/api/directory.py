from pathlib import Path

from sept_lib.errors import SeptError
from sept_lib.flake.flake import Flake
from sept_lib.nix_selectors import inventory_relative_directory


def get_sept_directory_relative(flake: Flake) -> str:
    """Get the sept directory path relative to the flake root
    from the sept.directory configuration setting.

    Args:
        flake: The sept flake to get the relative directory from

    Returns:
        The relative directory path (e.g., ".", "direct-config", "subdir/config")

    Raises:
        SeptError: If the flake evaluation fails or directories cannot be found

    """
    # Get the relative directory path directly from the inventory
    relative_directory = flake.select(inventory_relative_directory())

    if not isinstance(relative_directory, str):
        msg = "Relative directory should be a string"
        raise SeptError(msg)
    return relative_directory


def get_sept_dir(flake: Flake) -> Path:
    """Get the effective sept directory, respecting the sept.directory configuration.

    Args:
        flake: The sept flake
    Returns:
        Path to the effective sept directory

    """
    relative_sept_dir = get_sept_directory_relative(flake)
    return flake.path / relative_sept_dir if relative_sept_dir else flake.path
