from collections.abc import Callable
from pathlib import Path


def gen_age_subfolder(subdir: str) -> Callable[[Path], Path]:
    def folder(flake_dir: Path) -> Path:
        return flake_dir / "age" / subdir

    return folder


age_secrets_folder = gen_age_subfolder("secrets")
age_users_folder = gen_age_subfolder("users")
age_machines_folder = gen_age_subfolder("machines")


def list_objects(path: Path, is_valid: Callable[[str], bool]) -> list[str]:
    if not path.exists():
        return []
    return sorted(f.name for f in path.iterdir() if is_valid(f.name))
