{
  inputs,
  self,
  lib,
  ...
}:
{
  perSystem =
    {
      self',
      pkgs,
      system,
      ...
    }:
    let
      septSrcWithVendoredDeps = self'.packages.sept-flake.override {
        septSrc = self.filter {
          include = [
            "flake.nix"
            "lib"
            "modules"
            "nixosModules"
            "flake.lock"
            # needed by sept_lib/docs_test.py to validate CLI documentation links
            "docs/src"
          ];
        };
      };

    in
    {
      devShells.sept = pkgs.callPackage ./shell.nix {
        inherit self' self;
        inherit (self'.packages) sept;
      };
      packages = {
        sept = pkgs.callPackage ./default.nix {
          # Nix 2.32-2.34 re-copy locked `path:` store inputs (the test nixpkgs)
          # on every eval, which made sept-pytest-with-core 10-20x slower.
          # 2.35 avoids the copy.
          nix = pkgs.nixVersions.nix_2_35;
          inherit (inputs) nixpkgs nix-select;
          inherit (self.legacyPackages.${system}) setupNixInNix;
          pythonRuntime = pkgs.python3;
          sept-src-path = septSrcWithVendoredDeps;
          includedRuntimeDeps = [
            "age"
            "git"
            "nix"
          ];
        };
        sept-full = pkgs.callPackage ./default.nix {
          inherit (inputs) nixpkgs nix-select;
          inherit (self.legacyPackages.${system}) setupNixInNix;
          sept-src-path = septSrcWithVendoredDeps;
          pythonRuntime = pkgs.python3;
          includedRuntimeDeps = lib.importJSON ./sept_lib/nix/allowed-packages.json;
        };
        default = self'.packages.sept;
      };

      checks = self'.packages.sept.tests;
    };
}
