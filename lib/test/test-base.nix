test:
{ pkgs, self, ... }:
let
  nixos-lib = import (pkgs.path + "/nixos/lib") { };
in
(nixos-lib.runTest {
  hostPkgs = pkgs;
  # speed-up evaluation
  defaults =
    { config, ... }:
    {
      imports = [
        self.septLib.test.minifyModule
      ];
      nix.settings.min-free = 0;
      system.stateVersion = config.system.nixos.release;
    };

  # to accept external dependencies such as disko
  node.specialArgs.self = self;
  imports = [ test ];
}).config.result
