# Encryption Keys

Secret [vars](../intro-to-vars.md) are encrypted with [sops](https://github.com/getsops/sops) and [age](https://github.com/FiloSottile/age). [sops-nix](https://github.com/Mic92/sops-nix) decrypts them on the machine.

Each secret is encrypted for two kinds of keys:

- **Users** can read and change every secret. Their public keys are in `sops/users/<name>/key.json`.
- **Machines** can read the secrets deployed to them. Their public keys are in `sops/machines/<name>/key.json`.

## Create Your Key

```bash
sept vars keygen
```

This looks for an age key in `$SOPS_AGE_KEY`, `$SOPS_AGE_KEY_FILE` and the `keys.txt` of sops, and generates one if there is none. It then adds the public key to `sops/users/<name>/`, where `<name>` is your login name unless you pass `--user`.

The file is `~/.config/sops/age/keys.txt` on Linux and `~/Library/Application Support/sops/age/keys.txt` on macOS.

> [!WARNING]
> Back up the private key. Without it you cannot read your secrets.

For keys on a hardware token, see [Age Plugins](age-plugins.md).

## Add Your Public Key(s)

`key.json` is a list, so a user can have several keys:

`sops/users/alice/key.json`:

```json
[
  { "publickey": "age1hrrc...", "type": "age" },
  { "publickey": "age13kh4...", "type": "age" }
]
```

To add another user, create `sops/users/<name>/key.json`. After changing any key, encrypt the secrets again:

```bash
sept vars fix
```

> [!IMPORTANT]
> A removed key can still decrypt old versions in the git history. Regenerate the secrets that it could read.

## Machine Keys

Sept generates a key for a machine when it first needs one. The private half is stored in `sops/secrets/<machine>-age.key/`, encrypted for the users, and uploaded when you deploy.

To use the SSH host key of the machine instead, add its age form before generating vars:

```bash
sept vars add-machine-key my-machine \
  "$(ssh-keyscan -t ed25519 server.example.com | nix run nixpkgs#ssh-to-age)"
```

If the host key changes, run this again with `--force`. It also encrypts the secrets of the machine for the new key.
