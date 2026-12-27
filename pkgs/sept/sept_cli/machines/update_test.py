import os
from itertools import pairwise
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from sept_lib.errors import SeptError
from sept_lib.flake import Flake
from sept_lib.machines.update import (
    _flake_store_path,
    upload_sources,
)

from sept_cli.machines.update import (
    get_machines_for_update,
    run_update,
)
from sept_cli.tests.fixtures_flakes import FlakeForTest
from sept_cli.tests.helpers import cli


@pytest.mark.parametrize(
    ("test_flake_with_core", "explicit_names", "expected_names"),
    [
        ({"inventory_expr": "{ machines.jon = { }; }"}, ["jon"], ["jon"]),
        # jon has no target host
        ({"inventory_expr": "{ machines.jon = { }; }"}, [], ["vm1", "vm2"]),
    ],
    indirect=["test_flake_with_core"],
)
@pytest.mark.broken_on_darwin
@pytest.mark.with_core
def test_get_machines_for_update(
    test_flake_with_core: FlakeForTest,
    explicit_names: list[str],
    expected_names: list[str],
) -> None:
    machines = get_machines_for_update(
        Flake(str(test_flake_with_core.path)), explicit_names
    )
    assert [m.name for m in machines] == expected_names


def test_update_command_no_flake(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)

    with pytest.raises(SeptError):
        cli.run(["machines", "update", "machine1"])


_FAKE_CONFIG_PATH = "/nix/store/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa-fake-config"
_FAKE_FLAKE_PATH = "/nix/store/bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb-fake-flake"


def _make_machine(name: str = "test-machine") -> MagicMock:
    machine = MagicMock()
    machine.name = name
    machine.flake.is_local = True
    machine.flake.identifier = "/fake/flake"
    machine.flake.path = "/fake/flake"
    return machine


def _run_result(returncode: int = 0, stdout: str = "", stderr: str = "") -> MagicMock:
    r = MagicMock()
    r.returncode = returncode
    r.stdout = stdout
    r.stderr = stderr
    return r


def _setup_host_chain(machine: MagicMock) -> MagicMock:
    """Wire up the remote() → host_connection() → become_root() chain.

    Returns the ``target_host_root`` mock so callers can configure ``.run``.
    """
    mock_remote = MagicMock()
    machine.remote.return_value = mock_remote
    mock_remote.override.return_value = mock_remote

    mock_target_host = MagicMock()
    mock_remote.host_connection.return_value.__enter__.return_value = mock_target_host
    mock_remote.host_connection.return_value.__exit__.return_value = False

    mock_target_host_root = MagicMock()
    mock_target_host.become_root.return_value.__enter__.return_value = (
        mock_target_host_root
    )
    mock_target_host.become_root.return_value.__exit__.return_value = False

    return mock_target_host_root


@pytest.mark.parametrize(
    ("specialisation", "expected_switch_path"),
    [
        (
            None,
            f"{_FAKE_CONFIG_PATH}/bin/switch-to-configuration",
        ),
        (
            "my-spec",
            f"{_FAKE_CONFIG_PATH}/specialisation/my-spec/bin/switch-to-configuration",
        ),
    ],
)
def test_run_update_systemd_run_path(
    specialisation: str | None,
    expected_switch_path: str,
) -> None:
    """systemd-run calls must embed the correct config/specialisation path.

    The new activate flow runs two systemd-run invocations:
    1. switch-to-configuration boot  (register in bootloader)
    2. switch-to-configuration switch (live-activate)
    Both must use the correct binary path.
    """
    machine = _make_machine()

    with (
        patch("sept_lib.machines.update.upload_secret_vars"),
        patch(
            "sept_lib.machines.update.nix_metadata",
            return_value={"path": _FAKE_FLAKE_PATH},
        ),
        patch("sept_lib.machines.update._nixos_build", return_value=_FAKE_CONFIG_PATH),
        patch("sept_lib.machines.update.is_async_cancelled", return_value=False),
    ):
        mock_target_host_root = _setup_host_chain(machine)
        mock_target_host_root.run.return_value = _run_result(0)

        run_update(
            machine=machine,
            build_host=None,
            upload_inputs=False,
            host_key_check="none",
            target_host_override="root@192.0.2.1",
            specialisation=specialisation,
        )

    # Find all systemd-run calls among target_host_root.run invocations.
    systemd_run_calls = [
        c
        for c in mock_target_host_root.run.call_args_list
        if isinstance(c.args[0], list) and c.args[0][0] == "systemd-run"
    ]
    assert len(systemd_run_calls) >= 2, (
        "expected at least 2 systemd-run calls (boot + switch), "
        f"got {len(systemd_run_calls)}"
    )

    # First call: switch-to-configuration boot
    boot_cmd: list[str] = systemd_run_calls[0].args[0]
    assert boot_cmd[-2] == expected_switch_path
    assert boot_cmd[-1] == "boot"

    # Second call: switch-to-configuration switch
    switch_cmd: list[str] = systemd_run_calls[1].args[0]
    assert switch_cmd[-2] == expected_switch_path
    assert switch_cmd[-1] == "switch"


