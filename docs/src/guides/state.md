# State

Machines are impermanent: the root file system is a tmpfs, and a reboot deletes everything that `sept.state` does not declare. The configuration therefore lists all the state of a machine. Sept uses [impermanence](https://github.com/nix-community/impermanence) for this.

## Declare State

Declare state next to the service that it belongs to:

```nix
{
  services.dnsmasq.enable = true;
  sept.state.dnsmasq.directories = [ "/var/lib/dnsmasq" ];
}
```

The directory is stored in `/persist/var/lib/dnsmasq` and mounted at `/var/lib/dnsmasq`. `files` does the same for single files. To set the owner and mode of a new directory:

```nix
sept.state.app.directories = [
  {
    directory = "/var/lib/app";
    user = "app";
    group = "app";
    mode = "0700";
  }
];
```

> [!WARNING]
> Declaring a directory does not move what is already in it. On a running machine, stop the service and copy the directory to `/persist` before you deploy the declaration.

## Containers

`container` names the NixOS container that the directories are in:

```nix
{
  containers.web.config = { };
  sept.state.web = {
    container = "web";
    directories = [ "/var/lib/web" ];
  };
}
```

The container becomes ephemeral, and the directory is stored in `/persist/containers/web/var/lib/web`. Users and groups are those of the container. Set `sept.impermanence.containersPath` to store containers elsewhere.

## List State

```bash
sept state list my-server
```

```text
● kept  ○ lost on reboot, as declared  ✗ lost on reboot, undeclared

my-server
├── machine
│   ├── ✗ /var/lib/app      -                                    app
│   ├── ○ /var/lib/btrfs    -                                    sept.state.btrfs-scrub
│   └── ● /var/lib/dnsmasq  /persist/var/lib/dnsmasq             sept.state.dnsmasq
└── container web
    └── ● /var/lib/web      /persist/containers/web/var/lib/web  sept.state.web
```

The columns are the path, where the machine stores it, and what declares it. Writable bind mounts of containers are listed too, whether or not they come from `sept.state`. Without a machine, it lists all of them. `--json` prints the same for scripts.

Only the configuration is evaluated: the command does not connect to the machine, and does not show whether the state is backed up.

## Undeclared State

Evaluation warns about state that is lost on reboot:

- The systemd `StateDirectory` of a service that is not kept, on the machine and in ephemeral containers
- A writable bind mount of a container that comes from the tmpfs of the machine
- The root of a container that is not ephemeral, if `/var/lib/nixos-containers` is not kept

`sept state check` prints the same and fails if there is any, for use in CI. Add the directory to `directories`, or to `volatile` if you can lose it:

```nix
sept.state.btrfs-scrub.volatile = [ "/var/lib/btrfs" ];
```

Services that write elsewhere without a `StateDirectory` are not noticed.

## Kept by Default

- `/var/lib/nixos`, `/var/lib/systemd` and `/var/log`
- `/var/lib/dhcpcd` if dhcpcd is enabled
- `/etc/machine-id`
- The SSH host keys if OpenSSH is enabled

Home directories, including `/root`, are not kept.

## Disk Layout

The root file system must be a tmpfs, and `/persist` a file system with `neededForBoot`. `/nix` must be on a disk too. For example, `disko.nix` for a machine with UEFI:

```nix
{
  disko.devices = {
    nodev."/" = {
      fsType = "tmpfs";
      mountOptions = [
        "mode=755"
        "size=25%"
      ];
    };
    disk.main = {
      type = "disk";
      device = "/dev/disk/by-id/...";
      content = {
        type = "gpt";
        partitions = {
          ESP = {
            size = "1G";
            type = "EF00";
            content = {
              type = "filesystem";
              format = "vfat";
              mountpoint = "/boot";
              mountOptions = [ "umask=0077" ];
            };
          };
          system = {
            size = "100%";
            content = {
              type = "btrfs";
              subvolumes = {
                "/nix".mountpoint = "/nix";
                "/persist".mountpoint = "/persist";
              };
            };
          };
        };
      };
    };
  };

  fileSystems."/persist".neededForBoot = true;
}
```

## Persistent Root

To keep everything on a machine, turn impermanence off:

```nix
sept.impermanence.enable = false;
```

Do this for machines that were installed with a persistent root. Their evaluation fails otherwise.
