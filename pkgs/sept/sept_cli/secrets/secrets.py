import functools
import logging
import os
from collections.abc import Callable
from pathlib import Path

from sept_lib.errors import SeptError
from sept_lib.git import commit_files

from . import age
from .age import (
    USERS_FILE,
    Recipients,
    decrypt_file,
    encrypt_file,
    read_keys,
    update_keys,
)
from .folders import (
    age_machines_folder,
    age_secrets_folder,
    age_users_folder,
    list_objects,
)
from .types import VALID_SECRET_NAME

log = logging.getLogger(__name__)


def list_generators_secrets(generators_path: Path) -> list[Path]:
    paths: list[Path] = []
    for generator_path in generators_path.iterdir():
        if not generator_path.is_dir():
            continue

        def validate(generator_path: Path, name: str) -> bool:
            return has_secret(generator_path / name)

        paths.extend(
            generator_path / obj
            for obj in list_objects(
                generator_path,
                functools.partial(validate, generator_path),
            )
        )
    return paths


def list_vars_secrets(flake_dir: Path) -> list[Path]:
    secret_paths = []
    shared_dir = flake_dir / "vars" / "shared"
    if shared_dir.is_dir():
        secret_paths.extend(list_generators_secrets(shared_dir))

    machines_dir = flake_dir / "vars" / "per-machine"
    if machines_dir.is_dir():
        for machine_dir in machines_dir.iterdir():
            if not machine_dir.is_dir():
                continue
            secret_paths.extend(list_generators_secrets(machine_dir))
    return secret_paths


def update_secrets(
    flake_dir: Path,
    age_plugins: list[str],
    filter_secrets: Callable[[Path], bool] = lambda _: True,
) -> list[Path]:
    changed_files = []
    secret_paths = [age_secrets_folder(flake_dir) / s for s in list_secrets(flake_dir)]
    secret_paths.extend(list_vars_secrets(flake_dir))

    for path in secret_paths:
        if not filter_secrets(path):
            continue
        # clean-up non-existent users and machines
        # from the secret before we update it:
        changed_files.extend(cleanup_dangling_symlinks(path / "users"))
        changed_files.extend(cleanup_dangling_symlinks(path / "machines"))
        changed_files.extend(
            update_keys(path, collect_keys_for_path(path), age_plugins=age_plugins),
        )
    return changed_files


def cleanup_dangling_symlinks(folder: Path) -> list[Path]:
    if not folder.exists():
        return []
    removed: list[Path] = []
    for link in folder.iterdir():
        if link.is_symlink() and not link.exists():
            link.unlink()
            removed.append(folder / link)
    return removed


def collect_keys_for_type(folder: Path) -> set[age.AgeKey]:
    if not folder.exists():
        return set()
    keys = set()
    for p in folder.iterdir():
        if not p.is_symlink():
            continue
        try:
            target = p.resolve(strict=True)
        except FileNotFoundError:
            log.warning(f"Ignoring broken symlink {p}")
            continue
        kind = target.parent.name
        if folder.name != kind:
            log.warning(
                f"Expected {p} to point to {folder} but points to {target.parent}",
            )
            continue
        for key in read_keys(target):
            keys.add(
                age.AgeKey(
                    pubkey=key.pubkey,
                    username=p.name,
                    key_type=key.key_type,
                    source=f"{folder.name}/{p.name}",
                )
            )
    return keys


def collect_keys_for_path(path: Path) -> Recipients:
    return Recipients(
        users=frozenset(collect_keys_for_type(path / "users")),
        machines=frozenset(collect_keys_for_type(path / "machines")),
    )


