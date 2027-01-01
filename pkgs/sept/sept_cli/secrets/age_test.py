import shlex
import sys
from pathlib import Path

import pytest
from sept_lib.errors import SeptError

from sept_cli.secrets.age import (
    AgeKey,
    KeyType,
    Recipients,
    decrypt_file,
    encrypt_file,
    ensure_admin_public_keys,
    get_public_age_keys,
    load_admin_identity,
    maybe_get_admin_public_keys,
    write_keys,
)
from sept_cli.tests.age_keys import KeyPair


@pytest.fixture(autouse=True)
def no_keys(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name in ("SEPT_AGE_KEY", "SEPT_AGE_KEY_FILE", "SEPT_AGE_KEY_CMD"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))


def python(code: str) -> str:
    return shlex.join([sys.executable, "-c", code])


def test_key_command(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, age_keys: list[KeyPair]
) -> None:
    key = age_keys[0]
    runs = tmp_path / "runs"
    monkeypatch.setenv(
        "SEPT_AGE_KEY_CMD",
        python(f"open({str(runs)!r}, 'a').write('x'); print({key.privkey!r})"),
    )
    found = maybe_get_admin_public_keys()
    assert found is not None
    assert [k.pubkey for k in found] == [key.pubkey]

    encrypt_file(tmp_path / "secret", b"hello", Recipients(frozenset(found)), [])
    assert decrypt_file(tmp_path / "secret/secret", []) == b"hello"
    assert runs.read_text() == "x", "the command should only run once"


@pytest.mark.parametrize("code", ["print('private'); exit('no key')", "pass"])
def test_key_command_fails(monkeypatch: pytest.MonkeyPatch, code: str) -> None:
    monkeypatch.setenv("SEPT_AGE_KEY_CMD", python(code))
    with pytest.raises(SeptError, match="did not print a key") as error:
        load_admin_identity()
    assert error.value.description == ("no key" if "no key" in code else None)


def test_key_command_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SEPT_AGE_KEY_CMD", "no-such-command-for-sept")
    with pytest.raises(SeptError, match="Could not run SEPT_AGE_KEY_CMD"):
        load_admin_identity()


def test_order(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def source() -> str | None:
        identity = load_admin_identity()
        return identity.source if identity else None

    assert source() is None
    default = tmp_path / "config/sept/age/keys.txt"
    default.parent.mkdir(parents=True)
    default.write_text("default")
    assert source() == str(default)
    monkeypatch.setenv("SEPT_AGE_KEY_CMD", "echo command")
    assert source() == "SEPT_AGE_KEY_CMD"
    monkeypatch.setenv("SEPT_AGE_KEY_FILE", str(default))
    assert source() == str(default)
    monkeypatch.setenv("SEPT_AGE_KEY", "key")
    assert source() == "SEPT_AGE_KEY"


def test_key_command_prints_several(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, age_keys: list[KeyPair]
) -> None:
    """A token can have other keys, and several tokens can be plugged in."""
    other, first, second, absent, *_ = age_keys
    printed = "\n\n".join(f"# Slot\n{key.privkey}" for key in (other, first, second))
    monkeypatch.setenv("SEPT_AGE_KEY_CMD", python(f"print({printed!r})"))

    registered = {
        AgeKey(key.pubkey, "", KeyType.AGE, "test") for key in (first, second, absent)
    }
    write_keys(tmp_path / "age/users/admin", registered, overwrite=False)

    # The user is found, with the key that is not there and without the other one
    found = ensure_admin_public_keys(tmp_path)
    assert found == registered
    assert {key.username for key in found} == {"admin"}

    for key in (first, second):
        recipients = Recipients(frozenset(k for k in found if k.pubkey == key.pubkey))
        encrypt_file(tmp_path / "secret", b"hello", recipients, [])
        assert decrypt_file(tmp_path / "secret/secret", []) == b"hello"


def test_public_keys_of_several_plugin_identities() -> None:
    printed = """\
#       Serial: 1, Slot: 1
#    Recipient: age1tagpq1aaa
AGE-PLUGIN-YUBIKEY-1AAA

#       Serial: 1, Slot: 2
#    Recipient: age1tagpq1bbb
AGE-PLUGIN-YUBIKEY-1BBB


#       Serial: 2, Slot: 1
#    Recipient: age1yubikey1ccc
AGE-PLUGIN-YUBIKEY-1CCC
"""
    assert get_public_age_keys(printed) == {
        "age1tagpq1aaa",
        "age1tagpq1bbb",
        "age1yubikey1ccc",
    }
