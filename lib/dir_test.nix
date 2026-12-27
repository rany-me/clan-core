{
  lib ? import <nixpkgs/lib>,
}:
let
  septLibOrig = (import ./. { inherit lib; }).__unfix__;
  septLibWithFs =
    { virtual_fs }:
    lib.fix (
      lib.extends (
        final: _:
        let
          mock-core = {
            septLib = final;
            modules.sept.default = lib.modules.importApply ../modules/sept { sept = mock-core; };

            # Note: Can add other things to "sept"
            # ... Not needed for this test
          };
        in
        {
          sept = import ./sept {
            inherit lib;
            septLib = final;
            septModule = mock-core.modules.sept.default;
            # ---
            defaultNixpkgs = throw "Should not depend on nixos";
          };

          # Override septLib.fs for unit-testing against a virtual filesystem
          fs = import ./virtual-fs.nix { inherit lib; } {
            inherit rootPath virtual_fs;
            # Example of a passthru
            # passthru = [
            #   ".*inventory\.json$"
            # ];
          };
        }
      ) septLibOrig
    );

  rootPath = ./.;
in
{
  test_autoload_directories =
    let
      vsept =
        (septLibWithFs {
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
        }).sept
          {
            directory = rootPath;
            self = {
              inputs.nixpkgs.lib.version = "25.11";
            };
          };
    in
    {
      expr = lib.attrNames vsept.config.inventory.machines;
      expected = [
        "bar-machine"
        "foo-machine"
      ];
    };

  # Could probably be unified with the previous test
  # This is here for the sake to show that 'virtual_fs' is a test parameter
  test_files_are_not_machines =
    let
      vsept =
        (septLibWithFs {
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
        }).sept
          {
            directory = rootPath;
            self = {
              inputs.nixpkgs.lib.version = "25.11";
            };
          };
    in
    {
      inherit vsept;
      expr = {
        machines = lib.attrNames vsept.config.inventory.machines;
      };
      expected = {
        machines = [ ];
      };
    };
}
