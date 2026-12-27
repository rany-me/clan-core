import json
from pathlib import Path
from unittest.mock import patch

import pytest
from clan_lib.errors import ClanError
from clan_lib.flake import Flake
from clan_lib.machines.inventory import (
    Deploy,
    remove_from_inventory,
    set_installed_at,
)
from clan_lib.machines.machines import Machine
from clan_lib.ssh.localhost import LocalHost
from clan_lib.ssh.remote import Remote


def _machine(deploy: Deploy) -> Machine:
    flake = Flake("/fake/flake")
    patch.object(
        Flake, "select", return_value={"jon": {"deploy": deploy, "installedAt": None}}
    ).start()
    return Machine(name="jon", flake=flake)


@pytest.fixture(autouse=True)
def stop_patches() -> object:
    yield
    patch.stopall()


@pytest.mark.parametrize("forward_agent", [False, True])
def test_hosts_from_inventory(forward_agent: bool) -> None:
    machine = _machine(
        {
            "targetHost": "root@target:2222",
            "buildHost": "root@builder",
            "forwardAgent": forward_agent,
        }
    )

    target = machine.target_host()
    assert (target.user, target.address, target.port) == ("root", "target", 2222)
    assert target.forward_agent is forward_agent

    build = machine.build_host()
    assert isinstance(build, Remote)
    assert build.address == "builder"
    assert build.forward_agent is forward_agent


def test_build_host_localhost() -> None:
    assert isinstance(_machine({"buildHost": "localhost"}).build_host(), LocalHost)


def test_no_hosts() -> None:
    machine = _machine({"targetHost": None, "buildHost": None})
    assert machine.build_host() is None
    with pytest.raises(ClanError, match="No target host for machine 'jon'"):
        machine.target_host()


def test_inventory_json(git_repo: Path) -> None:
    inventory = {
        "machines": {"jon": {"deploy": {"targetHost": "root@jon"}}, "sara": {}}
    }
    file = git_repo / "inventory.json"
    file.write_text(json.dumps(inventory))
    flake = Flake(str(git_repo))

    with (
        patch.object(Flake, "path", git_repo),
        patch.object(Flake, "invalidate_cache"),
    ):
        set_installed_at(flake, "jon", 42)
        set_installed_at(flake, "new", 43)
        assert json.loads(file.read_text()) == {
            "machines": {
                "jon": {"deploy": {"targetHost": "root@jon"}, "installedAt": 42},
                "sara": {},
                "new": {"installedAt": 43},
            }
        }

        remove_from_inventory(flake, "jon")
        remove_from_inventory(flake, "unknown")
        assert list(json.loads(file.read_text())["machines"]) == ["sara", "new"]
