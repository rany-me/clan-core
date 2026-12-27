# Next (unreleased)

<!-- Rename this file to the version once the release is cut. -->

This release reduces Clan to three things: `lib.clan`, vars stored with sops and age, and the CLI commands that install, update and connect to machines.

## Breaking Changes

### Removed services

clan-core no longer ships services, and the `clan.service` system is gone:

- `inventory.instances`, `modules`, exports and `clan.core.exports`
- Inventory tags, `machineClass`, and machine attributes other than `deploy` and `installedAt`
- `clan network`, and the `clan_lib.network` modules for direct connections, Tor, ZeroTier and iroh
- `clan backups`, `clan.core.backups` and `clan.core.state`

Import the NixOS modules you need into your machines.

### Removed NixOS options and defaults

- `clan.core.enableRecommendedDefaults` and everything it set
- `clan.core.networking.*`. Set `inventory.machines.<name>.deploy` instead.
- `clan.core.deployment.requireExplicitUpdate`. `clan machines update` without a name updates every machine with a `deploy.targetHost`.
- `clan.core.postgresql`, the `user-firewall` module and `services.wayland-proxy-virtwl`

### No ZFS defaults

clan-core no longer sets `networking.hostId`, `boot.zfs.forceImportRoot`, `services.zfs.autoSnapshot` or `services.zfs.autoScrub`.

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

### Vars only support sops with age

- The age, password-store and VM backends, custom stores, and PGP keys
- `vars.settings` and `clan.core.vars.settings`
- `clan vars export` and `clan vars import`

Export your vars and import them into the sops backend before updating.

### Removed `clan secrets`

Use `clan vars keygen` to add your key, `clan vars add-machine-key` to add the key of a machine, and `clan vars fix` to encrypt again after editing keys. Keys are [files in `sops/`](../guides/vars/sops/secrets.md). Secret groups are gone: list every user in `sops/users/`.

### Removed commands and flags

- `clan init`, `clan templates`, `clan machines create` and all templates. The [quick start](../getting-started/quick-start.md) shows the files to write.
- `clan flash`, `clan state`, `clan select` and `clan show`
- `clan machines build --format`, which built disk images, and `--system`

### Removed outputs

- `flakeModules`. Call `clan-core.lib.clan` and use its `config`.
- macOS machines and the nix-darwin input. The CLI still runs on macOS.
- `clanLib` functions other than `clan`, and the `clanTest` framework
- The Python API registry with its TypeScript and OpenAPI packages, and the packages `clan-release-diff`, `clan-site`, `editor`, `go-ssb` and `network-status`

## Changes

- The docs are plain Markdown in `docs/src/`. [Build the option and CLI references](../reference/index.md) as Markdown.
