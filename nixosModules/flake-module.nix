{ inputs, ... }:
{
  flake.nixosModules.sept.imports = [
    ./sept
    inputs.disko.nixosModules.default
  ];
}
