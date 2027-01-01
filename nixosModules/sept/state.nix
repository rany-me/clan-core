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

  # What environment.persistence keeps, whether or not it was declared in sept.state
  persisted = lib.concatMap (
    storage:
    lib.concatMap (
      { directories, files, ... }:
      map (directory: {
        path = directory.dirPath;
        type = "directory";
        source = directory.persistentStoragePath + directory.dirPath;
      }) directories
      ++ map (file: {
        path = file.filePath;
        type = "file";
        source = file.persistentStoragePath + file.filePath;
      }) files
    ) ([ storage ] ++ lib.attrValues storage.users)
  ) (lib.filter (storage: storage.enable) (lib.attrValues config.environment.persistence));
  persistedDirectories = map (entry: entry.path) (
    lib.filter (entry: entry.type == "directory") persisted
  );

  mounts = lib.attrValues config.fileSystems;
  onDisk =
    path:
    let
      mount = lib.foldl' (
        found: fs:
        if
          isUnder fs.mountPoint path
          && (found == null || lib.stringLength fs.mountPoint > lib.stringLength found.mountPoint)
        then
          fs
        else
          found
      ) null mounts;
    in
    mount != null
    && !lib.elem mount.fsType [
      "tmpfs"
      "ramfs"
    ];
  # Of a path on the machine
  survives = path: isUnderAny persistedDirectories path || onDisk path;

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
            path = "/var/lib/${lib.head (lib.splitString ":" name)}";
          }) (lib.filter (name: name != "") names)
        )
      ) services
    );

  undeclared =
    {
      services,
      isKept,
      volatile,
    }:
    map
      (
        { unit, path }:
        {
          inherit path;
          type = "directory";
          source = null;
          status = "undeclared";
          by = unit;
        }
      )
      (
        lib.filter (
          { path, ... }:
          # DynamicUser moves the directory to /var/lib/private
          !isUnderAny volatile path
          && !isKept path
          && !isKept "/var/lib/private/${lib.removePrefix "/var/lib/" path}"
        ) (stateDirectories services)
      );

  volatileEntries = lib.mapAttrsToList (
    name: entry:
    map (path: {
      inherit path;
      type = "directory";
      source = null;
      status = "volatile";
      by = "sept.state.${name}";
    }) entry.volatile
  );

  # The entries of sept.state that declare a path, or else the option it came from
  declaredBy =
    container: path: fallback:
    let
      names = lib.attrNames (
        lib.filterAttrs (
          _: entry:
          entry.container == container
          && (lib.elem path entry.files || lib.any ({ directory, ... }: directory == path) entry.directories)
        ) state
      );
    in
    if names == [ ] then fallback else lib.concatMapStringsSep ", " (name: "sept.state.${name}") names;

  statusOf = source: if survives source then "kept" else "undeclared";

  hostReport =
    let
      volatile = lib.filterAttrs (_: entry: entry.container == null) state;
      # Without impermanence, paths stay where they are
      inPlace = type: path: {
        inherit path type;
        source = path;
      };
    in
    map
      (
        entry:
        entry
        // {
          status = statusOf entry.source;
          by = declaredBy null entry.path "environment.persistence";
        }
      )
      (
        persisted
        ++ lib.optionals (!cfg.enable) (
          lib.concatMap (
            entry:
            map ({ directory, ... }: inPlace "directory" directory) entry.directories
            ++ map (inPlace "file") entry.files
          ) hostEntries
        )
      )
    ++ lib.concatLists (volatileEntries volatile)
    ++ undeclared {
      inherit (config.systemd) services;
      isKept = survives;
      volatile = lib.concatMap (entry: entry.volatile) hostEntries;
    };

  guestReport =
    name: container:
    let
      declared = lib.filterAttrs (_: entry: entry.container == name) state;
      writable = lib.filter (
        mount:
        !mount.isReadOnly
        # Devices and sockets
        && !isUnderAny [
          "/dev"
          "/proc"
          "/run"
          "/sys"
        ] mount.source
      ) guestMounts;
      guestMounts = lib.mapAttrsToList (_: mount: {
        path = lib.head (lib.splitString ":" mount.mountPoint);
        source = if mount.hostPath == null then mount.mountPoint else mount.hostPath;
        inherit (mount) isReadOnly;
      }) container.bindMounts;
      # Keep in sync with nixos-containers.nix
      root =
        if lib.versionAtLeast config.system.stateVersion "22.05" then
          "/var/lib/nixos-containers/${name}"
        else
          "/var/lib/containers/${name}";
    in
    map (mount: {
      inherit (mount) path source;
      type = "directory";
      status = statusOf mount.source;
      by = declaredBy name mount.path "containers.${name}.bindMounts";
    }) writable
    ++ lib.concatLists (volatileEntries declared)
    ++ (
      if container.ephemeral then
        undeclared {
          inherit (container.config.systemd) services;
          isKept = isUnderAny (map (mount: mount.path) guestMounts);
          # linger-users recreates the first from the configuration
          volatile = [
            "/var/lib/systemd/linger"
          ]
          ++ lib.concatMap (entry: entry.volatile) (lib.attrValues declared);
        }
      else
        [
          {
            path = "/";
            type = "directory";
            source = root;
            status = statusOf root;
            by = "containers.${name}";
          }
        ]
    );

  report =
    map (entry: { container = null; } // entry) hostReport
    ++ lib.concatLists (
      lib.mapAttrsToList (
        name: container: map (entry: { container = name; } // entry) (guestReport name container)
      ) config.containers
    );

  lost = lib.filter (entry: entry.status == "undeclared") report;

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
    # What `sept state` shows. Must match pkgs/sept/sept_lib/state.py.
    stateReport = mkOption {
      type = types.raw;
      internal = true;
      readOnly = true;
      description = "All known state of the machine and its containers.";
      default = {
        impermanent = cfg.enable;
        entries = map (lib.mapAttrs (
          _: value: if lib.isString value then builtins.unsafeDiscardStringContext value else value
        )) report;
      };
    };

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

      warnings = lib.optional (lost != [ ]) ''
        ${machineName} loses this state on reboot:
        ${lib.concatMapStringsSep "\n" (
          entry:
          "  ${
              lib.optionalString (entry.container != null) "${entry.container}: "
            }${entry.path} (${entry.by})"
        ) lost}
        Add each to `directories` in sept.state to keep it, or to `volatile` to accept the loss.
        A mount must come from a file system on disk.
      '';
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
