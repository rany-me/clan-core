# Next (unreleased)

<!-- Rename this file to the version once the release is cut. -->

This release renames Clan to Sept and reduces it to three things: `lib.sept`, vars encrypted with age, and the CLI commands that install, update and connect to machines.

## Breaking Changes

### Clan is now Sept

There are no aliases for the old names:

- The `clan` command is `sept`, and the packages `clan-cli` and `clan-cli-full` are `sept` and `sept-full`
- `lib.clan` is `lib.sept`, `clanLib` is `septLib`, and the flake output `clanInternals` is `septInternals`
- The NixOS options `clan.core.*` are `sept.*`
- `nixosModules.clanCore` is `nixosModules.sept`, and `nixosModules.clan-machine-<name>` is `nixosModules.sept-machine-<name>`
- The module argument `clan-core` is `sept`
- The Python packages `clan_cli` and `clan_lib` are `sept_cli` and `sept_lib`
- `CLAN_*` environment variables are `SEPT_*`, and the marker file `.clan-flake` is `.sept-flake`
- `meta.domain` defaults to `sept` instead of `clan`. Set it to keep the old domain.

Do not write `sept = sept.lib.sept { ... }` in a `let`, which is infinite recursion. The [quick start](../getting-started/quick-start.md) calls the result `fleet`.

The SSH key for installations moves from `~/.config/clan` to `~/.config/sept`, or from `~/Library/Application Support/clan` to `~/Library/Application Support/sept` on macOS. Move the directory to keep the key. Otherwise a new one is generated.

The sections below use the old names for what was removed.

### Machines are impermanent by default

The root file system must be a tmpfs, and only what [`sept.state`](../guides/state.md) declares survives a reboot. Sept imports [impermanence](https://github.com/nix-community/impermanence) for this.

**If a machine has a persistent root file system**, its evaluation fails until you set:

```nix
sept.impermanence.enable = false;
```

If you already use impermanence:

- Remove your own import of its module, or the options are declared twice
- Move `environment.persistence` to `sept.state`, and drop what [Sept keeps by default](../guides/state.md#kept-by-default). A path in both fails the evaluation.
- Set `sept.impermanence.path` if the state is not in `/persist`
- `sept.vars.secretUploadDirectory` and the default of `sept.vars.age.identityPaths` are below that path now

### Removed services

Sept no longer ships services, and the `clan.service` system is gone:

- `inventory.instances`, `modules`, exports and `clan.core.exports`
- Inventory tags, `machineClass`, and machine attributes other than `deploy` and `installedAt`
- `clan network`, and the `clan_lib.network` modules for direct connections, Tor, ZeroTier and iroh
- `clan backups`, `clan.core.backups` and `clan.core.state`

Import the NixOS modules you need into your machines.

### Removed NixOS options and defaults

- `clan.core.enableRecommendedDefaults` and everything it set
- `clan.core.networking.*`. Set `inventory.machines.<name>.deploy` instead.
- `clan.core.deployment.requireExplicitUpdate`. `sept machines update` without a name updates every machine with a `deploy.targetHost`.
- `clan.core.postgresql`, the `user-firewall` module and `services.wayland-proxy-virtwl`

### No ZFS defaults

Sept no longer sets `networking.hostId`, `boot.zfs.forceImportRoot`, `services.zfs.autoSnapshot` or `services.zfs.autoScrub`.

**If you use ZFS**, set these before updating. Machines installed with the old default need the same `hostId`, or the pool may fail to import at boot:

```nix
{
  networking.hostId = "8425e349";
  boot.zfs.forceImportRoot = false;
  services.zfs.autoSnapshot.enable = true;
  services.zfs.autoSnapshot.monthly = 1;
  services.zfs.autoScrub.enable = true;
}
```

### Vars only support age

- The sops, password-store and VM backends, custom stores, and PGP keys
- `vars.settings` and `clan.core.vars.settings`
- `clan vars export` and `clan vars import`

Secrets are age files, without sops around them, and Sept decrypts them on the machine instead of sops-nix:

- `sops/` is `age/`, and a secret has the [files described here](../guides/vars/age/secrets.md). Run `scripts/migrate-sops-to-age.py` from commit `f749ee8d3` of Sept in your flake to convert secrets of the sops backend. Export vars of other backends and import them into that one first.
- `SOPS_AGE_KEY`, `SOPS_AGE_KEY_FILE` and `SOPS_AGE_KEY_CMD` are `SEPT_AGE_KEY`, `SEPT_AGE_KEY_FILE` and `SEPT_AGE_KEY_CMD`, and `keys.txt` moves from `sops/age` to `sept/age` in the same configuration directory
- The `sops-nix` input and module are gone. `sops.templates` is `sept.vars.templates`, and `config.sops.placeholder."vars/..."` is `config.sept.vars.generators.<name>.files.<name>.placeholder`.
- `sops.age.sshKeyPaths` and `sops.age.keyFile` are `sept.vars.age.identityPaths`, and `sops.useSystemdActivation` is `sept.vars.useSystemdActivation`
- `sops-install-secrets.service` is `sept-install-secrets.service`
- `sept.vars.sops.secretUploadDirectory` is `sept.vars.secretUploadDirectory` and defaults to `/var/lib/sept-vars`

Machines can use their SSH host key as it is. `ssh-to-age` is no longer needed.

### Removed `clan secrets`

Use `sept vars keygen` to add your key, `sept vars add-machine-key` to add the key of a machine, and `sept vars fix` to encrypt again after editing keys. Keys are [files in `age/`](../guides/vars/age/secrets.md). Secret groups are gone: list every user in `age/users/`.

### Removed commands and flags

- `clan init`, `clan templates`, `clan machines create` and all templates. The [quick start](../getting-started/quick-start.md) shows the files to write.
- `clan flash`, `clan state`, `clan select` and `clan show`
- `clan machines build --format`, which built disk images, and `--system`

### Removed outputs

- `flakeModules`. Call `sept.lib.sept` and use its `config`.
- macOS machines and the nix-darwin input. The CLI still runs on macOS.
- `clanLib` functions other than `clan`, and the `clanTest` framework
- The Python API registry with its TypeScript and OpenAPI packages, and the packages `clan-release-diff`, `clan-site`, `editor`, `go-ssb` and `network-status`

## Changes

- `sept state list` shows the state of machines and their containers, and `sept state check` fails if any is lost on reboot without being [declared](../guides/state.md#undeclared-state)
- The docs are plain Markdown in `docs/src/`. [Build the option and CLI references](../reference/index.md) as Markdown.
