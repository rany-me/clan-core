from pathlib import Path
from unittest.mock import patch

import pytest
from clan_lib.errors import ClanError

from clan_cli.tests.fixtures_flakes import FlakeForTest
from clan_cli.tests.helpers import cli


def test_build_command_no_flake(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that build command fails gracefully when not in a flake directory."""
    monkeypatch.chdir(tmp_path)

    with pytest.raises(ClanError):
        cli.run(["machines", "build", "machine1"])


@pytest.mark.broken_on_darwin
@pytest.mark.with_core
@pytest.mark.parametrize(
    ("names", "expected"), [([], ["vm1", "vm2"]), (["vm2"], ["vm2"])]
)
def test_build_command_selects_machines(
    test_flake_with_core: FlakeForTest,
    names: list[str],
    expected: list[str],
) -> None:
    with (
        patch("clan_cli.machines.build.run_generators"),
        patch("clan_cli.machines.build.build_machine", return_value="/out") as build,
    ):
        cli.run(
            ["machines", "build", "--flake", str(test_flake_with_core.path), *names]
        )

    built = [call.kwargs["machine"].name for call in build.call_args_list]
    assert sorted(built) == expected


@pytest.mark.broken_on_darwin
@pytest.mark.with_core
def test_build_command_nonexistent_machine(test_flake_with_core: FlakeForTest) -> None:
    with pytest.raises(ClanError, match=r"'nonexistent-machine' not found"):
        cli.run(
            [
                "machines",
                "build",
                "--flake",
                str(test_flake_with_core.path),
                "nonexistent-machine",
            ]
        )
