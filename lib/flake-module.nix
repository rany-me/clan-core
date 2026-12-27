{
  lib,
  inputs,
  self,
  ...
}:
let
  # lib.clan needs the flake, the rest of the library does not
  clanLib = lib.fix (
    lib.extends (final: _: {
      clan = import ./clan {
        inherit lib;
        clanLib = final;
        defaultNixpkgs = inputs.nixpkgs;
        clanModule = self.modules.clan.default;
      };
    }) (import ./default.nix { inherit lib; }).__unfix__
  );
in
{
  flake = {
    inherit clanLib;
    # convenience alias
    lib = clanLib;
  };

  perSystem =
    {
      pkgs,
      system,
      ...
    }:
    {
      # Run: nix-unit --extra-experimental-features flakes --flake .#legacyPackages.x86_64-linux.evalTests-build-clan
      legacyPackages.evalTests-build-clan = import ./tests.nix {
        inherit lib;
        clan-core = self;
      };

      legacyPackages.evalCheck-eval-lib-build-clan = clanLib.test.mkEvalCheck {
        inherit pkgs system;
        inputOverrides = clanLib.flake-inputs.getOverrides inputs;
        name = "eval-lib-build-clan";
        flakeAttr = "${
          self.filter {
            include = [
              "flake.nix"
              "lib"
              "nixosModules"
              "modules"
            ];
          }
        }#legacyPackages.${system}.evalTests-build-clan";
      };
    };
}
