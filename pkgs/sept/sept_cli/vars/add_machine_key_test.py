import json
import subprocess
from pathlib import Path

import pytest
from sept_cli.secrets.age import get_recipients
from sept_cli.secrets.secrets import decrypt_secret
from sept_cli.tests.age_keys import AgeSetup
from sept_cli.tests.fixtures_flakes import SeptFlake, create_test_machine_config
from sept_cli.tests.helpers import cli
from sept_lib.errors import SeptError


def recipients(secret: Path) -> set[str]:
    found = get_recipients(secret)
    return {key.pubkey for key in found.users | found.machines}


@pytest.mark.broken_on_darwin
@pytest.mark.with_core
def test_add_machine_key(
    monkeypatch: pytest.MonkeyPatch,
    flake_with_age: SeptFlake,
    age_setup: AgeSetup,
) -> None:
    flake = flake_with_age
    admin, old, new, *_ = (key.pubkey for key in age_setup.keys)

    config = flake.machines["my-machine"] = create_test_machine_config()
    generator = config["sept"]["vars"]["generators"]["my-generator"]
    generator["files"]["my-secret"]["secret"] = True
    generator["script"] = 'echo -n hello > "$out"/my-secret'
    flake.refresh()
    monkeypatch.chdir(flake.path)

    key_file = flake.path / "age/machines/my-machine/key.json"
    command = ["vars", "add-machine-key", "--flake", str(flake.path)]

    # Nothing is written for a mistyped key or machine. The first key has a wrong
    # checksum, and an empty one is what a failed `$(ssh-keyscan ...)` leaves.
    for bad_key in [old[:-1] + "q", "", "ssh-ed25519 AAAA"]:
        with pytest.raises(SeptError, match="not an Ed25519 SSH key"):
            cli.run([*command, "my-machine", bad_key])
    with pytest.raises(SeptError, match="does not exist"):
        cli.run([*command, "my-machin", old])
    assert not (flake.path / "age/machines").exists()

    # The machine uses the key instead of a generated one
    cli.run([*command, "my-machine", old])
    assert json.loads(key_file.read_text()) == [{"publickey": old, "type": "age"}]
    cli.run(["vars", "generate", "--flake", str(flake.path), "my-machine"])
    assert not (flake.path / "age/secrets/my-machine-age.key").exists()
    secret = flake.path / "vars/per-machine/my-machine/my-generator/my-secret"
    assert recipients(secret) == {admin, old}

    with pytest.raises(SeptError, match="--force"):
        cli.run([*command, "my-machine", new])
    assert recipients(secret) == {admin, old}

    # Replacing the key encrypts existing secrets again
    cli.run([*command, "--force", "my-machine", new])
    assert recipients(secret) == {admin, new}


@pytest.mark.broken_on_darwin
@pytest.mark.with_core
def test_ssh_host_key_and_post_quantum_admin(
    monkeypatch: pytest.MonkeyPatch,
    temporary_home: Path,
    flake: SeptFlake,
) -> None:
    """Age refuses to encrypt one file for both of these keys."""

    def output(*cmd: str | Path) -> str:
        return subprocess.run(cmd, check=True, text=True, stdout=subprocess.PIPE).stdout

    monkeypatch.setenv("SEPT_AGE_KEY", output("age-keygen", "-pq"))
    host_key = temporary_home / "ssh_host_ed25519_key"
    output("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", host_key)
    public_key = " ".join(host_key.with_suffix(".pub").read_text().split()[:2])

    config = flake.machines["my-machine"] = create_test_machine_config()
    generator = config["sept"]["vars"]["generators"]["my-generator"]
    generator["files"]["my-secret"]["secret"] = True
    generator["script"] = 'echo -n hello > "$out"/my-secret'
    flake.refresh()
    monkeypatch.chdir(flake.path)
    option = ["--flake", str(flake.path)]

    cli.run(["vars", "keygen", *option, "--user", "admin", "--no-interactive"])
    # As ssh-keyscan prints it
    scanned = f"server.example.com {public_key}\n"
    cli.run(["vars", "add-machine-key", *option, "my-machine", scanned])
    key_file = flake.path / "age/machines/my-machine/key.json"
    assert json.loads(key_file.read_text()) == [
        {"publickey": public_key, "type": "age"}
    ]

    cli.run(["vars", "generate", *option, "my-machine"])
    secret = flake.path / "vars/per-machine/my-machine/my-generator/my-secret"
    assert decrypt_secret(secret, []) == b"hello"
    assert output("age", "-d", "-i", host_key, secret / "secret.machines") == "hello"

    # A file that does not belong to the recorded keys is noticed and replaced
    (secret / "secret.machines").write_text("from a bad merge")
    with pytest.raises(SystemExit):
        cli.run(["vars", "check", *option, "my-machine"])
    cli.run(["vars", "fix", *option, "my-machine"])
    assert output("age", "-d", "-i", host_key, secret / "secret.machines") == "hello"
