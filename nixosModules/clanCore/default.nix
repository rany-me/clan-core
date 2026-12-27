{
  _class = "nixos";
  imports = [
    ./nixos-facter.nix
    ./settings.nix
    ./vars
  ];
}
