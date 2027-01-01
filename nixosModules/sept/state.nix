# Impermanence: the root file system is a tmpfs, and sept.state declares what survives
{
  config,
  lib,
  ...
}:
let
  inherit (lib) mkOption types;

  cfg = config.sept.impermanence;
  inherit (config.sept) state;
  machineName = config.sept.settings.machine.name;

  isUnder = parent: path: path == parent || lib.hasPrefix "${lib.removeSuffix "/" parent}/" path;
  isUnderAny = parents: path: lib.any (parent: isUnder parent path) parents;

  entries = lib.attrValues state;
  hostEntries = lib.filter (entry: entry.container == null) entries;
  guestEntries = lib.groupBy (entry: entry.container) (
    lib.filter (entry: entry.container != null) entries
  );

  guestPath = container: directory: "${cfg.containersPath}/${container}${directory}";

  # Under the persistent path, a key needs no bind mount to be found there
  hostKeyPaths = lib.filter (path: !isUnder cfg.path path) (
    lib.optionals config.services.openssh.enable (
      map (key: toString key.path) config.services.openssh.hostKeys
    )
  );

  # Units can keep state that nobody declared. Only StateDirectory shows it at evaluation.
  stateDirectories =
    services:
    lib.concatLists (
      lib.mapAttrsToList (
        unit: service:
        let
          value = service.serviceConfig.StateDirectory or [ ];
          names = lib.concatMap (lib.splitString " ") (map toString (lib.toList value));
        in
        lib.optionals service.enable (
          map (name: {
            inherit unit;
            directory = "/var/lib/${lib.head (lib.splitString ":" name)}";
          }) (lib.filter (name: name != "") names)
        )
      ) services
    );

  undeclared =
    {
      services,
      kept,
      volatile,
    }:
    lib.filter (
      { directory, ... }:
      # DynamicUser moves the directory to /var/lib/private
      !isUnderAny (kept ++ volatile) directory
      && !isUnderAny kept "/var/lib/private/${lib.removePrefix "/var/lib/" directory}"
    ) (stateDirectories services);

  volatileOf = lib.concatMap (entry: entry.volatile);

  undeclaredOnHost = undeclared {
    inherit (config.systemd) services;
    kept =
      lib.concatMap (storage: map (directory: directory.dirPath) storage.directories) (
        lib.attrValues config.environment.persistence
      )
      ++ lib.filter (path: path != "/") (lib.attrNames config.fileSystems);
    volatile = volatileOf hostEntries;
  };

  undeclaredInGuests = lib.mapAttrs (
    name: container:
    undeclared {
      inherit (container.config.systemd) services;
      kept = map (mount: lib.head (lib.splitString ":" mount.mountPoint)) (
        lib.attrValues container.bindMounts
      );
      # linger-users recreates this one from the configuration
      volatile = [ "/var/lib/systemd/linger" ] ++ volatileOf (guestEntries.${name} or [ ]);
    }
  ) (lib.filterAttrs (_: container: container.ephemeral) config.containers);

  undeclaredWarning =
    where: found:
    lib.optional (found != [ ]) ''
      These services keep state ${where} that is lost on reboot:
      ${lib.concatMapStringsSep "\n" ({ unit, directory }: "  ${directory} (${unit})") found}
      Add each to `directories` in sept.state to keep it, or to `volatile` to accept the loss.
    '';

  directoryType = types.submodule {
    options = {
      directory = mkOption {
        type = types.path;
        description = "The absolute path, as the services see it.";
      };
      user = mkOption {
        type = types.str;
        default = "root";
        description = "The owner. In a container, a user of that container.";
      };
      group = mkOption {
        type = types.str;
        default = "root";
        description = "The group. In a container, a group of that container.";
      };
      mode = mkOption {
        type = types.str;
        default = "0755";
        description = "The mode of the directory.";
      };
    };
  };
