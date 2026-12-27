from collections.abc import Callable
from pathlib import Path

import pytest
from sept_lib.cmd import RunOpts, run
from sept_lib.fixtures.flake_url import replace_sept_src_url
from sept_lib.nix import nix_command


def substitute_flake_inputs(sept_dir: Path, sept_src_path: Path) -> None:
    flake_nix = sept_dir / "flake.nix"
    assert flake_nix.exists()

    content = flake_nix.read_text()
    content = replace_sept_src_url(content, sept_src_path)
    flake_nix.write_text(content)

    run(nix_command(["flake", "lock"]), RunOpts(cwd=sept_dir))

    flake_lock = sept_dir / "flake.lock"
    assert flake_lock.exists(), "flake.lock should exist after flake update"


@pytest.fixture
def offline_flake_hook(sept_src: Path) -> Callable[[Path], None]:
    def patch(sept_dir: Path) -> None:
        substitute_flake_inputs(sept_dir, sept_src)

    return patch


@pytest.fixture(scope="session")
def offline_session_flake_hook(sept_src: Path) -> Callable[[Path], None]:
    def patch(sept_dir: Path) -> None:
        substitute_flake_inputs(sept_dir, sept_src)

    return patch
