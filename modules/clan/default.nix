# The 'clan' module evaluated by lib.clan
{ clan-core }:
{
  _class = "clan";
  _module.args = {
    inherit clan-core;
    inherit (clan-core) clanLib;
  };
  imports = [
    ./interface.nix
    ./inventory.nix
    ./module.nix
    ./checks.nix
  ];
}
