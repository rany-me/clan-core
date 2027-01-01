# Encryption Keys

Secret [vars](../intro-to-vars.md) are encrypted with [age](https://github.com/FiloSottile/age). The machine decrypts them when it boots and when you deploy.

Each secret is encrypted for two kinds of keys:

- **Users** can read and change every secret. Their public keys are in `age/users/<name>/key.json`.
- **Machines** can read the secrets deployed to them. Their public keys are in `age/machines/<name>/key.json`.

The directory of a secret holds:

- `secret`, encrypted for the users
- `secret.machines`, encrypted for the machines. It is missing if the secret is not deployed.
- `recipients.json`, which records the keys of both files, as an age file does not reveal them

There are two files because age refuses to encrypt one for both post-quantum and classic keys. Users can have post-quantum keys, for example on a YubiKey, but an SSH host key is always classic. A deployed secret is therefore only as safe from quantum computers as the key of its machine.

## Create Your Key

```bash
sept vars keygen
```

This uses your age key, and generates one if there is none. Sept takes the key from the first of these that is set:

1. `$SEPT_AGE_KEY`, the key itself
2. `$SEPT_AGE_KEY_FILE`, a file with it
3. `$SEPT_AGE_KEY_CMD`, a command that prints it, for example from a password manager. It only runs when the key is needed. It is not run in a shell.
4. `keys.txt`

It then adds the public key to `age/users/<name>/`, where `<name>` is your login name unless you pass `--user`.

The file is `~/.config/sept/age/keys.txt` on Linux and `~/Library/Application Support/sept/age/keys.txt` on macOS.

> [!WARNING]
> Back up the private key. Without it you cannot read your secrets.

For keys on a hardware token, see [Age Plugins](age-plugins.md).

## Add Your Public Key(s)

`key.json` is a list, so a user can have several keys:

`age/users/alice/key.json`:

```json
[
  { "publickey": "age1hrrc...", "type": "age" },
  { "publickey": "age13kh4...", "type": "age" }
]
```

To add another user, create `age/users/<name>/key.json`. After changing any key, encrypt the secrets again:

```bash
sept vars fix
```

> [!IMPORTANT]
> A removed key can still decrypt old versions in the git history. Regenerate the secrets that it could read.

## Machine Keys

Sept generates a key for a machine when it first needs one. The private half is stored in `age/secrets/<machine>-age.key/`, encrypted for the users, and uploaded when you deploy.

To use the SSH host key of the machine instead, add it before generating vars:

```bash
sept vars add-machine-key my-machine \
  "$(ssh-keyscan -t ed25519 server.example.com)"
```

`ssh-keyscan` does not verify the host. Compare the key with `/etc/ssh/ssh_host_ed25519_key.pub` on the machine if you do not trust the network.

Machines decrypt with the keys in `sept.vars.age.identityPaths`, which has the Ed25519 host keys of OpenSSH by default.

If the host key changes, run this again with `--force`. It also encrypts the secrets of the machine for the new key.
