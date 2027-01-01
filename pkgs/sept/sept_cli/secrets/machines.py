import shutil
from pathlib import Path

from sept_lib.git import commit_files

from . import age, secrets
from .age import write_key
from .folders import (
    age_machines_folder,
)
from .secrets import update_secrets


def add_machine(
    sept_dir: Path,
    name: str,
    pubkey: str,
    force: bool,
    age_plugins: list[str],
    flake_dir: Path,
) -> None:
    machine_path = age_machines_folder(sept_dir) / name
    write_key(
        machine_path,
        age.AgeKey(pubkey, "", age.KeyType.AGE, source=str(machine_path)),
        overwrite=force,
    )
    paths = [machine_path]

    paths.extend(
        update_secrets(
            sept_dir,
            age_plugins,
            lambda secret: (secret / "machines" / name).is_symlink(),
        )
    )
    commit_files(
        paths,
        flake_dir,
        f"secrets: add machine {name}",
    )


def has_machine(sept_dir: Path, name: str) -> bool:
    """Checks if a machine exists in the age machines folder"""
    return (age_machines_folder(sept_dir) / name / "key.json").exists()


def add_secret(
    sept_dir: Path,
    machine: str,
    secret_path: Path,
    age_plugins: list[str],
    flake_dir: Path,
) -> None:
    paths = secrets.allow_member(
        secrets.machines_folder(secret_path),
        age_machines_folder(sept_dir),
        machine,
        age_plugins=age_plugins,
    )
    commit_files(
        paths,
        flake_dir,
        f"vars: add {machine} to secret {secret_path.relative_to(sept_dir)}",
    )


def remove_machine(
    sept_dir: Path,
    name: str,
    age_plugins: list[str],
    flake_dir: Path,
) -> None:
    machine_path = age_machines_folder(sept_dir) / name
    shutil.rmtree(machine_path)
    paths = [machine_path]
    paths.extend(
        update_secrets(
            sept_dir,
            age_plugins,
            lambda secret: (secret / "machines" / name).is_symlink(),
        )
    )
    commit_files(
        paths,
        flake_dir,
        f"secrets: remove machine {name}",
    )
