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
        self.septLib.test.mkEvalCheck {
          inherit pkgs system name;
          inputOverrides = self.septLib.flake-inputs.getOverrides inputs;
          flakeAttr = "${
            self.filter {
              include = [
                "flake.nix"
                "lib"
                "nixosModules/sept/vars"
              ];
            }
          }#legacyPackages.${system}.evalTests-${name}";
        };
    in
    {
      legacyPackages = {
        evalTests-vars-generator = import ./generator-test.nix { inherit lib pkgs; };
        evalTests-generators-to-secrets = import ./generators-to-secrets-test.nix { inherit lib; };

        # Run: nix build .#legacyPackages.x86_64-linux.evalCheck-vars-generator
        evalCheck-vars-generator = mkEvalCheck "vars-generator";
        evalCheck-generators-to-secrets = mkEvalCheck "generators-to-secrets";
      };
    };
}
