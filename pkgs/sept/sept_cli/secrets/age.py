import dataclasses
import enum
import functools
import hashlib
import json
import logging
import os
import re
import shlex
import subprocess
from collections.abc import Iterable
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from sept_lib.cmd import Log, RunOpts, run
from sept_lib.dirs import runtime_deps_flake, user_config_dir
from sept_lib.docs import guides_url
from sept_lib.errors import SeptError
from sept_lib.flake import Flake
from sept_lib.nix import nix_command, nix_shell
from sept_lib.nix_selectors import secrets_age_plugins

from .folders import age_users_folder

AGE_RECIPIENT_REGEX = re.compile(r"^.*((age1|ssh-(rsa|ed25519) ).*?)(\s|$)")

log = logging.getLogger(__name__)


class KeyType(enum.Enum):
    AGE = enum.auto()

    def __str__(self) -> str:
        return self.name

    @classmethod
    def validate(cls, value: str | None) -> "KeyType | None":
        if value:
            return cls.__members__.get(value.upper())
        return None

    def collect_public_keys(self) -> list["AgeKey"]:
        identity = load_admin_identity()
        if identity is None:
            return []
        try:
            public_keys = get_public_age_keys(identity.content)
        except SeptError as e:
            msg = f"Failed to read age keys from {identity.source}"
            raise SeptError(msg) from e
        for public_key in public_keys:
            log.debug(f"Found age public key in {identity.source}: {public_key}")
        return [
            AgeKey(pubkey=key, username="", key_type=self, source=identity.source)
            for key in public_keys
        ]


@dataclasses.dataclass(frozen=True)
class AdminIdentity:
    """The private keys of the admin, or what a plugin needs to find them."""

    content: str = dataclasses.field(repr=False)
    source: str


@functools.cache
def _run_key_command(command: str) -> str:
    """Return what the command prints. It runs once, as it may ask for a touch."""
    try:
        result = run(
            shlex.split(command),
            RunOpts(
                # Not part of an error either, as the output is secret
                check=False,
                log=Log.NONE,
                needs_user_terminal=True,
            ),
        )
    except (OSError, ValueError) as e:
        msg = f"Could not run SEPT_AGE_KEY_CMD: {e}"
        raise SeptError(msg) from e
    if result.returncode != 0 or not result.stdout.strip():
        msg = f"SEPT_AGE_KEY_CMD did not print a key: {command}"
        raise SeptError(msg, description=result.stderr.strip() or None)
    return result.stdout


def load_admin_identity() -> AdminIdentity | None:
    """Find the private keys of the admin. The first source that is set counts."""
    if keys := os.environ.get("SEPT_AGE_KEY"):
        return AdminIdentity(keys, "SEPT_AGE_KEY")
    if not os.environ.get("SEPT_AGE_KEY_FILE") and (
        command := os.environ.get("SEPT_AGE_KEY_CMD")
    ):
        return AdminIdentity(_run_key_command(command), "SEPT_AGE_KEY_CMD")

    path = default_admin_private_key_path()
    try:
        return AdminIdentity(path.read_text(), str(path))
    except FileNotFoundError:
        return None
    except OSError as e:
        log.warning(f"Could not read age keys from {path}", exc_info=e)
        return None


@dataclasses.dataclass(frozen=True, order=True)
class AgeKey:
    pubkey: str
    # Two AgeKey are considered equal even
    # if they don't have the same username:
    username: str = dataclasses.field(compare=False)
    key_type: KeyType
    source: str = dataclasses.field(compare=False)

    def as_dict(self) -> dict[str, str]:
        return {
            "publickey": self.pubkey,
            "username": self.username,
            "type": self.key_type.name.lower(),
            "source": self.source,
        }

    def __str__(self) -> str:
        return f"({self.key_type.name}) {self.pubkey} (source: {self.source})"

    @classmethod
    def load_dir(cls, folder: Path) -> set["AgeKey"]:
        """Load from the file named `keys.json` in the given directory."""
        return read_keys(folder)

    @classmethod
    def collect_public_keys(cls) -> list["AgeKey"]:
        result = []
        for key_type in KeyType:
            result.extend(key_type.collect_public_keys())
        return result


