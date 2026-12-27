import pytest
from sept_lib.ssh.remote import Remote

from sept_cli.tests.fixtures_flakes import SeptFlake, create_test_machine_config
from sept_cli.tests.helpers import cli


@pytest.mark.broken_on_darwin
@pytest.mark.with_core
def test_ssh_shell_from_deploy(
    hosts: list[Remote],
    flake: SeptFlake,
) -> None:
    host = hosts[0]

    flake.machines["m1_machine"] = create_test_machine_config()
    flake.inventory["machines"]["m1_machine"]["deploy"]["targetHost"] = host.ssh_url()
    flake.refresh()

    assert host.private_key

    success_txt = flake.path / "success.txt"
    assert not success_txt.exists()
    cli.run(
        [
            "ssh",
            "--flake",
            str(flake.path),
            "m1_machine",
            "--host-key-check=none",
            "--ssh-option",
            "IdentityFile",
            str(host.private_key),
            "--remote-command",
            "touch",
            str(success_txt),
        ],
    )

    assert success_txt.exists()
