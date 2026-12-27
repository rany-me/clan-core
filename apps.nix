{ lib, ... }:

{
  perSystem =
    { config, ... }:
    {
      apps = {
        sept = {
          type = "app";
          program = lib.getExe config.packages.sept;
        };
        default = config.apps.sept;
      };
    };
}
