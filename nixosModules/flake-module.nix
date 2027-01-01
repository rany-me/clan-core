{ inputs, ... }:
{
  flake.nixosModules.sept.imports = [
    ./sept
    inputs.disko.nixosModules.default
    # As a path, so that importing it twice is harmless
    "${inputs.impermanence}/nixos.nix"
  ];
}
