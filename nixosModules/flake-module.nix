{ inputs, ... }:
{
  flake.nixosModules.sept.imports = [
    ./sept
    inputs.sops-nix.nixosModules.sops
    inputs.disko.nixosModules.default
  ];
}
