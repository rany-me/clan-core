{
  self,
  inputs,
  lib,
  ...
}:
{
  perSystem =
    { system, pkgs, ... }:
    let
      mkEvalCheck =
        name:
        self.clanLib.test.mkEvalCheck {
          inherit pkgs system name;
          inputOverrides = self.clanLib.flake-inputs.getOverrides inputs;
          flakeAttr = "${
            self.filter {
              include = [
                "flake.nix"
                "lib"
                "nixosModules/clanCore/vars"
              ];
            }
          }#legacyPackages.${system}.evalTests-${name}";
        };
    in
    {
      legacyPackages = {
        evalTests-vars-generator = import ./generator-test.nix { inherit lib pkgs; };
        evalTests-generators-to-sops = import ./generators-to-sops-test.nix { inherit lib; };

        # Run: nix build .#legacyPackages.x86_64-linux.evalCheck-vars-generator
        evalCheck-vars-generator = mkEvalCheck "vars-generator";
        evalCheck-generators-to-sops = mkEvalCheck "generators-to-sops";
      };
    };
}
