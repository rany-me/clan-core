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
      clanCoreWithVendoredDeps = self'.packages.clan-core-flake.override {
        clanCore = self.filter {
          include = [
            "flake.nix"
            "lib"
            "modules"
            "nixosModules"
            "flake.lock"
            # needed by clan_lib/docs_test.py to validate CLI documentation links
            "docs/src"
          ];
        };
      };

    in
    {
      devShells.clan-cli = pkgs.callPackage ./shell.nix {
        inherit self' self;
        inherit (self'.packages) clan-cli;
      };
      packages = {
        clan-cli = pkgs.callPackage ./default.nix {
          # Nix 2.32-2.34 re-copy locked `path:` store inputs (the test nixpkgs)
          # on every eval, which made clan-pytest-with-core 10-20x slower.
          # 2.35 avoids the copy.
          nix = pkgs.nixVersions.nix_2_35;
          inherit (inputs) nixpkgs nix-select;
          inherit (self.legacyPackages.${system}) setupNixInNix;
          pythonRuntime = pkgs.python3;
          clan-core-path = clanCoreWithVendoredDeps;
          includedRuntimeDeps = [
            "age"
            "git"
            "nix"
          ];
        };
        clan-cli-full = pkgs.callPackage ./default.nix {
          inherit (inputs) nixpkgs nix-select;
          inherit (self.legacyPackages.${system}) setupNixInNix;
          clan-core-path = clanCoreWithVendoredDeps;
          pythonRuntime = pkgs.python3;
          includedRuntimeDeps = lib.importJSON ./clan_lib/nix/allowed-packages.json;
        };
        default = self'.packages.clan-cli;
      };

      checks = self'.packages.clan-cli.tests;
    };
}
