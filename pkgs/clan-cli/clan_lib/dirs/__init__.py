import logging
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from clan_lib.errors import ClanError
from clan_lib.nix_selectors import inventory_relative_directory

if TYPE_CHECKING:
    from clan_lib.flake import Flake

log = logging.getLogger(__name__)


class MachineSpecProtocol(Protocol):
    @property
    def flake(self) -> "Flake": ...

    @property
    def name(self) -> str: ...


def get_clan_flake_toplevel_or_env() -> Path | None:
    if clan_dir := os.environ.get("CLAN_DIR"):
        return Path(clan_dir)
    return get_clan_flake_toplevel()


def get_clan_flake_toplevel() -> Path | None:
    try:
        return find_toplevel([".clan-flake", ".git", ".hg", ".svn", "flake.nix"])
    except OSError:
        # We might run clan from a directory that is not readable.
        return None


def find_toplevel(top_level_files: list[str]) -> Path | None:
    """Returns the path to the toplevel of the clan flake"""
    for project_file in top_level_files:
        initial_path = Path.cwd()
        path = Path(initial_path)
        while path.parent != path:
            if (path / project_file).exists():
                return path
            path = path.parent
    return None


def user_config_dir() -> Path:
    if sys.platform == "win32":
        return Path(os.getenv("APPDATA", Path("~\\AppData\\Roaming\\").expanduser()))
    xdg_config = os.getenv("XDG_CONFIG_HOME")
    if xdg_config:
        return Path(xdg_config)
    if sys.platform == "darwin":
        return Path("~/Library/Application Support/").expanduser()
    return Path("~/.config").expanduser()


def user_cache_dir() -> Path:
    if sys.platform == "win32":
        return Path(
            Path(os.getenv("LOCALAPPDATA", Path("~\\AppData\\Local\\").expanduser())),
        )
    xdg_cache = os.getenv("XDG_CACHE_HOME")
    if xdg_cache:
        return Path(xdg_cache)
    if sys.platform == "darwin":
        return Path("~/Library/Caches/").expanduser()
    return Path("~/.cache").expanduser()


def clan_tmp_dir() -> Path:
    """Returns the temporary runtime directory for clan.

    Uses per-user runtime directories that are cleaned on reboot/logout:
    - Linux: $XDG_RUNTIME_DIR/clan-cache (typically /run/user/$UID/clan-cache)
    - macOS: $TMPDIR/clan-cache-$UID (typically /var/folders/.../clan-cache-$UID)
    - Windows: %TEMP%/clan-cache-%USERNAME%

    Falls back to user-specific directory in system temp if XDG_RUNTIME_DIR is unavailable.
    The directory is ephemeral and cleared on logout/reboot.
    """
    # On Linux systems with XDG support, use XDG_RUNTIME_DIR
    if sys.platform == "linux" and (runtime_dir := os.getenv("XDG_RUNTIME_DIR")):
        temp_dir = Path(runtime_dir) / "clan-cache"
    else:
        # Fallback: use user cache dir to avoid symlink attacks in world-writable /tmp
        temp_dir = user_cache_dir() / "clan" / "tmp"

    temp_dir.mkdir(parents=True, exist_ok=True)
    return temp_dir


def user_nixos_anywhere_dir() -> Path:
    p = user_config_dir() / "clan" / "nixos-anywhere"
    p.mkdir(parents=True, exist_ok=True)
    return p


def machines_dir(flake: "Flake") -> Path:
    # Determine the base path
    if flake.is_local:
        base_path = flake.path
    else:
        store_path = flake.store_path
        if store_path is None:
            msg = "Invalid flake object. Doesn't have a store path"
            raise ClanError(msg)
        base_path = Path(store_path)

    # Get the clan directory configuration from Nix
    # This is computed in Nix where store paths are consistent
    # Returns "" if no custom directory is set
    clan_dir = flake.select(inventory_relative_directory())

    return base_path / clan_dir / "machines"


def specific_machine_dir(machine: "MachineSpecProtocol") -> Path:
    return machines_dir(machine.flake) / machine.name


def module_root() -> Path:
    return Path(__file__).parent.parent


def runtime_deps_flake() -> Path:
    """Returns the path to the bundled runtime deps flake."""
    return (module_root() / "runtime-deps").resolve()


def nixpkgs_source() -> Path:
    """Returns the path to the nixpkgs source tree."""
    return (runtime_deps_flake() / "nixpkgs").resolve()


def select_source() -> Path:
    """Returns the path to the nix-select source."""
    return (runtime_deps_flake() / "nix-select").resolve()
