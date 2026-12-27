from pathlib import Path

import pytest
from sept_cli.tests.helpers import cli
from sept_lib.errors import SeptError


def test_upload_command_no_flake(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)

    with pytest.raises(SeptError):
        cli.run(["vars", "upload", "machine1"])
