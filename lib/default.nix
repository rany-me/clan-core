{ lib }:
lib.fix (
  let
    f = clanLib: {
      # Lets tests and the flake extend the library
      __unfix__ = f;

      checkConfig = import ./clan/checkConfig.nix { inherit lib; };
      flake-inputs = import ./flake-inputs.nix { inherit lib clanLib; };
      flakes = import ./flakes.nix { inherit lib clanLib; };
      test = import ./test { inherit lib clanLib; };

      fs = {
        inherit (builtins) pathExists readDir;
      };
    };
  in
  f
)
