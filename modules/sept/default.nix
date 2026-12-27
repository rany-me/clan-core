# The 'sept' module evaluated by lib.sept
{ sept }:
{
  _class = "sept";
  _module.args = {
    inherit sept;
    inherit (sept) septLib;
  };
  imports = [
    ./interface.nix
    ./inventory.nix
    ./module.nix
    ./checks.nix
  ];
}
