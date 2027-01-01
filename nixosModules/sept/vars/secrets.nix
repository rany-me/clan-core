# Decrypts secret vars on the machine, and fills them into templates
{
  config,
  lib,
  pkgs,
  ...
}:
let
  inherit (lib) mkOption types;

  cfg = config.sept.vars;
  inherit (config.sept.settings) directory;
  inherit (config.sept) impermanence;
  machineName = config.sept.settings.machine.name;

  # Secrets are decrypted before the bind mounts of persistent files are certain to exist
  persistentPath =
    path:
    lib.optionalString (
      impermanence.enable && !lib.hasPrefix "${impermanence.path}/" path
    ) impermanence.path
    + path;

  keyFile = "${cfg.secretUploadDirectory}/key.txt";
  hasUploadedKey = lib.pathExists (directory + "/age/secrets/${machineName}-age.key/secret");

  secretsForUsers = lib.filterAttrs (_: secret: secret.neededForUsers) cfg.secrets;
  secretsForServices = lib.filterAttrs (_: secret: !secret.neededForUsers) cfg.secrets;

  installer = pkgs.callPackage ./install-secrets/package.nix { };
  install =
    {
      symlink,
      secrets,
      templates ? { },
      flags ? [ ],
    }:
    let
      manifest = pkgs.writeText "${baseNameOf symlink}.json" (
        builtins.toJSON {
          inherit symlink;
          mountpoint = "${symlink}.d";
          identities = cfg.age.identityPaths;
          secrets = lib.mapAttrsToList (name: secret: {
            inherit name;
            inherit (secret)
              path
              mode
              owner
              group
              restartUnits
              placeholder
              ;
            source = "${secret.source}";
          }) secrets;
          templates = lib.mapAttrsToList (_: template: {
            inherit (template)
              name
              path
              mode
              owner
              group
              restartUnits
              content
              ;
          }) templates;
        }
      );
    in
    lib.escapeShellArgs ([ (lib.getExe installer) ] ++ flags ++ [ manifest ]);

  # These create users in a unit instead of the activation script
  usersFromUnit = config.systemd.sysusers.enable || config.services.userborn.enable;
  userUnits = [
    "systemd-sysusers.service"
    "userborn.service"
  ];

  # Generated, but by a version of Sept that wrote another format
  unreadable = lib.concatMap (
    generator:
    lib.concatMap (
      file:
      let
        dir = directory + "/vars/${file.rel_dir}/${file.name}";
      in
      lib.optional (
        file.secret
        && file.deploy
        && lib.elem file.neededFor [
          "users"
          "services"
        ]
        && lib.pathExists (dir + "/secret")
        && !lib.pathExists (dir + "/secret.machines")
      ) "${generator.name}/${file.name}"
    ) (lib.attrValues generator.files)
  ) (lib.attrValues cfg.generators);
