import dataclasses
from collections.abc import Iterable
from pathlib import Path

import pytest
from sept_cli.secrets.age import get_recipients
from sept_cli.secrets.folders import age_secrets_folder
from sept_cli.tests.helpers import cli


@dataclasses.dataclass(frozen=True)
class KeyPair:
    pubkey: str
    privkey: str


class AgeSetup:
    """Hold a list of key pairs and create an "admin" user in the sept.

    The first key in the list is used as the admin key and
    the private part of the key is exposed in the
    `SEPT_AGE_KEY` environment variable, the others can
    be used to add machines or other users.
    """

    def __init__(self, keys: list[KeyPair]) -> None:
        self.keys = keys
        self.user = "admin"

    def init(self, flake_path: Path) -> None:
        cli.run(
            [
                "vars",
                "keygen",
                "--flake",
                str(flake_path),
                "--user",
                self.user,
                "--no-interactive",
            ],
        )


KEYS = [
    KeyPair(
        "age1dhwqzkah943xzc34tc3dlmfayyevcmdmxzjezdgdy33euxwf59vsp3vk3c",
        "AGE-SECRET-KEY-1KF8E3SR3TTGL6M476SKF7EEMR4H9NF7ZWYSLJUAK8JX276JC7KUSSURKFK",
    ),
    KeyPair(
        "age14tva0txcrl0zes05x7gkx56qd6wd9q3nwecjac74xxzz4l47r44sv3fz62",
        "AGE-SECRET-KEY-1U5ENXZQAY62NC78Y2WC0SEGRRMAEEKH79EYY5TH4GPFWJKEAY0USZ6X7YQ",
    ),
    KeyPair(
        "age1dhuh9xtefhgpr2sjjf7gmp9q2pr37z92rv4wsadxuqdx48989g7qj552qp",
        "AGE-SECRET-KEY-169N3FT32VNYQ9WYJMLUSVTMA0TTZGVJF7YZWS8AHTWJ5RR9VGR7QCD8SKF",
    ),
    KeyPair(
        "age1n58rxm8y6h9prmwn0qk7nggfsu9f9j4u35dxg7akpkjd5vgsavssfzmq9y",
        "AGE-SECRET-KEY-1YU2JVE445KT6S8UN3403NHH6EZU404RMEH9RTME9SPWXWMLJS0LQM5NWM7",
    ),
    KeyPair(
        "age1eyyhln9g3cdwtrwpckugvqgtf5p8ugt0426sw38ra3wkc0t4rfhslq7txv",
        "AGE-SECRET-KEY-1567QKA63Y9P62SHF5TCHVCT5GZX2LZ8NS0E9RKA2QHDA662SF5LQ2VJJYX",
    ),
    KeyPair(
        "age1e9ufa6wrsr5danka50qp0np0832uz7jca7s00wyeg2nt3aqnvaks7p4jfr",
        "AGE-SECRET-KEY-1Z89SHU9KAF709TTAZDARUWKC7H9TPZW4L8A2PVYSYAF7QVLCNQZQZ07U5J",
    ),
]


@pytest.fixture
def age_keys() -> list[KeyPair]:
    return KEYS


@pytest.fixture
def age_setup(
    monkeypatch: pytest.MonkeyPatch,
) -> AgeSetup:
    monkeypatch.setenv("SEPT_AGE_KEY", KEYS[0].privkey)
    return AgeSetup(KEYS)


def assert_secrets_file_recipients(
    flake_path: Path,
    secret_name: str,
    expected_age_recipients_keypairs: Iterable["KeyPair"],
    err_msg: str | None = None,
) -> None:
    """Check whom a secret in `age/secrets` is encrypted for."""
    recipients = get_recipients(age_secrets_folder(flake_path) / secret_name)
    actual = {key.pubkey for key in recipients.users | recipients.machines}
    assert actual == {pair.pubkey for pair in expected_age_recipients_keypairs}, err_msg