@dataclasses.dataclass(frozen=True)
class Recipients:
    """The keys a secret is encrypted for.

    The two groups get a file each. age refuses to encrypt one file for both
    post-quantum and classic keys, and while users may have either, the SSH host
    key of a machine is always classic.
    """

    users: frozenset[AgeKey] = frozenset()
    machines: frozenset[AgeKey] = frozenset()

    def __sub__(self, other: "Recipients") -> set[AgeKey]:
        """Keys that are missing from the same group of the other."""
        return {*(self.users - other.users), *(self.machines - other.machines)}


# In the directory of a secret:
USERS_FILE = "secret"
MACHINES_FILE = "secret.machines"
# age files do not reveal whom they are encrypted for
RECIPIENTS_FILE = "recipients.json"


def load_age_plugins(flake: Flake) -> list[str]:
    result = flake.select(secrets_age_plugins())
    plugins = result["secrets"]["age"]["plugins"]
    if plugins == {}:
        plugins = []

    if isinstance(plugins, list):
        return plugins

    msg = f"Expected a list of age plugins but {type(plugins)!r} was provided"
    raise SeptError(msg)


def age_run(args: list[str], age_plugins: list[str], opts: RunOpts) -> bytes:
    """Run age with the plugins on its PATH."""
    # Separate nixpkgs packages from flake references
    nixpkgs_plugins = [p for p in age_plugins if "#" not in p]
    flake_refs = [p for p in age_plugins if "#" in p]

    cmd = nix_shell(["age", *nixpkgs_plugins], ["age", *args])

    # Wrap with nix shell for flake refs if needed
    if flake_refs and not os.environ.get("IN_NIX_SANDBOX"):
        cmd = [
            *nix_command(["shell", "--inputs-from", str(runtime_deps_flake())]),
            *flake_refs,
            "-c",
            *cmd,
        ]
    return run(cmd, opts).stdout_raw


def get_public_age_keys(contents: str) -> set[str]:
    # we use a set as it's possible we may detect the same key twice, once in a `# comment` and once by recovering it
    # from AGE-SECRET-KEY
    keys: set[str] = set()
    recipient: str | None = None

    for line_number, line in enumerate(contents.splitlines()):
        match = AGE_RECIPIENT_REGEX.match(line)

        if match:
            recipient = match[1]
            if not recipient:
                msg = (
                    f"Empty or invalid recipient on line {line_number}. "
                    "Expected a valid `# recipient: age1...` comment or a recognized recipient format."
                )
                raise SeptError(msg)

            keys.add(recipient)

        if line.startswith("#"):
            continue

        if line.startswith("AGE-PLUGIN-"):
            if not recipient:
                msg = f"Did you forget to precede line {line_number} with it's corresponding `# recipient: age1xxxxxxxx` entry?"
                raise SeptError(msg)

            # reset recipient
            recipient = None

        if line.startswith("AGE-SECRET-KEY-"):
            try:
                keys.add(get_public_age_key_from_private_key(line))
            except Exception as e:
                msg = "Failed to get public key for age private key. Is the key malformed?"
                raise SeptError(msg) from e

            # reset recipient
            recipient = None

    return keys


def get_public_age_key_from_private_key(privkey: str) -> str:
    cmd = nix_shell(["age"], ["age-keygen", "-y"])

    error_msg = "Failed to get public key for age private key. Is the key malformed?"
    res = run(
        cmd,
        RunOpts(input=privkey.encode(), error_msg=error_msg, sensitive_input=True),
    )
    return res.stdout.rstrip(os.linesep).rstrip()