in
{
  options.sept = {
    impermanence = {
      enable = mkOption {
        type = types.bool;
        default = true;
        description = ''
          Whether the machine loses everything on reboot that `sept.state` does not declare.

          The root file system must be a tmpfs, and `sept.impermanence.path` a file system
          with `neededForBoot`. Disable this for a machine with a persistent root.
        '';
      };
      path = mkOption {
        type = types.path;
        default = "/persist";
        description = "The mount point of the file system that holds the state of the machine.";
      };
      containersPath = mkOption {
        type = types.path;
        default = "${cfg.path}/containers";
        defaultText = lib.literalExpression ''"''${config.sept.impermanence.path}/containers"'';
        description = ''
          Where the state of containers is kept, as `<container>/<path in the container>`.
          It must be on persistent storage.
        '';
      };
    };

    state = mkOption {
      default = { };
      description = ''
        What survives a reboot, by name. Without `sept.impermanence.enable`, entries of the
        machine have no effect, and entries of containers still do.
      '';
      example = lib.literalExpression ''
        {
          dnsmasq.directories = [ "/var/lib/dnsmasq" ];
          vaultwarden = {
            container = "vaultwarden";
            directories = [
              {
                directory = "/var/lib/vaultwarden";
                user = "vaultwarden";
                group = "vaultwarden";
                mode = "0700";
              }
            ];
          };
        }
      '';
      type = types.attrsOf (
        types.submodule {
          options = {
            container = mkOption {
              type = types.nullOr types.str;
              default = null;
              description = "The NixOS container in `containers` that the paths are in, or null for the machine.";
            };
            directories = mkOption {
              type = types.listOf (types.coercedTo types.path (directory: { inherit directory; }) directoryType);
              default = [ ];
              description = "Directories to keep.";
            };
            files = mkOption {
              type = types.listOf types.path;
              default = [ ];
              description = "Files to keep. Containers only support directories.";
            };
            volatile = mkOption {
              type = types.listOf types.path;
              default = [ ];
              description = "Directories that may be lost on reboot. This silences the warning about them.";
            };
          };
        }
      );
    };
  };

  config = lib.mkMerge [
    (lib.mkIf cfg.enable {
      sept.state.system = {
        directories = [
          # UIDs and GIDs that NixOS allocated
          "/var/lib/nixos"
          "/var/lib/systemd"
          "/var/log"
        ]
        # The DUID, which leases are bound to
        ++ lib.optional config.networking.dhcpcd.enable "/var/lib/dhcpcd";
        files = [
          "/etc/machine-id"
        ]
        ++ lib.concatMap (path: [
          path
          "${path}.pub"
        ]) hostKeyPaths;
      };

      environment.persistence.${cfg.path} = {
        hideMounts = lib.mkDefault true;
        directories = lib.concatMap (entry: entry.directories) hostEntries;
        files = lib.concatMap (entry: entry.files) hostEntries;
      };

      assertions = [
        {
          assertion = (config.fileSystems."/".fsType or null) == "tmpfs";
          message = ''
            ${machineName}: Sept expects a tmpfs as root file system, and keeps only what sept.state declares.
            See docs/src/guides/state.md of Sept for the disk layout.
            Set sept.impermanence.enable = false if the root file system is persistent.
          '';
        }
        {
          assertion = config.fileSystems.${cfg.path}.neededForBoot or false;
          message = ''
            ${machineName}: fileSystems."${cfg.path}" must exist and set neededForBoot = true, because it holds the state of the machine.
          '';
        }
      ];

      warnings =
        undeclaredWarning "on ${machineName}" undeclaredOnHost
        ++ lib.concatLists (
          lib.mapAttrsToList (
            name: undeclaredWarning "in the container ${name} on ${machineName}"
          ) undeclaredInGuests
        );
    })

    {
      assertions = lib.mapAttrsToList (name: entry: {
        assertion = entry.container == null || entry.files == [ ];
        message = "sept.state.${name}.files: containers only support directories.";
      }) state;

      containers = lib.mapAttrs (
        name: guest:
        let
          directories = lib.concatMap (entry: entry.directories) guest;
          inherit (config.containers.${name}) privateUsers;
          idmapped = privateUsers == "pick" || (lib.isInt privateUsers && privateUsers > 0);
        in
        {
          ephemeral = lib.mkIf cfg.enable (lib.mkDefault true);
          bindMounts = lib.listToAttrs (
            map (
              { directory, ... }:
              lib.nameValuePair directory {
                mountPoint = directory + lib.optionalString idmapped ":idmap";
                hostPath = guestPath name directory;
                isReadOnly = false;
              }
            ) directories
          );
          # Set from inside, where the users of the container exist
          config.systemd.tmpfiles.settings."10-sept-state" = lib.listToAttrs (
            map (
              {
                directory,
                user,
                group,
                mode,
              }:
              lib.nameValuePair directory { d = { inherit user group mode; }; }
            ) directories
          );
        }
      ) guestEntries;

      # systemd-nspawn does not create the source of a bind mount
      systemd.services = lib.mapAttrs' (
        name: guest:
        lib.nameValuePair "container@${name}" {
          preStart = lib.concatMapStrings (
            { directory, ... }: "mkdir -p ${lib.escapeShellArg (guestPath name directory)}\n"
          ) (lib.concatMap (entry: entry.directories) guest);
        }
      ) guestEntries;
    }
  ];
}
