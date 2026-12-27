from pathlib import Path

import pytest
from clan_lib.errors import ClanError

from clan_cli.tests import fixtures_flakes
from clan_cli.tests.helpers import cli
from clan_cli.tests.stdout import CaptureOutput


@pytest.mark.broken_on_darwin
@pytest.mark.with_core
def test_machines_list(
    test_flake_with_core: fixtures_flakes.FlakeForTest,
    capture_output: CaptureOutput,
) -> None:
    with capture_output as output:
        cli.run(["machines", "list", "--flake", str(test_flake_with_core.path)])

    assert output.out.split() == ["vm1", "vm2"]


def test_machines_list_require_flake_error(
    temporary_home: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that machines list command fails when flake is required but not provided."""
    monkeypatch.chdir(temporary_home)
    with pytest.raises(ClanError) as exc_info:
        cli.run(["machines", "list"])

    error_message = str(exc_info.value)
    assert "flake" in error_message.lower()
