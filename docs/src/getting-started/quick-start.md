# Quick Start

This page sets up a clan and installs its first machine. You need [Nix](https://nixos.org/download/) with flakes enabled, and an SSH key.

> [!CAUTION]
> The installation erases the disks named in the [disko](https://github.com/nix-community/disko) configuration of the machine.

## Create the Flake

`flake.nix`:

```nix
{
  inputs.clan-core.url = "github:rany-me/clan-core";
  inputs.nixpkgs.follows = "clan-core/nixpkgs";

  outputs =
    { self, clan-core, ... }:
    let
      clan = clan-core.lib.clan {
        inherit self;
        imports = [ ./clan.nix ];
      };
    in
    {
      inherit (clan.config) nixosConfigurations clanInternals;
    };
}
```

The CLI reads `clanInternals`. `nixosConfigurations` are ordinary NixOS configurations.

`clan.nix`:

```nix
{
  meta.name = "my-clan";

  inventory.machines.my-machine.deploy.targetHost = "root@192.0.2.10";
}
```

See [Machines](../guides/machines.md) for the other attributes.

## Add a Machine

Every directory in `machines/` is a machine.

`machines/my-machine/configuration.nix`:

```nix
{
  nixpkgs.hostPlatform = "x86_64-linux";
  system.stateVersion = "26.05";

  boot.loader.systemd-boot.enable = true;

  services.openssh.enable = true;
  users.users.root.openssh.authorizedKeys.keys = [ "ssh-ed25519 AAAA..." ];
}
```

Without a key you cannot log in after the installation. Describe the disks in `machines/my-machine/disko.nix`, which is imported automatically. disko has [examples](https://github.com/nix-community/disko/tree/master/example).

Nix only sees files that git tracks:

```bash
git init
git add .
```

## Create Your Age Key

```bash
nix run "github:rany-me/clan-core#clan-cli" -- vars keygen
```

This creates an age key if you have none and adds its public half to `sops/users/`. Back up the key: you cannot decrypt your [vars](../guides/vars/intro-to-vars.md) without it. The other examples assume that `clan` is on your `PATH`.

## Install

Boot the machine from a [NixOS installer image](https://github.com/nix-community/nixos-images) or any other Linux that you can reach as root over SSH. Then detect its hardware and install it:

```bash
clan machines init-hardware-config my-machine --target-host root@<INSTALLER-IP>
clan machines install my-machine --target-host root@<INSTALLER-IP>
```

The first command writes `machines/my-machine/facter.json`. The second generates missing vars, partitions the disks, installs NixOS and reboots.

## Update

Change the configuration, then deploy it to `deploy.targetHost`:

```bash
clan machines update my-machine
```
