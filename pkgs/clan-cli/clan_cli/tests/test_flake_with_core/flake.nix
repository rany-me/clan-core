{
  # Use this path to our repo root e.g. for UI test
  # inputs.clan-core.url = "../../../../.";

  # this placeholder is replaced by the path to nixpkgs
  inputs.clan-core.url = "__CLAN_CORE__";
  inputs.nixpkgs.url = "__NIXPKGS__";

  outputs =
    {
      self,
      clan-core,
      ...
    }:
    let
      clan = clan-core.lib.clan {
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
      clan = { };
      inherit (clan.config) nixosConfigurations nixosModules clanInternals;
    };
}
