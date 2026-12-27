import json
from pathlib import Path

import pytest
from clan_cli.tests.age_keys import SopsSetup
from clan_cli.tests.fixtures_flakes import ClanFlake, create_test_machine_config
from clan_cli.tests.helpers import cli
from clan_lib.errors import ClanError


def recipients(secret: Path) -> set[str]:
    data = json.loads((secret / "secret").read_text())
    return {entry["recipient"] for entry in data["sops"]["age"]}


@pytest.mark.broken_on_darwin
@pytest.mark.with_core
def test_add_machine_key(
    monkeypatch: pytest.MonkeyPatch,
    flake_with_sops: ClanFlake,
    sops_setup: SopsSetup,
) -> None:
    flake = flake_with_sops
    admin, old, new, *_ = (key.pubkey for key in sops_setup.keys)

    config = flake.machines["my-machine"] = create_test_machine_config()
    generator = config["clan"]["core"]["vars"]["generators"]["my-generator"]
    generator["files"]["my-secret"]["secret"] = True
    generator["script"] = 'echo -n hello > "$out"/my-secret'
    flake.refresh()
    monkeypatch.chdir(flake.path)

    key_file = flake.path / "sops/machines/my-machine/key.json"
    command = ["vars", "add-machine-key", "--flake", str(flake.path)]

    # Nothing is written for a mistyped key or machine. The first key has a wrong
    # checksum, and an empty one is what a failed `$(ssh-keyscan ...)` leaves.
    for bad_key in [old[:-1] + "q", "", "ssh-ed25519 AAAA"]:
        with pytest.raises(ClanError, match="not an age public key"):
            cli.run([*command, "my-machine", bad_key])
    with pytest.raises(ClanError, match="does not exist"):
        cli.run([*command, "my-machin", old])
    assert not (flake.path / "sops/machines").exists()

    # The machine uses the key instead of a generated one
    cli.run([*command, "my-machine", old])
    assert json.loads(key_file.read_text()) == [{"publickey": old, "type": "age"}]
    cli.run(["vars", "generate", "--flake", str(flake.path), "my-machine"])
    assert not (flake.path / "sops/secrets/my-machine-age.key").exists()
    secret = flake.path / "vars/per-machine/my-machine/my-generator/my-secret"
    assert recipients(secret) == {admin, old}

    with pytest.raises(ClanError, match="--force"):
        cli.run([*command, "my-machine", new])
    assert recipients(secret) == {admin, old}

    # Replacing the key encrypts existing secrets again
    cli.run([*command, "--force", "my-machine", new])
    assert recipients(secret) == {admin, new}