def test_nixos_activate_inhibitor_failure_suggests_reboot() -> None:
    """When switch fails due to switch inhibitors, error must suggest reboot.

    Boot must succeed, switch must fail with inhibitor output, and the
    resulting SeptError must mention reboot.
    """
    machine = _make_machine()

    def fake_run(cmd: object, _opts: object = None) -> MagicMock:
        if isinstance(cmd, list) and cmd[0] == "systemd-run":
            action = cmd[-1]
            if action == "boot":
                return _run_result(0)
            if action == "switch":
                return _run_result(
                    1,
                    stdout=(
                        "Checking switch inhibitors...\n"
                        "Pre-switch check 'switchInhibitors' failed\n"
                        "Pre-switch checks failed\n"
                    ),
                )
        # Default: succeed (test -e, nix-env, readlink, etc.)
        return _run_result(0)

    with (
        patch("sept_lib.machines.update.upload_secret_vars"),
        patch(
            "sept_lib.machines.update.nix_metadata",
            return_value={"path": _FAKE_FLAKE_PATH},
        ),
        patch("sept_lib.machines.update._nixos_build", return_value=_FAKE_CONFIG_PATH),
        patch("sept_lib.machines.update.is_async_cancelled", return_value=False),
    ):
        mock_target_host_root = _setup_host_chain(machine)
        mock_target_host_root.run.side_effect = fake_run

        with pytest.raises(SeptError, match=r"(?s)reboot.*--no-check"):
            run_update(
                machine=machine,
                build_host=None,
                upload_inputs=False,
                host_key_check="none",
                target_host_override="root@192.0.2.1",
            )

    # Verify: boot was called, but no retry after inhibitor failure.
    systemd_run_calls = [
        c
        for c in mock_target_host_root.run.call_args_list
        if isinstance(c.args[0], list) and c.args[0][0] == "systemd-run"
    ]
    actions = [c.args[0][-1] for c in systemd_run_calls]
    assert actions == ["boot", "switch"], (
        f"Expected exactly boot + switch (no retry), got {actions}"
    )


def test_run_update_preserves_explicit_path_flake_url_for_metadata() -> None:
    machine = _make_machine()
    machine.flake.identifier = "path:/fake/flake"

    with (
        patch("sept_lib.machines.update.upload_secret_vars"),
        patch(
            "sept_lib.machines.update.nix_metadata",
            return_value={"path": _FAKE_FLAKE_PATH},
        ) as mock_nix_metadata,
        patch("sept_lib.machines.update._nixos_build", return_value=_FAKE_CONFIG_PATH),
        patch("sept_lib.machines.update.is_async_cancelled", return_value=False),
    ):
        mock_target_host_root = _setup_host_chain(machine)
        mock_target_host_root.run.return_value = _run_result(0)

        run_update(
            machine=machine,
            build_host=None,
            upload_inputs=False,
            host_key_check="none",
            target_host_override="root@192.0.2.1",
        )

    mock_nix_metadata.assert_called_once_with("path:/fake/flake")


def test_run_update_preserves_relative_flake_url_for_metadata() -> None:
    machine = _make_machine()
    machine.flake.identifier = "./deploy-wrapper"

    with (
        patch("sept_lib.machines.update.upload_secret_vars"),
        patch(
            "sept_lib.machines.update.nix_metadata",
            return_value={"path": _FAKE_FLAKE_PATH},
        ) as mock_nix_metadata,
        patch("sept_lib.machines.update._nixos_build", return_value=_FAKE_CONFIG_PATH),
        patch("sept_lib.machines.update.is_async_cancelled", return_value=False),
    ):
        mock_target_host_root = _setup_host_chain(machine)
        mock_target_host_root.run.return_value = _run_result(0)

        run_update(
            machine=machine,
            build_host=None,
            upload_inputs=False,
            host_key_check="none",
            target_host_override="root@192.0.2.1",
        )

    mock_nix_metadata.assert_called_once_with("./deploy-wrapper")


def test_upload_sources_preserves_explicit_path_flake_url_for_archive() -> None:
    machine = _make_machine()
    machine.flake.identifier = "path:/fake/flake"
    remote = MagicMock()
    remote.nix_ssh_env.return_value = {}
    remote.ssh_url.return_value = "ssh://root@example-host"

    with (
        patch(
            "sept_lib.machines.update.nix_metadata",
            return_value={"path": _FAKE_FLAKE_PATH, "locks": {"nodes": {}}},
        ),
        patch(
            "sept_lib.machines.update.nix_command",
            side_effect=lambda cmd: cmd,
        ) as mock_nix_command,
        patch(
            "sept_lib.machines.update.run",
            return_value=_run_result(stdout='{"path": "/nix/store/archive-path"}'),
        ),
    ):
        upload_sources(machine, remote, upload_inputs=True)

    archive_cmd = next(
        call.args[0]
        for call in mock_nix_command.call_args_list
        if call.args[0][:2] == ["flake", "archive"]
    )
    assert archive_cmd[-1] == "path:/fake/flake"


