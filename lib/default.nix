{ lib }:
lib.fix (
  let
    f = septLib: {
      # Lets tests and the flake extend the library
      __unfix__ = f;

      checkConfig = import ./sept/checkConfig.nix { inherit lib; };
      flake-inputs = import ./flake-inputs.nix { inherit lib septLib; };
      flakes = import ./flakes.nix { inherit lib septLib; };
      test = import ./test { inherit lib septLib; };

      fs = {
        inherit (builtins) pathExists readDir;
      };
    };
  in
  f
)
