import logging

from . import sops
from .sops import (
    default_admin_private_key_path,
    generate_private_key,
)

log = logging.getLogger(__name__)


def generate_key() -> sops.SopsKey:
    """Generate a new age key and return it as a SopsKey.

    This function does not check if the key already exists.
    It will generate a new key every time it is called.

    Use 'check_key_exists' to check if a key already exists.
    Before calling this function if you dont want to generate a new key.
    """
    path = default_admin_private_key_path()
    # Generate in memory to avoid overwriting the existing key file.
    private_key, pub_key = generate_private_key()
    # Append the new key to the identity file
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.touch(mode=0o600)
    with path.open("a") as f:
        f.write(f"# public key: {pub_key}\n{private_key}\n")
    log.info(
        f"Generated age private key at '{path}' for your user.\nPlease back it up on a secure location or you will lose access to your secrets.",
    )
    return sops.SopsKey(
        pub_key,
        username="",
        key_type=sops.KeyType.AGE,
        source=str(path),
    )
