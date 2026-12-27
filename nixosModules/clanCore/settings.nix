{ lib, ... }:
let
  inherit (lib) mkOption types;
in
{
  options.clan.core.settings = {
    directory = mkOption {
      type = types.path;
      readOnly = true;
      description = "The clan directory, which holds the vars and secrets.";
    };
    name = mkOption {
      type = types.str;
      readOnly = true;
      description = "The name of the clan.";
    };
    domain = mkOption {
      type = types.str;
      readOnly = true;
      description = "The domain of the clan.";
    };
    machine.name = mkOption {
      type = types.str;
      readOnly = true;
      description = "The name of the machine.";
    };
  };
}
