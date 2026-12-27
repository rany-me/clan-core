{
  config,
  lib,
  pkgs,
  ...
}:
let
  inherit (lib) mkOption types;

  cfg = config.clan.core.vars;
  inherit (config.clan.core.settings) directory;
  machineName = config.clan.core.settings.machine.name;

  # Where a file ends up depends on the machine, so this can't live in file.nix.
  fileModule =
    { config, ... }:
    let
      publicValue = directory + "/vars/${config.rel_dir}/${config.name}/value";
    in
    lib.mkMerge [
      (lib.mkIf config.secret {
        path =
          if config.neededFor == "partitioning" then
            "/run/partitioning-secrets/${config.rel_dir}/${config.name}"
          else if config.neededFor == "activation" then
            "${cfg.sops.secretUploadDirectory}/activation/${config.rel_dir}/${config.name}"
          else
            # Only known to sops once the secret was generated
            sopsSecrets."vars/${config.rel_dir}/${config.name}".path or "/no-such-path";
      })
      (lib.mkIf (!config.secret) {
        flakePath = publicValue;
        exists = lib.pathExists publicValue;
        value =
          if config.exists then
            lib.readFile publicValue
          else
            # Lets mkDefault provide a value until the file was generated
            lib.mkOptionDefault (
              throw "Please run `clan vars generate ${machineName}` as file was not found: ${config.path}"
            );
      })
    ];

  sopsSecrets = config.sops.secrets;
in
{
  options.clan.core.vars = {
    generators = mkOption {
      type = types.attrsOf (
        types.submoduleWith {
          modules = [
            (lib.modules.importApply ./generator.nix { inherit machineName fileModule; })
            { inherit pkgs; }
          ];
        }
      );
      default = { };
      description = ''
        Generators create files from user input and from the files of other generators,
        for example passwords, or key pairs of which only the private key is secret.

        `clan vars generate` runs them and stores the results in the clan directory.
      '';
    };

    sops.secretUploadDirectory = mkOption {
      type = types.path;
      default = "/var/lib/sops-nix";
      description = ''
        The directory on the machine that activation secrets are uploaded to, and the
        age private key if it is managed by the CLI.
      '';
    };
  };

  config = {
    sops = {
      secrets = import ./generators-to-sops.nix { inherit lib; } {
        inherit directory;
        inherit (cfg) generators;
      };

      # To get proper error messages about missing secrets we need a dummy secret file that is always present
      defaultSopsFile = lib.mkIf config.sops.validateSopsFiles (
        lib.mkDefault (builtins.toString (pkgs.writeText "dummy.yaml" ""))
      );
      age.keyFile = lib.mkIf (lib.pathExists (
        directory + "/sops/secrets/${machineName}-age.key/secret"
      )) (lib.mkDefault "${cfg.sops.secretUploadDirectory}/key.txt");
    };

    warnings = lib.concatMap (
      generator:
      lib.concatMap (
        file:
        lib.optional (!file.secret && (file.owner != "root" || file.group != "root" || file.mode != "0400"))
          ''
            clan.core.vars.generators.${generator.name}.files.${file.name} is not secret, so
            its owner, group and mode have no effect: the file is in the Nix store.
          ''
      ) (lib.attrValues generator.files)
    ) (lib.attrValues cfg.generators);
  };
}
