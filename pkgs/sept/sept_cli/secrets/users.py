import logging
from collections.abc import Iterable
from pathlib import Path

from sept_lib.git import commit_files

from . import sops
from .folders import (
    sops_users_folder,
)
from .secrets import update_secrets
from .sops import write_keys

log = logging.getLogger(__name__)


def add_user(
    sept_dir: Path,
    name: str,
    keys: Iterable[sops.SopsKey],
    force: bool,
    flake_dir: Path,
) -> None:
    path = sops_users_folder(sept_dir) / name

    write_keys(path, keys, overwrite=force)
    updated_paths = [path]

    updated_paths.extend(
        update_secrets(
            sept_dir, [], lambda secret: (secret / "users" / name).is_symlink()
        )
    )
    commit_files(
        updated_paths,
        flake_dir,
        f"secrets: add user {name}",
    )
