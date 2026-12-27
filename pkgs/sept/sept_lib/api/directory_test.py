from collections.abc import Callable
from pathlib import Path

import pytest
from sept_cli.tests.fixtures_flakes import FlakeForTest

from sept_lib.api.directory import get_sept_dir, get_sept_directory_relative
from sept_lib.errors import SeptError
from sept_lib.flake import Flake


@pytest.mark.broken_on_darwin
@pytest.mark.with_core
def test_get_relative_sept_directory_default(
    test_flake_with_core: FlakeForTest,
) -> None:
    flake = Flake(str(test_flake_with_core.path))
    relative_dir = get_sept_directory_relative(flake)

    # Default configuration should return ""
    assert relative_dir == ""


@pytest.mark.broken_on_darwin
@pytest.mark.with_core
def test_get_relative_sept_directory_custom(
    sept_flake: Callable[..., Flake],
) -> None:
    flake = sept_flake(
        raw="""
{
  directory = ./direct-config;
}
""",
    )

    test_subdir = Path(flake.path) / "direct-config"
    test_subdir.mkdir(exist_ok=True)

    relative_dir = get_sept_directory_relative(flake)

    assert relative_dir == "direct-config"


@pytest.mark.with_core
def test_get_relative_sept_directory_invalid_flake() -> None:
    invalid_flake = Flake("/non/existent/path")

    with pytest.raises(SeptError):
        get_sept_directory_relative(invalid_flake)


@pytest.mark.broken_on_darwin
@pytest.mark.with_core
def test_get_sept_dir_default(
    test_flake_with_core: FlakeForTest,
) -> None:
    flake = Flake(str(test_flake_with_core.path))
    sept_dir = get_sept_dir(flake)

    # Default configuration should return the full path
    assert sept_dir == flake.path


@pytest.mark.broken_on_darwin
@pytest.mark.with_core
def test_get_sept_dir_custom(
    sept_flake: Callable[..., Flake],
) -> None:
    flake = sept_flake(
        raw="""
{
  directory = ./direct-config;
}
""",
    )

    test_subdir = Path(flake.path) / "direct-config"
    test_subdir.mkdir(exist_ok=True)

    relative_dir = get_sept_dir(flake)

    assert relative_dir == test_subdir
