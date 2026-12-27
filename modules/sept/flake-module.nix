{ self, lib, ... }:
{
  flake.modules.sept.default = lib.modules.importApply ./default.nix { sept = self; };
}
