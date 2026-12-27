{
  imports = [
    ./installation/flake-module.nix
    ./update/flake-module.nix
  ];

  perSystem =
    {
      pkgs,
      lib,
      self',
      system,
      ...
    }:
    {
      checks = {
        all-packages = pkgs.linkFarm "all-packages" self'.packages;

        # Builds all nix-unit checks, which are defined as legacyPackages.evalCheck-<name>.
        # To run a single one:
        #   nix build .#legacyPackages.<system>.evalCheck-<name>
        eval-tests = pkgs.linkFarm "eval-tests-${system}" (
          lib.filterAttrs (name: _: lib.hasPrefix "evalCheck-" name) self'.legacyPackages
        );
      }
      // lib.mapAttrs' (name: lib.nameValuePair "devShell-${name}") self'.devShells;
    };
}
