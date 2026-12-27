import shutil
from pathlib import Path

from clan_lib.git import commit_files

from . import secrets, sops
from .folders import (
    sops_machines_folder,
)
from .secrets import update_secrets
from .sops import write_key


def add_machine(
    clan_dir: Path,
    name: str,
    pubkey: str,
    force: bool,
    age_plugins: list[str],
    flake_dir: Path,
) -> None:
    machine_path = sops_machines_folder(clan_dir) / name
    write_key(
        machine_path,
        sops.SopsKey(pubkey, "", sops.KeyType.AGE, source=str(machine_path)),
        overwrite=force,
    )
    paths = [machine_path]

    paths.extend(
        update_secrets(
            clan_dir,
            age_plugins,
            lambda secret: (secret / "machines" / name).is_symlink(),
        )
    )
    commit_files(
        paths,
        flake_dir,
        f"secrets: add machine {name}",
    )


def has_machine(clan_dir: Path, name: str) -> bool:
    """Checks if a machine exists in the sops machines folder"""
    return (sops_machines_folder(clan_dir) / name / "key.json").exists()


def add_secret(
    clan_dir: Path,
    machine: str,
    secret_path: Path,
    age_plugins: list[str],
    flake_dir: Path,
) -> None:
    paths = secrets.allow_member(
        secrets.machines_folder(secret_path),
        sops_machines_folder(clan_dir),
        machine,
        age_plugins=age_plugins,
    )
    commit_files(
        paths,
        flake_dir,
        f"vars: add {machine} to secret {secret_path.relative_to(clan_dir)}",
    )


def remove_machine(
    clan_dir: Path,
    name: str,
    age_plugins: list[str],
    flake_dir: Path,
) -> None:
    machine_path = sops_machines_folder(clan_dir) / name
    shutil.rmtree(machine_path)
    paths = [machine_path]
    paths.extend(
        update_secrets(
            clan_dir,
            age_plugins,
            lambda secret: (secret / "machines" / name).is_symlink(),
        )
    )
    commit_files(
        paths,
        flake_dir,
        f"secrets: remove machine {name}",
    )
