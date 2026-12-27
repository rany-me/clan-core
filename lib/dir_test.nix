{
  lib ? import <nixpkgs/lib>,
}:
let
  clanLibOrig = (import ./. { inherit lib; }).__unfix__;
  clanLibWithFs =
    { virtual_fs }:
    lib.fix (
      lib.extends (
        final: _:
        let
          mock-core = {
            clanLib = final;
            modules.clan.default = lib.modules.importApply ../modules/clan { clan-core = mock-core; };

            # Note: Can add other things to "clan-core"
            # ... Not needed for this test
          };
        in
        {
          clan = import ./clan {
            inherit lib;
            clanLib = final;
            clanModule = mock-core.modules.clan.default;
            # ---
            defaultNixpkgs = throw "Should not depend on nixos";
          };

          # Override clanLib.fs for unit-testing against a virtual filesystem
          fs = import ./virtual-fs.nix { inherit lib; } {
            inherit rootPath virtual_fs;
            # Example of a passthru
            # passthru = [
            #   ".*inventory\.json$"
            # ];
          };
        }
      ) clanLibOrig
    );

  rootPath = ./.;
in
{
  test_autoload_directories =
    let
      vclan =
        (clanLibWithFs {
          virtual_fs = {
            "machines" = {
              type = "directory";
            };
            "machines/foo-machine" = {
              type = "directory";
            };
            "machines/bar-machine" = {
              type = "directory";
            };
          };
        }).clan
          {
            directory = rootPath;
            self = {
              inputs.nixpkgs.lib.version = "25.11";
            };
          };
    in
    {
      expr = lib.attrNames vclan.config.inventory.machines;
      expected = [
        "bar-machine"
        "foo-machine"
      ];
    };

  # Could probably be unified with the previous test
  # This is here for the sake to show that 'virtual_fs' is a test parameter
  test_files_are_not_machines =
    let
      vclan =
        (clanLibWithFs {
          virtual_fs = {
            "machines" = {
              type = "directory";
            };
            "machines/foo.nix" = {
              type = "file";
            };
            "machines/bar.nix" = {
              type = "file";
            };
          };
        }).clan
          {
            directory = rootPath;
            self = {
              inputs.nixpkgs.lib.version = "25.11";
            };
          };
    in
    {
      inherit vclan;
      expr = {
        machines = lib.attrNames vclan.config.inventory.machines;
      };
      expected = {
        machines = [ ];
      };
    };
}
