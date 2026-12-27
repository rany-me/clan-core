{
  # Use this path to our repo root e.g. for UI test
  # inputs.sept.url = "../../../../.";

  # this placeholder is replaced by the path to nixpkgs
  inputs.sept.url = "__SEPT_SRC__";
  inputs.nixpkgs.url = "__NIXPKGS__";

  outputs =
    {
      self,
      sept,
      ...
    }:
    let
      fleet = sept.lib.sept {
        inherit self;
        meta.name = "test_flake_with_core";
        # Don't quote this will be replaced by the inventory expression
        # Not a string!
        inventory = __INVENTORY_EXPR__;
        imports = [
          {
            inventory.machines.vm1.deploy.targetHost = "root@vm1.example";
            inventory.machines.vm2.deploy.targetHost = "root@vm2.example";
          }
        ];
        machines = {
          vm1 =
            { config, ... }:
            {
              nixpkgs.hostPlatform = "x86_64-linux";
              system.stateVersion = config.system.nixos.release;

              networking.useDHCP = false;
            };
          vm2 =
            { config, ... }:
            {
              nixpkgs.hostPlatform = "x86_64-linux";
              system.stateVersion = config.system.nixos.release;
            };
        };
      };
    in
    {
      sept = { };
      inherit (fleet.config) nixosConfigurations nixosModules septInternals;
    };
}
