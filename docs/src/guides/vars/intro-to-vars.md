# Introduction to Clan Vars

Vars are Clan's system for managing secrets and generated values. This includes things like passwords, SSH keys, WiFi credentials, and encryption keys. They're generated on your setup machine, stored encrypted, and automatically deployed to your target machines as needed.

## The Problem Vars Solves

Without Clan, you'd have to:

1. Manually create passwords and keys
2. Copy them to each machine
3. Remember where you put them
4. Hope you don't lose them

With Clan vars:

1. Run `clan vars generate`
2. Done! Secrets are created, encrypted, and deployed automatically

## Your First Var: The Root Password

A **generator** describes how to create vars. This one prompts for a root password and stores its hash. Add it to the configuration of a machine:

`machines/test-machine/configuration.nix`:

```nix
{ config, pkgs, ... }:
{
  clan.core.vars.generators.root-password = {
    prompts.password = {
      type = "hidden";
      persist = true;
    };
    files.password.deploy = false;
    files.password-hash.neededFor = "users";
    runtimeInputs = [ pkgs.mkpasswd ];
    script = "mkpasswd -s -m sha-512 < $prompts/password > $out/password-hash";
  };

  users.mutableUsers = false;
  users.users.root.hashedPasswordFile =
    config.clan.core.vars.generators.root-password.files.password-hash.path;
}
```

When you run:

```bash
clan vars generate test-machine
```

Clan finds the generator, prompts for the password and stores both files. If you run the same command again, the vars already exist and it does nothing.

[Custom generators](vars-custom-generators.md) explains the attributes in detail.

## Viewing Your Vars

To see what vars exist for a machine:

```bash
clan vars list test-machine
```

Output looks similar to:

```console
root-password/password ********
root-password/password-hash ********
```

Secret values are hidden with `********`.

To see every var of the clan, leave the machine out:

```bash
clan vars list
```

The vars are grouped into the scopes `shared` and `per-machine`:

```console
● secret  ○ public  (machines) = where the var will be deployed

Shared
└── root-ca
    ├── ○ cert          (jon, sara)
    └── ● key           no-deploy

Per-Machine
└── jon
    └── wifi
        ├── ● password
        ├── ● seed      no-deploy    not generated
        └── ○ ssid
```

It shows:

- Is it secret (`●`) or public (`○`)?
- What does the config say about where it should be deployed?
- Is it generated already?

Use `clan vars get` to read a value.

## Retrieving a Secret

To see the actual value of a secret:

```bash
clan vars get test-machine root-password/password
```

This decrypts and displays the root password. This is useful when you need to log in to a machine's console.

## How Vars Are Stored

Vars are stored in your clan's `vars/` directory:

```text
vars/
├── per-machine/
│   └── test-machine/
│       ├── root-password/
│       │   ├── password/secret            # Encrypted password
│       │   └── password-hash/secret       # Encrypted hash
│       └── openssh/
│           ├── ssh.id_ed25519/secret      # Encrypted private key
│           └── ssh.id_ed25519.pub/value   # Public key (not secret)
└── shared/
    └── wifi.home/
        ├── network-name/secret            # Encrypted SSID
        └── password/secret                # Encrypted password
```

- **Secret vars** are encrypted using age/SOPS
- **Public vars** (like public keys) are stored in plain text
- **Per-machine vars** are specific to one machine
- **Shared vars** are used by multiple machines

## The Vars Workflow

```text
1. Add a generator
         ↓
2. Run: clan vars generate test-machine
         ↓
3. Answer any prompts (or let Clan auto-generate)
         ↓
4. Secrets are encrypted and saved to vars/
         ↓
5. Run: clan machines update test-machine
         ↓
6. Secrets are decrypted and deployed to the target
```

## Common Vars Commands

| Command | What It Does |
|---------|--------------|
| `clan vars generate <machine>` | Generate all missing vars |
| `clan vars generate <machine> --regenerate` | Regenerate all vars (even existing ones) |
| `clan vars list <machine>` | List all vars for a machine |
| `clan vars list` | List all vars of the clan as a tree |
| `clan vars get <machine> <var-id>` | Show a specific var's value |

## The Age Key

Vars are encrypted with an age key stored at:

```console
~/.config/sops/age/keys.txt # on Linux
```

`clan vars keygen` creates it, see [Encryption Keys](sops/secrets.md).

**Important:** Back up this key! If you lose it, you can't decrypt your vars.

## More About Vars

- [Concepts](vars-concepts.md)
- [Custom generators](vars-custom-generators.md)
- [Advanced examples](vars-advanced-examples.md)
- [Troubleshooting](vars-troubleshooting.md)

## Regenerating Vars

If you need to change a password or regenerate keys:

```bash
# Regenerate a specific generator
clan vars generate test-machine --generator root-password --regenerate

# Regenerate everything
clan vars generate test-machine --regenerate
```

Then deploy:

```bash
clan machines update test-machine
```