def test_nixos_activate_forwards_nixos_no_check() -> None:
    """NIXOS_NO_CHECK=1 in local env must be forwarded as KEY=VALUE via -E."""
    machine = _make_machine()

    with (
        patch("sept_lib.machines.update.upload_secret_vars"),
        patch(
            "sept_lib.machines.update.nix_metadata",
            return_value={"path": _FAKE_FLAKE_PATH},
        ),
        patch("sept_lib.machines.update._nixos_build", return_value=_FAKE_CONFIG_PATH),
        patch("sept_lib.machines.update.is_async_cancelled", return_value=False),
        patch.dict("os.environ", {"NIXOS_NO_CHECK": "1"}),
    ):
        mock_target_host_root = _setup_host_chain(machine)
        mock_target_host_root.run.return_value = _run_result(0)

        run_update(
            machine=machine,
            build_host=None,
            upload_inputs=False,
            host_key_check="none",
            target_host_override="root@192.0.2.1",
        )

    systemd_run_calls = [
        c
        for c in mock_target_host_root.run.call_args_list
        if isinstance(c.args[0], list) and c.args[0][0] == "systemd-run"
    ]
    for call in systemd_run_calls:
        cmd: list[str] = call.args[0]
        # -E NIXOS_NO_CHECK=1 must appear as consecutive elements
        pairs = list(pairwise(cmd))
        assert ("-E", "NIXOS_NO_CHECK=1") in pairs, (
            f"NIXOS_NO_CHECK=1 not forwarded in: {cmd}"
        )


def test_nixos_activate_omits_nixos_no_check_when_unset() -> None:
    """When NIXOS_NO_CHECK is not in the environment, it must not appear in the command."""
    machine = _make_machine()

    # Ensure NIXOS_NO_CHECK is NOT set
    env_without = {k: v for k, v in os.environ.items() if k != "NIXOS_NO_CHECK"}

    with (
        patch("sept_lib.machines.update.upload_secret_vars"),
        patch(
            "sept_lib.machines.update.nix_metadata",
            return_value={"path": _FAKE_FLAKE_PATH},
        ),
        patch("sept_lib.machines.update._nixos_build", return_value=_FAKE_CONFIG_PATH),
        patch("sept_lib.machines.update.is_async_cancelled", return_value=False),
        patch.dict("os.environ", env_without, clear=True),
    ):
        mock_target_host_root = _setup_host_chain(machine)
        mock_target_host_root.run.return_value = _run_result(0)

        run_update(
            machine=machine,
            build_host=None,
            upload_inputs=False,
            host_key_check="none",
            target_host_override="root@192.0.2.1",
        )

    systemd_run_calls = [
        c
        for c in mock_target_host_root.run.call_args_list
        if isinstance(c.args[0], list) and c.args[0][0] == "systemd-run"
    ]
    for call in systemd_run_calls:
        cmd_str = " ".join(call.args[0])
        assert "NIXOS_NO_CHECK" not in cmd_str, (
            f"NIXOS_NO_CHECK should not appear when unset: {call.args[0]}"
        )


def test_flake_store_path_uses_metadata_path() -> None:
    """When flake metadata reports a store path, use it without prefetching."""
    flake = Flake("/some/flake")
    with patch.object(Flake, "prefetch") as mock_prefetch:
        result = _flake_store_path(flake, {"path": _FAKE_FLAKE_PATH})

    assert result == _FAKE_FLAKE_PATH
    mock_prefetch.assert_not_called()


def test_flake_store_path_reuses_prefetched_store_path() -> None:
    """Lazy-trees clients omit `path` from flake metadata.

    The flake was already prefetched for evaluation, so its store path is
    reused without running `nix flake prefetch` again.
    """
    flake = Flake("/some/flake", store_path=_FAKE_FLAKE_PATH)
    with patch.object(Flake, "prefetch") as mock_prefetch:
        result = _flake_store_path(flake, {"locks": {"nodes": {}}})

    assert result == _FAKE_FLAKE_PATH
    mock_prefetch.assert_not_called()


def test_flake_store_path_prefetches_when_not_yet_prefetched() -> None:
    """Without `path` in metadata and no prior prefetch, prefetch the flake."""
    flake = Flake("/some/flake")

    def fake_prefetch(self: Flake) -> None:
        self.store_path = _FAKE_FLAKE_PATH

    with patch.object(Flake, "prefetch", autospec=True, side_effect=fake_prefetch):
        result = _flake_store_path(flake, {"locks": {"nodes": {}}})

    assert result == _FAKE_FLAKE_PATH
