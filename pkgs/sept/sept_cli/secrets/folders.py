from collections.abc import Callable
from pathlib import Path


def gen_sops_subfolder(subdir: str) -> Callable[[Path], Path]:
    def folder(flake_dir: Path) -> Path:
        return flake_dir / "sops" / subdir

    return folder


sops_secrets_folder = gen_sops_subfolder("secrets")
sops_users_folder = gen_sops_subfolder("users")
sops_machines_folder = gen_sops_subfolder("machines")


def list_objects(path: Path, is_valid: Callable[[str], bool]) -> list[str]:
    if not path.exists():
        return []
    return sorted(f.name for f in path.iterdir() if is_valid(f.name))
