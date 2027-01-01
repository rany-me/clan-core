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

  # Where a file ends up depends on the machine, so this can't live in file.nix.
  fileModule =
    { config, ... }:
    let
      installed = cfg.secrets."vars/${config.rel_dir}/${config.name}" or null;
      publicValue = directory + "/vars/${config.rel_dir}/${config.name}/value";
    in
    lib.mkMerge [
      (lib.mkIf config.secret {
        path =
          if config.neededFor == "partitioning" then
            "/run/partitioning-secrets/${config.rel_dir}/${config.name}"
          else if config.neededFor == "activation" then
            "${cfg.secretUploadDirectory}/activation/${config.rel_dir}/${config.name}"
          else
            # Only there once the secret was generated
            (if installed == null then "/no-such-path" else installed.path);
        placeholder =
          if installed != null && config.neededFor == "services" then
            installed.placeholder
          else
            throw ''
              ${config.generatorName}/${config.name} cannot be used in a template. Generate it with
              `sept vars generate ${machineName}`. It must also be deployed and needed for services.
            '';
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
              throw "Please run `sept vars generate ${machineName}` as file was not found: ${config.path}"
            );
      })
    ];
in
{
  imports = [ ./secrets.nix ];

  options.sept.vars = {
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

        `sept vars generate` runs them and stores the results in the sept directory.
      '';
    };

    secretUploadDirectory = mkOption {
      type = types.path;
      default = lib.optionalString impermanence.enable impermanence.path + "/var/lib/sept-vars";
      defaultText = "`/var/lib/sept-vars`, under `sept.impermanence.path` if that is enabled";
      description = ''
        The directory on the machine that activation secrets are uploaded to, and the
        age private key if it is managed by the CLI.
      '';
    };
  };

  config = {
    warnings = lib.concatMap (
      generator:
      lib.concatMap (
        file:
        lib.optional (!file.secret && (file.owner != "root" || file.group != "root" || file.mode != "0400"))
          ''
            sept.vars.generators.${generator.name}.files.${file.name} is not secret, so
            its owner, group and mode have no effect: the file is in the Nix store.
          ''
      ) (lib.attrValues generator.files)
    ) (lib.attrValues cfg.generators);
  };
}