def encrypt_secret(
    sept_dir: Path,
    secret_path: Path,
    age_plugins: list[str],
    value: str | bytes,
    flake_dir: Path,
    add_users: list[str] | None = None,
    add_machines: list[str] | None = None,
    git_commit: bool = True,
) -> None:
    if add_machines is None:
        add_machines = []
    if add_users is None:
        add_users = []

    admin_keys = age.ensure_admin_public_keys(sept_dir)

    if not admin_keys:
        msg = (
            "No admin keys found.\n\n"
            "Please run 'sept vars keygen' to generate and set up keys."
        )
        raise SeptError(msg)

    username = next(iter(admin_keys)).username

    # encrypt_secret can be called before the secret has been created
    # so don't try to call age.update_keys on a non-existent file:
    do_update_keys = False

    files_to_commit = []
    for user in add_users:
        files_to_commit.extend(
            allow_member(
                users_folder(secret_path),
                age_users_folder(sept_dir),
                user,
                age_plugins,
                do_update_keys,
            ),
        )

    for machine in add_machines:
        files_to_commit.extend(
            allow_member(
                machines_folder(secret_path),
                age_machines_folder(sept_dir),
                machine,
                age_plugins,
                do_update_keys,
            ),
        )

    recipients = collect_keys_for_path(secret_path)

    if not admin_keys <= recipients.users:
        files_to_commit.extend(
            allow_member(
                users_folder(secret_path),
                age_users_folder(sept_dir),
                username,
                age_plugins,
                do_update_keys,
            ),
        )

        recipients = collect_keys_for_path(secret_path)

    content = value.encode() if isinstance(value, str) else value
    files_to_commit.extend(encrypt_file(secret_path, content, recipients, age_plugins))
    if git_commit:
        commit_files(
            files_to_commit,
            flake_dir,
            f"secrets: update {secret_path.name}",
        )


def machines_folder(secret_path: Path) -> Path:
    return secret_path / "machines"


def users_folder(secret_path: Path) -> Path:
    return secret_path / "users"


def list_directory(directory: Path) -> str:
    if not directory.exists():
        return f"{directory} does not exist"
    msg = f"\n{directory} contains:"
    for f in directory.iterdir():
        msg += f"\n  {f.name}"
    return msg


def allow_member(
    group_folder: Path,
    source_folder: Path,
    name: str,
    age_plugins: list[str],
    do_update_keys: bool = True,
) -> list[Path]:
    source = source_folder / name
    if not source.exists():
        msg = f"Cannot encrypt {group_folder.parent.name} for '{name}'. '{name}' does not exist in {source_folder}: "
        msg += list_directory(source_folder)
        raise SeptError(msg)
    group_folder.mkdir(parents=True, exist_ok=True)
    member = group_folder / name
    if member.exists():
        if not member.is_symlink():
            msg = f"Cannot add user '{name}' to {group_folder.parent.name} secret. {member} exists but is not a symlink"
            raise SeptError(msg)
        # return early if the symlink already points to the correct target
        if member.resolve() == source:
            return []
        member.unlink()

    member.symlink_to(os.path.relpath(source, member.parent))
    changed = [member]
    if do_update_keys:
        changed.extend(
            update_keys(
                group_folder.parent,
                collect_keys_for_path(group_folder.parent),
                age_plugins=age_plugins,
            ),
        )
    return changed


def disallow_member(
    group_folder: Path,
    name: str,
    age_plugins: list[str],
) -> list[Path]:
    target = group_folder / name
    if not target.exists():
        msg = f"{name} does not exist in {group_folder}: "
        msg += list_directory(group_folder)
        raise SeptError(msg)

    if group_folder.name == "users" and len(list(group_folder.iterdir())) == 1:
        msg = f"Cannot remove {name} from {group_folder.parent.name}. No user could decrypt it."
        raise SeptError(msg)
    target.unlink()

    if next(group_folder.iterdir(), None) is None:
        group_folder.rmdir()

    if next(group_folder.parent.iterdir(), None) is None:
        group_folder.parent.rmdir()

    changed = [target]
    changed.extend(
        update_keys(
            target.parent.parent,
            collect_keys_for_path(group_folder.parent),
            age_plugins=age_plugins,
        )
    )
    return changed


def has_secret(secret_path: Path) -> bool:
    return (secret_path / USERS_FILE).exists()


def list_secrets(
    flake_dir: Path,
    filter_fn: Callable[[str], bool] | None = None,
) -> list[str]:
    path = age_secrets_folder(flake_dir)

    def validate(name: str) -> bool:
        return (
            VALID_SECRET_NAME.match(name) is not None
            and has_secret(age_secrets_folder(flake_dir) / name)
            and (filter_fn is None or filter_fn(name) is True)
        )

    return list_objects(path, validate)


def decrypt_secret(secret_path: Path, age_plugins: list[str]) -> bytes:
    path = secret_path / USERS_FILE
    if not path.exists():
        msg = f"Secret '{secret_path!s}' does not exist"
        raise SeptError(msg)
    return decrypt_file(path, age_plugins=age_plugins)
