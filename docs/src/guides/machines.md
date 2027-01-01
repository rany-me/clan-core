# Machines

## Files

Every directory in `machines/` is a machine named after it. Sept imports these files if they exist:

| File in `machines/<name>/` | Content |
|----------------------------|---------|
| `configuration.nix` | NixOS configuration |
| `hardware-configuration.nix` | Hardware configuration of `nixos-generate-config` |
| `facter.json` | Hardware report of [nixos-facter](https://github.com/nix-community/nixos-facter) |
| `disko.nix` | Disk layout for [disko](https://github.com/nix-community/disko), see [State](state.md#disk-layout) |

You can also define a machine, or add to one, with `machines.<name>` in `sept.nix`. It takes a NixOS module.

## Inventory

`inventory.machines.<name>` holds what the CLI needs to know about a machine:

```nix
inventory.machines.my-server.deploy = {
  targetHost = "root@server.example.com";
  buildHost = "root@builder.example.com";
  forwardAgent = false;
};
```

- **`targetHost`**: the SSH address of the machine
- **`buildHost`**: where to build, see [Build Host](build-host.md)
- **`forwardAgent`**: see [SSH Agent Forwarding](ssh-agent-forwarding.md)

Addresses have the format `user@host:port?SSH_OPTION=SSH_VALUE`:

```nix
inventory.machines.my-server.deploy.targetHost =
  "root@example.com:2222?IdentityFile=/path/to/key";
```

`sept machines install` records the time of the installation in `inventory.json`, which is merged with the inventory in `sept.nix`.

To rename a machine, see [How to Rename a Machine](migrations/how-to-rename-a-machine.md).

## Updating

```bash
sept machines update my-server
```

Without a name, it updates every machine that has a `targetHost`. To use another address once:

```bash
sept machines update my-server --target-host root@10.0.0.5
```

See also [Specialisations](specialisations.md) and [using `nixos-rebuild`](nixos-rebuild.md).
