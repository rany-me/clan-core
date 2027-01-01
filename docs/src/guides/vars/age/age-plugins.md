# Age Plugins

## Using Age Plugins with Sept Vars

This guide explains how to set up YubiKey and other plugins for `sept vars` secrets.

By default the `sept vars` subcommand uses the `age` encryption tool, which supports various plugins.

---

### Supported Age Plugins

Below is a [list of popular `age` plugins](https://github.com/FiloSottile/awesome-age?tab=readme-ov-file#plugins) you can use with Sept. (Last updated: **September 12, 2025**)

- ⭐️ [**age-plugin-yubikey**](https://github.com/str4d/age-plugin-yubikey): YubiKey (and other PIV tokens) plugin.
- [**age-plugin-se**](https://github.com/remko/age-plugin-se): Apple Secure Enclave plugin.
- 🧪 [**age-plugin-tpm**](https://github.com/Foxboron/age-plugin-tpm): TPM 2.0 plugin.
- 🧪 [**age-plugin-tkey**](https://github.com/quite/age-plugin-tkey): Tillitis TKey plugin.
  [**age-plugin-trezor**](https://github.com/romanz/trezor-agent/blob/master/doc/README-age.md): Hardware wallet plugin (TREZOR, Ledger, etc.).
- 🧪 [**age-plugin-sntrup761x25519**](https://github.com/keisentraut/age-plugin-sntrup761x25519): Post-quantum hybrid plugin (NTRU Prime + X25519).
- 🧪 [**age-plugin-fido**](https://github.com/riastradh/age-plugin-fido): Prototype symmetric encryption plugin for FIDO2 keys.
- 🧪 [**age-plugin-fido2-hmac**](https://github.com/olastor/age-plugin-fido2-hmac): FIDO2 plugin with PIN support.
- 🧪 [**age-plugin-sss**](https://github.com/olastor/age-plugin-sss): Shamir's Secret Sharing (SSS) plugin.
- 🧪 [**age-plugin-amnesia**](https://github.com/cedws/amnesia/blob/master/README.md#age-plugin-experimental): Adds Q&A-based identity wrapping.

> **Note:** Plugins marked with 🧪 are experimental. Plugins marked with ⭐️ are official.

---

### Using Plugin-Generated Keys

If you want to use `fido2 tokens` to encrypt your secret instead of the normal age secret key then you need to prefix your age secret key with the corresponding plugin name. In our case we want to use the `age-plugin-fido2-hmac` plugin so we replace `AGE-SECRET-KEY` with `AGE-PLUGIN-FIDO2-HMAC`.

> [!TIP]
>
> - On Linux the age secret key is located at `~/.config/sept/age/keys.txt`
> - On macOS it is located at `/Users/admin/Library/Application Support/sept/age/keys.txt`

**Before**:

```text
# public key: age1zdy49ek6z60q9r34vf5mmzkx6u43pr9haqdh5lqdg7fh5tpwlfwqea356l
AGE-SECRET-KEY-1QQPQZRFR7ZZ2WCV...
```

  **After**:

```text
# public key: age1zdy49ek6z60q9r34vf5mmzkx6u43pr9haqdh5lqdg7fh5tpwlfwqea356l
AGE-PLUGIN-FIDO2-HMAC-1QQPQZRFR7ZZ2WCV...
```

### Several YubiKeys

With the identities of several YubiKeys in `keys.txt`, the plugin asks for the ones that are not plugged in. To use whichever is, let the plugin print its identity instead:

```bash
export SEPT_AGE_KEY_CMD="age-plugin-yubikey --identity"
```

Add the public keys of all of them to your user, so that each can decrypt alone.

### Configuring Plugins

List the plugins in `sept.nix`. An entry is the name of a package in nixpkgs, or a flake reference:

```nix
secrets.age.plugins = [
  "age-plugin-yubikey"
  "github:pinpox/age-plugin-picohsm#default"
];
```
