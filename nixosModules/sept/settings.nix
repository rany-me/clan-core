{ lib, ... }:
let
  inherit (lib) mkOption types;
in
{
  options.sept.settings = {
    directory = mkOption {
      type = types.path;
      readOnly = true;
      description = "The sept directory, which holds the vars and secrets.";
    };
    name = mkOption {
      type = types.str;
      readOnly = true;
      description = "The name of the sept.";
    };
    domain = mkOption {
      type = types.str;
      readOnly = true;
      description = "The domain of the sept.";
    };
    machine.name = mkOption {
      type = types.str;
      readOnly = true;
      description = "The name of the machine.";
    };
  };
}
