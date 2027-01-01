#!/usr/bin/env python3
"""Convert the secrets of a flake from the sops backend of Sept to age files.

Run it in the directory with `sops/` and `vars/`. It needs sops, age and the
plugins of your keys in PATH, and finds your private key as sops does.

A machine that decrypts with its SSH host key has the age form of it registered,
which age does not match with the SSH key. So pass a file with the SSH keys, one
"MACHINE ssh-ed25519 AAAA..." per line. Each must be the key that is registered
now, so they may come from ssh-keyscan.

Nothing is written until everything was decrypted and encrypted again. Nothing is
committed either: review the result with git.
"""

import argparse
import base64
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

P = 2**255 - 19
BECH32 = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"


def bech32(prefix: str, data: bytes) -> str:
    bits = int.from_bytes(data) << (-len(data) * 8 % 5)
    count = -(-len(data) * 8 // 5)
    words = [bits >> 5 * i & 31 for i in reversed(range(count))]

    check = 1
    expanded = [ord(c) >> 5 for c in prefix] + [0] + [ord(c) & 31 for c in prefix]
    for word in [*expanded, *words, *[0] * 6]:
        top = check >> 25
        check = (check & 0x1FFFFFF) << 5 ^ word
        for i, generator in enumerate(
            (0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)
        ):
            if top >> i & 1:
                check ^= generator
    check ^= 1
    words += [check >> 5 * i & 31 for i in reversed(range(6))]
    return prefix + "1" + "".join(BECH32[word] for word in words)


def ssh_to_age(key: str) -> str:
    """Convert an Ed25519 SSH key as ssh-to-age does."""
    blob = base64.b64decode(key.split()[1], validate=True)
    header = b"\0\0\0\x0bssh-ed25519\0\0\0\x20"
    if len(blob) != len(header) + 32 or not blob.startswith(header):
        sys.exit(f"Not an Ed25519 SSH key: {key}")
    y = int.from_bytes(blob[len(header) :], "little") & (1 << 255) - 1
    u = (1 + y) * pow(1 - y, -1, P) % P
    return bech32("age", u.to_bytes(32, "little"))


def read_host_keys(path: Path | None) -> dict[str, str]:
    keys = {}
    for line in path.read_text().splitlines() if path else []:
        words = line.split()
        if words and not words[0].startswith("#"):
            if len(words) < 3 or words[1] != "ssh-ed25519":  # noqa: PLR2004
                sys.exit(f"Expected 'MACHINE ssh-ed25519 KEY', got: {line}")
            keys[words[0]] = f"{words[1]} {words[2]}"
    return keys


def read_keys(path: Path) -> list[str]:
    keys = json.loads((path / "key.json").read_text())
    return [key["publickey"] for key in (keys if isinstance(keys, list) else [keys])]


def encrypt(content: bytes, recipients: list[str]) -> bytes:
    args = [arg for recipient in recipients for arg in ("--recipient", recipient)]
    result = subprocess.run(
        ["age", "--encrypt", "--armor", *args],
        input=content,
        capture_output=True,
        check=False,
    )
    if result.returncode:
        sys.exit(f"age failed:\n{result.stderr.decode()}")
    return result.stdout


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--host-keys", type=Path, metavar="FILE")
    host_keys = read_host_keys(parser.parse_args().host_keys)

    old, new = Path("sops"), Path("age")
    if not old.is_dir() or new.exists():
        sys.exit("Expected a directory `sops` and none named `age`")

    # The public keys of each group, with the host keys in their new form
    keys: dict[str, dict[str, list[str]]] = {"users": {}, "machines": {}}
    for group, members in keys.items():
        for member in sorted((old / group).glob("*/key.json")):
            members[member.parent.name] = read_keys(member.parent)
    for name, current in keys["machines"].items():
        if name in host_keys:
            if current != [ssh_to_age(host_keys[name])]:
                sys.exit(f"{name}: this SSH key is not the one that is registered now")
            keys["machines"][name] = [host_keys[name]]
        elif not (old / "secrets" / f"{name}-age.key/secret").exists():
            sys.exit(f"{name} decrypts with a key of its own: pass its SSH host key")

    secrets = sorted(
        path
        for root in (Path("vars"), old / "secrets")
        for path in root.rglob("secret")
        if path.is_file() and path.parent.name not in ("users", "machines")
    )
    files: dict[Path, dict[str, bytes]] = {}
    for number, path in enumerate(secrets, 1):
        print(f"[{number}/{len(secrets)}] {path.parent}", file=sys.stderr)
        # stderr and the terminal are left to the plugins
        content = subprocess.run(
            [
                "sops",
                "decrypt",
                "--input-type",
                "json",
                "--output-type",
                "binary",
                path,
            ],
            stdout=subprocess.PIPE,
            check=True,
        ).stdout
        manifest = {}
        files[path.parent] = {}
        for name, group in (("secret.machines", "machines"), ("secret", "users")):
            recipients = sorted(
                {
                    key
                    for link in (path.parent / group).glob("*")
                    for key in keys[group][link.name]
                }
            )
            if not recipients:
                if group == "users":
                    sys.exit(f"{path} has no users")
                continue
            data = encrypt(content, recipients)
            files[path.parent][name] = data
            manifest[name] = {
                "recipients": recipients,
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        files[path.parent]["recipients.json"] = (
            json.dumps(manifest, indent=2) + "\n"
        ).encode()

    for directory, contents in files.items():
        for name, data in contents.items():
            (directory / name).write_bytes(data)
    for name in host_keys.keys() & keys["machines"].keys():
        (old / "machines" / name / "key.json").write_text(
            json.dumps([{"publickey": host_keys[name], "type": "age"}], indent=2)
        )
    old.rename(new)
    for directory in files:
        moved = (
            new / directory.relative_to(old)
            if directory.is_relative_to(old)
            else directory
        )
        for group in ("users", "machines"):
            for link in (moved / group).glob("*"):
                link.unlink()
                link.symlink_to(os.path.relpath(new / group / link.name, link.parent))
    print(f"Converted {len(files)} secrets. Review and commit the changes.")


if __name__ == "__main__":
    main()
