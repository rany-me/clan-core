from pathlib import Path

from clan_lib.errors import ClanError
from clan_lib.flake.flake import Flake
from clan_lib.nix_selectors import inventory_relative_directory


def get_clan_directory_relative(flake: Flake) -> str:
    """Get the clan directory path relative to the flake root
    from the clan.directory configuration setting.

    Args:
        flake: The clan flake to get the relative directory from

    Returns:
        The relative directory path (e.g., ".", "direct-config", "subdir/config")

    Raises:
        ClanError: If the flake evaluation fails or directories cannot be found

    """
    # Get the relative directory path directly from the inventory
    relative_directory = flake.select(inventory_relative_directory())

    if not isinstance(relative_directory, str):
        msg = "Relative directory should be a string"
        raise ClanError(msg)
    return relative_directory


def get_clan_dir(flake: Flake) -> Path:
    """Get the effective clan directory, respecting the clan.directory configuration.

    Args:
        flake: The clan flake
    Returns:
        Path to the effective clan directory

    """
    relative_clan_dir = get_clan_directory_relative(flake)
    return flake.path / relative_clan_dir if relative_clan_dir else flake.path