def generate_private_key(out_file: Path | None = None) -> tuple[str, str]:
    cmd = nix_shell(["age"], ["age-keygen"])
    try:
        proc = run(cmd)
        res = proc.stdout.strip()
        pubkey = None
        private_key = None
        for line in res.splitlines():
            if line.startswith("# public key:"):
                pubkey = line.split(":")[1].strip()
            if not line.startswith("#"):
                private_key = line
        if not pubkey:
            msg = "Could not find public key in age-keygen output"
            raise SeptError(msg)
        if not private_key:
            msg = "Could not find private key in age-keygen output"
            raise SeptError(msg)
        if out_file:
            out_file.parent.mkdir(parents=True, exist_ok=True)
            out_file.touch(mode=0o600)
            out_file.write_text(res)
    except subprocess.CalledProcessError as e:
        msg = "Failed to generate private age key"
        raise SeptError(msg) from e
    else:
        return private_key, pubkey


def maybe_get_user(flake_dir: Path, keys: set[AgeKey]) -> set[AgeKey] | None:
    folder = age_users_folder(flake_dir)

    if folder.exists():
        for user in folder.iterdir():
            if not (user / "key.json").exists():
                continue

            user_keys = read_keys(user)
            if len(keys.intersection(user_keys)):
                return {
                    AgeKey(key.pubkey, user.name, key.key_type, key.source)
                    for key in user_keys
                }

    return None


def default_admin_private_key_path() -> Path:
    raw_path = os.environ.get("SEPT_AGE_KEY_FILE")
    if raw_path:
        return Path(raw_path)
    return user_config_dir() / "sept" / "age" / "keys.txt"


def maybe_get_admin_public_keys() -> list[AgeKey] | None:
    keyring = AgeKey.collect_public_keys()

    if len(keyring) == 0:
        return None

    return keyring


def ensure_admin_public_keys(flake_dir: Path) -> set[AgeKey]:
    keys = maybe_get_admin_public_keys()

    if not keys:
        msg = "No age key found. Please generate one with `sept vars keygen`."
        raise SeptError(msg)

    user_keys = maybe_get_user(flake_dir, set(keys))

    if not user_keys:
        msg = (
            f"We could not figure out which Sept secrets user you are with the age keys we found:\n"
            f"- {'\n- '.join(f'{key.key_type.name.lower()}: {key.pubkey}' for key in keys)}\n\n"
            f"Please ensure you have created a Sept secrets user and added one of your age keys\n"
            f"to that user.\n"
            f"For more information, see: {guides_url('guides/vars/age/secrets#add-your-public-keys')}"
        )
        raise SeptError(msg)

    return user_keys


def update_keys(
    secret_path: Path,
    recipients: Recipients,
    age_plugins: list[str],
) -> list[Path]:
    """Encrypt a secret again if it is not encrypted for exactly these keys."""
    if get_recipients(secret_path) == recipients:
        return []
    content = decrypt_file(secret_path / USERS_FILE, age_plugins)
    return encrypt_file(secret_path, content, recipients, age_plugins)


def _encrypt(content: bytes, keys: Iterable[AgeKey], age_plugins: list[str]) -> bytes:
    # Armored, as git and its diffs handle text better
    args = ["--encrypt", "--armor"]
    for key in sorted(keys):
        args.extend(["--recipient", key.pubkey])
    # Not logged: age warns about every file for a classic key
    opts = RunOpts(
        input=content,
        sensitive_input=True,
        log=Log.NONE,
        error_msg="Could not encrypt the secret",
    )
    return age_run(args, age_plugins, opts)


def _write_atomic(path: Path, content: bytes) -> None:
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(content)
    tmp_path = Path(tmp.name)
    tmp_path.chmod(0o644)
    tmp_path.rename(path)


def encrypt_file(
    secret_path: Path,
    content: bytes,
    recipients: Recipients,
    age_plugins: list[str],
) -> list[Path]:
    """Write the files of a secret and return the ones that changed."""
    if not recipients.users:
        msg = f"Cannot encrypt {secret_path}: no user could decrypt it"
        raise SeptError(msg)

    # Encrypt everything before replacing anything
    files: dict[str, bytes] = {}
    manifest = {}
    for name, keys in (
        (MACHINES_FILE, recipients.machines),
        (USERS_FILE, recipients.users),
    ):
        if not keys:
            continue
        files[name] = _encrypt(content, keys, age_plugins)
        manifest[name] = {
            "recipients": sorted(key.pubkey for key in keys),
            "sha256": hashlib.sha256(files[name]).hexdigest(),
        }
    files[RECIPIENTS_FILE] = (json.dumps(manifest, indent=2) + "\n").encode()

    secret_path.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        _write_atomic(secret_path / name, data)
    changed = [secret_path / name for name in files]

    machines_file = secret_path / MACHINES_FILE
    if not recipients.machines and machines_file.exists():
        machines_file.unlink()
        changed.append(machines_file)
    return changed


