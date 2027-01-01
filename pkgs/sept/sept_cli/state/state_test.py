import json
from pathlib import Path

import pytest
from sept_cli import output
from sept_cli.state import check, render
from sept_cli.state import list as list_mod
from sept_cli.tests.helpers import cli
from sept_cli.tests.stdout import CaptureOutput
from sept_lib.errors import SeptError
from sept_lib.flake import Flake
from sept_lib.state import StateEntry, StateReport, undeclared

KEPT: StateEntry = {
    "container": "web",
    "path": "/var/lib/web",
    "type": "directory",
    "source": "/persist/containers/web/var/lib/web",
    "status": "kept",
    "by": "sept.state.web",
}
VOLATILE: StateEntry = {
    "container": None,
    "path": "/var/lib/cache",
    "type": "directory",
    "source": None,
    "status": "volatile",
    "by": "sept.state.cache",
}
LOST: StateEntry = {
    "container": None,
    "path": "/var/lib/app",
    "type": "directory",
    "source": None,
    "status": "undeclared",
    "by": "app",
}


@pytest.fixture
def no_color(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(output, "DISABLE_COLOR", True)


def report(*entries: StateEntry) -> StateReport:
    return {"impermanent": True, "entries": list(entries)}


def fake_state(
    monkeypatch: pytest.MonkeyPatch, reports: dict[str, StateReport]
) -> None:
    def get_state(_flake: Flake, machines: list[str]) -> dict[str, StateReport]:
        return {name: reports[name] for name in machines or reports}

    for module in (check, list_mod):
        monkeypatch.setattr(module, "get_state", get_state)


@pytest.mark.parametrize("command", ["list", "check"])
def test_no_flake(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SeptError):
        cli.run(["state", command])


@pytest.mark.usefixtures("no_color")
def test_render() -> None:
    persistent: StateReport = {"impermanent": False, "entries": []}
    lines = render.render_state(
        {"jon": report(KEPT, VOLATILE, LOST), "sara": persistent}
    )
    assert lines == [
        "jon",
        "├── machine",
        "│   ├── ✗ /var/lib/app    -                                    app",
        "│   └── ○ /var/lib/cache  -                                    sept.state.cache",
        "└── container web",
        "    └── ● /var/lib/web    /persist/containers/web/var/lib/web  sept.state.web",
        "sara (persistent root)",
    ]


def test_undeclared_drops_what_was_decided() -> None:
    reports = {"jon": report(KEPT, VOLATILE, LOST), "sara": report(KEPT, VOLATILE)}
    assert undeclared(reports) == {"jon": report(LOST)}


def test_list_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capture_output: CaptureOutput
) -> None:
    reports = {"jon": report(KEPT), "sara": report(LOST)}
    fake_state(monkeypatch, reports)
    with capture_output as captured:
        cli.run(["state", "list", "--flake", str(tmp_path), "jon", "--json"])
    assert json.loads(captured.out) == {"jon": reports["jon"]}


@pytest.mark.usefixtures("no_color")
def test_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capture_output: CaptureOutput
) -> None:
    fake_state(monkeypatch, {"jon": report(KEPT, LOST), "sara": report(VOLATILE)})
    flake = ["--flake", str(tmp_path)]
    with capture_output as captured, pytest.raises(SystemExit) as error:
        cli.run(["state", "check", *flake])
    assert error.value.code == 1
    assert "/var/lib/app" in captured.out
    assert "sara" not in captured.out

    cli.run(["state", "check", *flake, "sara"])
