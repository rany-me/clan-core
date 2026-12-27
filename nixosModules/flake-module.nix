{ inputs, ... }:
{
  flake.nixosModules.clanCore.imports = [
    ./clanCore
    inputs.sops-nix.nixosModules.sops
    inputs.disko.nixosModules.default
  ];
}