in
{
  options.sept.vars = {
    age.identityPaths = mkOption {
      type = types.listOf types.str;
      default =
        lib.optional hasUploadedKey keyFile
        ++ map (key: persistentPath (toString key.path)) (
          lib.filter (key: key.type == "ed25519") (
            lib.optionals config.services.openssh.enable config.services.openssh.hostKeys
          )
        );
      defaultText = "The key that the CLI uploads, if any, and the Ed25519 SSH host keys, where `sept.impermanence` keeps them";
      description = ''
        Private keys on the machine to decrypt its secrets with: age identity files, or
        SSH keys without a passphrase. Keys that do not exist are skipped.
      '';
    };

    useSystemdActivation = mkOption {
      type = types.bool;
      default = usersFromUnit;
      defaultText = "Whether systemd-sysusers or userborn create the users";
      description = ''
        Install secrets in `sept-install-secrets.service` instead of the activation script.
        Use this if a key is on a file system that is not mounted in the initrd.
      '';
    };

    secrets = mkOption {
      type = types.attrsOf types.raw;
      internal = true;
      readOnly = true;
      description = "The secrets to decrypt on the machine.";
    };

    templates = mkOption {
      default = { };
      description = ''
        Files that contain secrets. The `placeholder` of a secret file is replaced with
        its content on the machine, so the secret is not in the Nix store.
      '';
      example = lib.literalExpression ''
        {
          "app.env".content = '''
            PASSWORD=''${config.sept.vars.generators.app.files.password.placeholder}
          ''';
        }
      '';
      type = types.attrsOf (
        types.submodule (
          { name, config, ... }:
          {
            options = {
              name = mkOption {
                type = types.str;
                default = name;
                description = "Path of the file under `/run/secrets/rendered`.";
              };
              path = mkOption {
                type = types.str;
                # Keep in sync with renderedDir in install-secrets/main.go
                default = "/run/secrets/rendered/${config.name}";
                defaultText = "/run/secrets/rendered/\${name}";
                description = "Where to find the file. Another path becomes a symlink.";
              };
              content = mkOption {
                type = types.lines;
                description = "The content, with placeholders.";
              };
              owner = mkOption {
                type = types.str;
                default = "root";
                description = "Name or ID of the user that owns the file.";
              };
              group = mkOption {
                type = types.str;
                default = "root";
                description = "Name or ID of the group that owns the file.";
              };
              mode = mkOption {
                type = types.strMatching "^[0-7]{4}$";
                default = "0400";
                description = "The mode of the file, as 4 octal digits.";
              };
              restartUnits = mkOption {
                type = types.listOf types.str;
                default = [ ];
                description = "Units to restart when the content changes.";
              };
            };
          }
        )
      );
    };
  };

  config = {
    sept.vars.secrets =
      lib.mapAttrs
        (
          name: secret:
          secret
          // {
            path = "/run/secrets${lib.optionalString secret.neededForUsers "-for-users"}/${name}";
            placeholder = "<SEPT:${builtins.hashString "sha256" name}:PLACEHOLDER>";
          }
        )
        (
          import ./generators-to-secrets.nix { inherit lib; } {
            inherit directory;
            inherit (cfg) generators;
          }
        );

    assertions = [
      {
        assertion = unreadable == [ ];
        message = ''
          These vars are not encrypted for ${machineName} in a format that it can read:
          ${lib.concatStringsSep ", " unreadable}
          Secrets made with sops have to be converted, see docs/src/releases/next.md of Sept.
          Otherwise run `sept vars fix ${machineName}`.
        '';
      }
      {
        assertion = cfg.secrets == { } || cfg.age.identityPaths != [ ];
        message = "${machineName} has secrets but no key in sept.vars.age.identityPaths to decrypt them with.";
      }
      {
        assertion = lib.all (secret: secret.owner == "root" && secret.group == "root") (
          lib.attrValues secretsForUsers
        );
        message = "Secrets needed for users are installed before users exist, so they must belong to root.";
      }
    ];

    systemd.services = {
      sept-install-secrets =
        lib.mkIf (cfg.useSystemdActivation && (secretsForServices != { } || cfg.templates != { }))
          {
            description = "Decrypt secret vars";
            wantedBy = [ "sysinit.target" ];
            # Restarted by switch-to-configuration, so that changed secrets arrive
            requiredBy = [ "sysinit-reactivation.target" ];
            after = [ "local-fs.target" ] ++ userUnits;
            before = [
              "sysinit.target"
              "sysinit-reactivation.target"
              "shutdown.target"
            ];
            conflicts = [ "shutdown.target" ];
            unitConfig = {
              DefaultDependencies = false;
              RequiresMountsFor = cfg.age.identityPaths;
            };
            serviceConfig = {
              Type = "oneshot";
              RemainAfterExit = true;
              ExecStart = install {
                symlink = "/run/secrets";
                secrets = secretsForServices;
                inherit (cfg) templates;
                flags = [ "-systemctl" ];
              };
            };
          };

      sept-install-secrets-for-users = lib.mkIf (usersFromUnit && secretsForUsers != { }) {
        description = "Decrypt secret vars for users";
        wantedBy = userUnits;
        before = userUnits;
        unitConfig = {
          DefaultDependencies = false;
          WantsMountsFor = cfg.age.identityPaths;
        };
        serviceConfig = {
          Type = "oneshot";
          RemainAfterExit = true;
          ExecStart = install {
            symlink = "/run/secrets-for-users";
            secrets = secretsForUsers;
            flags = [
              "-ignore-passwd"
              "-systemctl"
            ];
          };
        };
      };
    };

    system.activationScripts = {
      setupSecrets =
        lib.mkIf (!cfg.useSystemdActivation && (secretsForServices != { } || cfg.templates != { }))
          {
            deps = [
              "specialfs"
              "users"
              "groups"
            ];
            supportsDryActivation = true;
            text = install {
              symlink = "/run/secrets";
              secrets = secretsForServices;
              inherit (cfg) templates;
            };
          };

      setupSecretsForUsers = lib.mkIf (!usersFromUnit && secretsForUsers != { }) {
        deps = [ "specialfs" ];
        supportsDryActivation = true;
        text = install {
          symlink = "/run/secrets-for-users";
          secrets = secretsForUsers;
          flags = [ "-ignore-passwd" ];
        };
      };
      users.deps = lib.mkIf (!usersFromUnit && secretsForUsers != { }) [ "setupSecretsForUsers" ];
    };
  };
}
