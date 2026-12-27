{
  lib,
  inputs,
  self,
  ...
}:
let
  # lib.sept needs the flake, the rest of the library does not
  septLib = lib.fix (
    lib.extends (final: _: {
      sept = import ./sept {
        inherit lib;
        septLib = final;
        defaultNixpkgs = inputs.nixpkgs;
        septModule = self.modules.sept.default;
      };
    }) (import ./default.nix { inherit lib; }).__unfix__
  );
in
{
  flake = {
    inherit septLib;
    # convenience alias
    lib = septLib;
  };

  perSystem =
    {
      pkgs,
      system,
      ...
    }:
    {
      # Run: nix-unit --extra-experimental-features flakes --flake .#legacyPackages.x86_64-linux.evalTests-build-sept
      legacyPackages.evalTests-build-sept = import ./tests.nix {
        inherit lib;
        flake = self;
      };

      legacyPackages.evalCheck-eval-lib-build-sept = septLib.test.mkEvalCheck {
        inherit pkgs system;
        inputOverrides = septLib.flake-inputs.getOverrides inputs;
        name = "eval-lib-build-sept";
        flakeAttr = "${
          self.filter {
            include = [
              "flake.nix"
              "lib"
              "nixosModules"
              "modules"
            ];
          }
        }#legacyPackages.${system}.evalTests-build-sept";
      };
    };
}
