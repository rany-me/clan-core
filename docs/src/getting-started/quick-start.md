# Quick Start

This page sets up a sept and installs its first machine. You need [Nix](https://nixos.org/download/) with flakes enabled, and an SSH key.

> [!CAUTION]
> The installation erases the disks named in the [disko](https://github.com/nix-community/disko) configuration of the machine.

## Create the Flake

`flake.nix`:

```nix
{
  inputs.sept.url = "github:rany-me/sept";
  inputs.nixpkgs.follows = "sept/nixpkgs";

  outputs =
    { self, sept, ... }:
    let
      fleet = sept.lib.sept {
        inherit self;
        imports = [ ./sept.nix ];
      };
    in
    {
      inherit (fleet.config) nixosConfigurations septInternals;
    };
}
```

The CLI reads `septInternals`. `nixosConfigurations` are ordinary NixOS configurations.

`sept.nix`:

```nix
{
  meta.name = "my-sept";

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

Without a key you cannot log in after the installation. Describe the disks in `machines/my-machine/disko.nix`, which is imported automatically. The root file system must be a tmpfs: start from the [layout in the state guide](../guides/state.md#disk-layout). The machine loses everything on reboot that [`sept.state`](../guides/state.md) does not declare.

Nix only sees files that git tracks:

```bash
git init
git add .
```

## Create Your Age Key

```bash
nix run "github:rany-me/sept" -- vars keygen
```

This creates an age key if you have none and adds its public half to `age/users/`. Back up the key: you cannot decrypt your [vars](../guides/vars/intro-to-vars.md) without it. The other examples assume that `sept` is on your `PATH`.

## Install

Boot the machine from a [NixOS installer image](https://github.com/nix-community/nixos-images) or any other Linux that you can reach as root over SSH. Then detect its hardware and install it:

```bash
sept machines init-hardware-config my-machine --target-host root@<INSTALLER-IP>
sept machines install my-machine --target-host root@<INSTALLER-IP>
```

The first command writes `machines/my-machine/facter.json`. The second generates missing vars, partitions the disks, installs NixOS and reboots.

## Update

Change the configuration, then deploy it to `deploy.targetHost`:

```bash
sept machines update my-machine
```
