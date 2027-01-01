{ lib, sept }:
let
  machine =
    module:
    (sept {
      self.inputs = { };
      directory = ./.;
      meta.name = "test";
      machines.jon = {
        imports = [ module ];
        nixpkgs.hostPlatform = "x86_64-linux";
        system.stateVersion = "26.05";
        boot.loader.grub.enable = false;
        services.openssh.enable = true;
      };
    }).config.nixosConfigurations.jon.config;

  disks.fileSystems = {
    "/" = {
      device = "none";
      fsType = "tmpfs";
    };
    "/persist" = {
      device = "/dev/vda";
      fsType = "ext4";
      neededForBoot = true;
    };
  };

  persistentRoot = {
    fileSystems."/" = {
      device = "/dev/vda";
      fsType = "ext4";
    };
  };

  failures = config: map (a: a.message) (lib.filter (a: !a.assertion) config.assertions);
  stateWarnings = config: lib.filter (lib.hasInfix "loses this state") config.warnings;
  stateful.systemd.services.app.serviceConfig = {
    ExecStart = "/bin/app";
    StateDirectory = "app";
  };
in
{
  test_defaults =
    let
      config = machine disks;
      storage = config.environment.persistence."/persist";
    in
    {
      expr = {
        directories = map (d: d.dirPath) storage.directories;
        hostKey = lib.elem "/etc/ssh/ssh_host_ed25519_key" (map (f: f.filePath) storage.files);
        inherit (config.sept.vars) secretUploadDirectory;
        inherit (config.sept.vars.age) identityPaths;
        failures = failures config;
      };
      expected = {
        directories = [
          "/var/lib/nixos"
          "/var/lib/systemd"
          "/var/log"
          "/var/lib/dhcpcd"
        ];
        hostKey = true;
        secretUploadDirectory = "/persist/var/lib/sept-vars";
        identityPaths = [ "/persist/etc/ssh/ssh_host_ed25519_key" ];
        failures = [ ];
      };
    };

  # An update must not hide the state of a machine that was not installed for this
  test_persistent_root_fails = {
    expr = lib.length (failures (machine persistentRoot));
    expected = 2;
  };

  test_disabled =
    let
      config = machine {
        imports = [
          persistentRoot
          stateful
        ];
        sept.impermanence.enable = false;
        sept.state.app.directories = [ "/var/lib/app" ];
      };
    in
    {
      expr = {
        inherit (config.environment) persistence;
        inherit (config.sept.vars) secretUploadDirectory;
        inherit (config.sept.vars.age) identityPaths;
        failures = failures config;
        warnings = stateWarnings config;
      };
      expected = {
        persistence = { };
        secretUploadDirectory = "/var/lib/sept-vars";
        identityPaths = [ "/etc/ssh/ssh_host_ed25519_key" ];
        failures = [ ];
        warnings = [ ];
      };
    };

  test_undeclared_state_warns = {
    expr =
      map
        (
          state:
          lib.any (lib.hasInfix "/var/lib/app (app)") (
            stateWarnings (machine {
              imports = [
                disks
                stateful
              ];
              sept.state.app = state;
            })
          )
        )
        [
          { }
          { directories = [ "/var/lib/app" ]; }
          { directories = [ "/var/lib/private/app" ]; }
          { volatile = [ "/var/lib/app" ]; }
        ];
    expected = [
      true
      false
      false
      false
    ];
  };

  test_container =
    let
      guest =
        state:
        machine {
          imports = [ disks ];
          containers.web = {
            privateUsers = "pick";
            config = {
              imports = [ stateful ];
              system.stateVersion = "26.05";
            };
          };
          sept.state.web = state // {
            container = "web";
          };
        };
      config = guest {
        directories = [
          {
            directory = "/var/lib/app";
            user = "app";
            mode = "0700";
          }
        ];
      };
      inherit (config.containers) web;
    in
    {
      expr = {
        inherit (web) ephemeral;
        mount = {
          inherit (web.bindMounts."/var/lib/app") hostPath mountPoint isReadOnly;
        };
        tmpfiles = {
          inherit (web.config.systemd.tmpfiles.settings."10-sept-state"."/var/lib/app".d) user group mode;
        };
        created =
          lib.hasInfix "mkdir -p /persist/containers/web/var/lib/app"
            config.systemd.services."container@web".preStart;
        # Not mounted on the host
        host = lib.elem "/var/lib/app" (
          map (d: d.dirPath) config.environment.persistence."/persist".directories
        );
        declared = stateWarnings config;
        undeclared = lib.any (lib.hasInfix "web: /var/lib/app (app)") (stateWarnings (guest { }));
      };
      expected = {
        ephemeral = true;
        mount = {
          hostPath = "/persist/containers/web/var/lib/app";
          mountPoint = "/var/lib/app:idmap";
          isReadOnly = false;
        };
        tmpfiles = {
          user = "app";
          group = "root";
          mode = "0700";
        };
        created = true;
        host = false;
        declared = [ ];
        undeclared = true;
      };
    };

  # What `sept state` shows
  test_report =
    let
      config = machine {
        imports = [
          disks
          stateful
        ];
        environment.persistence."/persist".directories = [ "/var/lib/raw" ];
        sept.state.cache.volatile = [ "/var/lib/cache" ];
        containers = {
          web = {
            ephemeral = true;
            bindMounts = {
              "/data" = {
                hostPath = "/persist/data";
                isReadOnly = false;
              };
              # On the tmpfs of the machine
              "/oops" = {
                hostPath = "/srv/oops";
                isReadOnly = false;
              };
              "/config".hostPath = "/srv/config";
              "/dev/dri" = {
                hostPath = "/dev/dri";
                isReadOnly = false;
              };
            };
            config.system.stateVersion = "26.05";
          };
          old.config.system.stateVersion = "26.05";
        };
      };
      of = container: lib.filter (entry: entry.container == container) config.sept.stateReport.entries;
      brief = map (entry: "${entry.status} ${entry.path} <- ${toString entry.source} (${entry.by})");
    in
    {
      expr = {
        inherit (config.sept.stateReport) impermanent;
        web = brief (of "web");
        old = brief (of "old");
        host = lib.filter (
          line:
          lib.any (name: lib.hasInfix "/var/lib/${name}" line) [
            "raw"
            "cache"
            "app"
            "nixos "
          ]
        ) (brief (of null));
      };
      expected = {
        impermanent = true;
        web = [
          "kept /data <- /persist/data (containers.web.bindMounts)"
          "undeclared /oops <- /srv/oops (containers.web.bindMounts)"
        ];
        old = [ "undeclared / <- /var/lib/nixos-containers/old (containers.old)" ];
        host = [
          "kept /var/lib/raw <- /persist/var/lib/raw (environment.persistence)"
          "kept /var/lib/nixos <- /persist/var/lib/nixos (sept.state.system)"
          "volatile /var/lib/cache <-  (sept.state.cache)"
          "undeclared /var/lib/app <-  (app)"
        ];
      };
    };
}