def decrypt_file(path: Path, age_plugins: list[str]) -> bytes:
    """Decrypt a file with the private keys of the admin."""
    identity = load_admin_identity()
    if identity is None:
        msg = f"Could not decrypt {path}: no age key found"
        raise SeptError(msg)
    opts = RunOpts(
        input=identity.content.encode(),
        sensitive_input=True,
        error_msg=f"Could not decrypt {path}",
        # Plugins ask for a PIN on the terminal
        needs_user_terminal=True,
    )
    return age_run(["--decrypt", "--identity", "-", str(path)], age_plugins, opts)


def get_recipients(secret_path: Path) -> Recipients:
    """Read which keys a secret is encrypted for.

    A file that is not the one that was recorded, say after a bad merge, counts
    as encrypted for nobody. So `sept vars fix` writes it again.
    """
    try:
        manifest = json.loads((secret_path / RECIPIENTS_FILE).read_text())
    except FileNotFoundError:
        return Recipients()
    except json.JSONDecodeError as e:
        msg = f"Failed to decode {secret_path / RECIPIENTS_FILE}: {e}"
        raise SeptError(msg) from e

    def read(name: str) -> frozenset[AgeKey]:
        path = secret_path / name
        entry = manifest.get(name)
        if (
            entry is None
            or not path.exists()
            or hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]
        ):
            return frozenset()
        return frozenset(
            AgeKey(key, username="", key_type=KeyType.AGE, source=RECIPIENTS_FILE)
            for key in entry["recipients"]
        )

    return Recipients(users=read(USERS_FILE), machines=read(MACHINES_FILE))


def write_key(path: Path, key: AgeKey, overwrite: bool) -> None:
    return write_keys(path, [key], overwrite)


def write_keys(path: Path, keys: Iterable[AgeKey], overwrite: bool) -> None:
    path.mkdir(parents=True, exist_ok=True)
    try:
        flags = os.O_CREAT | os.O_WRONLY | os.O_TRUNC
        if not overwrite:
            flags |= os.O_EXCL
        fd = os.open(path / "key.json", flags)
    except FileExistsError:
        msg = f"{path.name} already exists in {path}. Use --force to overwrite."
        raise SeptError(msg) from None
    with os.fdopen(fd, "w") as f:
        contents = [
            {"publickey": key.pubkey, "type": key.key_type.name.lower()}
            for key in sorted(keys)
        ]
        json.dump(contents, f, indent=2)


def parse_key(key: Any) -> AgeKey:
    if not isinstance(key, dict):
        msg = f"Expected a dict but {type(key)!r} was provided"
        raise SeptError(msg)
    key_type = KeyType.validate(key.get("type"))
    if key_type is None:
        msg = f'Invalid key type in {key}: "{key_type}" (expected one of {", ".join(KeyType.__members__.keys())}).'
        raise SeptError(msg)
    publickey = key.get("publickey")
    if not publickey:
        msg = f"{key} does not contain a public key"
        raise SeptError(msg)
    return AgeKey(publickey, "", key_type, "key_file")


def read_keys(path: Path) -> set[AgeKey]:
    with Path(path / "key.json").open() as f:
        try:
            keys = json.load(f)
        except json.JSONDecodeError as e:
            msg = f"Failed to decode {path.name}: {e}"
            raise SeptError(msg) from e

    if isinstance(keys, dict):
        return {parse_key(keys)}
    if isinstance(keys, list):
        return set(map(parse_key, keys))
    msg = f"Expected a dict or array but {type(keys)!r} was provided"
    raise SeptError(msg)
