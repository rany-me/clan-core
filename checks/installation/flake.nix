{
  inputs.clan-core.url = "https://__replace__";
  inputs.nixpkgs.url = "https://__replace__";
  inputs.clan-core.inputs.nixpkgs.follows = "nixpkgs";
  inputs.systems.url = "https://__systems__";
  inputs.systems.flake = false;

  outputs =
    {
      self,
      clan-core,
      nixpkgs,
      systems,
      ...
    }:
    let
      inherit (nixpkgs) lib;

      linuxSystems = lib.filter (lib.hasSuffix "linux") (import systems);

      installationMachine = import ./installation-machine.nix { inherit clan-core; };

      # Does not pre-bake a facter report; the test runs `clan machines
      # init-hardware-config` against it to materialise hardware data inside the sandbox.
      withoutSystemMachines.test-install-machine-without-system = {
        nixpkgs.hostPlatform = lib.head linuxSystems;
        imports = [ installationMachine ];
      };

      # Per-system pre-built variants. Their toplevels are pulled into
      # closureInfo so the in-test `clan machines install` step (with
      # nixos-facter) does not have to rebuild from source.
      perSystemMachines = lib.listToAttrs (
        map (system: {
          name = "test-install-machine-${system}";
          value = {
            hardware.facter.reportPath = import ./facter-report.nix system;
            nixpkgs.hostPlatform = system;
            imports = [ installationMachine ];
          };
        }) linuxSystems
      );

      machines = withoutSystemMachines // perSystemMachines;

      clan = clan-core.lib.clan {
        inherit self;
        inherit machines;
        meta.name = "test-installation";
      };
    in
    {
      inherit (clan.config) nixosConfigurations nixosModules clanInternals;
    };
}
