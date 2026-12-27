from pathlib import Path

import pytest
from sept_lib.errors import SeptError

from sept_cli.tests.helpers import cli


def test_create_command_no_flake(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)

    with pytest.raises(SeptError):
        cli.run(["machines", "update-hardware-config", "machine"])
