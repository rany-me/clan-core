# A file of a generator, i.e. an entry of sept.vars.generators.<name>.files
{ lib, config, ... }:
let
  inherit (lib) mkOption;
  inherit (lib.types)
    bool
    nullOr
    path
    str
    ;
in
{
  options = {
    name = mkOption {
      type = str;
      description = ''
        name of the file
      '';
      readOnly = true;
      default = config._module.args.name;
      defaultText = "Name of the file";
    };
    rel_dir = mkOption {
      type = str;
      description = ''
        Subdirectory of this generator under `vars/`.

        Either `per-machine/{machine}/{generator}` or `shared/{generator}`.
      '';
      internal = true;
      visible = false;
    };

    generatorName = mkOption {
      type = str;
      description = ''
        name of the generator
      '';
      # This must be set by the 'generator' (parent of this submodule)
      default = throw "generatorName must be set by the generator";
      defaultText = "Name of the generator that generates this file";
    };
    secret = mkOption {
      description = ''
        Whether the file should be treated as a secret.
      '';
      type = bool;
      default = true;
    };
    flakePath = mkOption {
      description = ''
        The path to the file containing the content of the generated value.
        This will be set automatically
      '';
      type = nullOr path;
      default = null;
    };
    path = mkOption {
      description = ''
        The path to the file containing the content of the generated value.
        This will be set automatically
      '';
      type = str;
      defaultText = ''
        builtins.path {
          name = "''${config.rel_dir}_''${config.name}";
          path = config.flakePath;
        }
      '';
      default =
        if config.flakePath == null then
          throw "flakePath must be set before accessing path"
        else if !builtins.pathExists config.flakePath then
          throw "File '${config.name}' at '${config.rel_dir}' does not exist. Try running 'sept vars generate' first."
        else
          builtins.path {
            # rel_dir + name is unique.
            # rel_dir contains "/", which is illegal in a store name.
            name = lib.strings.sanitizeDerivationName "${config.rel_dir}_${config.name}";
            path = config.flakePath;
          };
    };
    exists = mkOption {
      description = ''
        Returns true if the file exists. This is used to guard against reading not set value in evaluation.
        This currently only works for non secret files.
      '';
      type = bool;
      default = if config.secret then throw "Cannot determine existence of secret file" else false;
      defaultText = "Throws error because the existence of a secret file cannot be determined";
    };
    placeholder = mkOption {
      description = ''
        Stands for the content of the secret in `sept.vars.templates`.
      '';
      type = nullOr str;
      default = null;
      defaultText = "A string that is replaced on the machine, or null if the file is not secret";
    };
    value =
      mkOption {
        description = ''
          The content of the generated value.
          Only available if the file is not secret.
        '';
        type = str;
        defaultText = "Throws error because the value of a secret file is not accessible";
      }
      // lib.optionalAttrs config.secret {
        default = throw "Cannot access value of secret file";
      };
  };
}
