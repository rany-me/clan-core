{
  config,
  sept,
  septLib,
  nixpkgs,
  lib,
  ...
}:
let
  inherit (config) directory;

  supportedSystems = [
    "x86_64-linux"
    "aarch64-linux"
    "riscv64-linux"
    "aarch64-darwin"
  ];

  # Bound here so that pkgsForSystem is called once per system
  pkgsFor = lib.genAttrs supportedSystems (
    system:
    let
      pkgs = config.pkgsForSystem system;
    in
    if pkgs != null then pkgs else nixpkgs.legacyPackages.${system}
  );

  # Keep all machine configuration in here: tests use the module on its own.
  machineModule = name: {
    imports = [
      sept.nixosModules.sept
      (config.machines.${name} or { })
    ];

    sept.settings = {
      inherit (config.meta) name domain;
      inherit directory;
      machine.name = name;
    };

    networking.hostName = lib.mkDefault name;
  };

  machineModules = lib.mapAttrs (name: _: machineModule name) config.inventory.machines;

  nixosConfigurations = lib.mapAttrs (
    _: module:
    nixpkgs.lib.nixosSystem {
      modules = [ module ];
      specialArgs = {
        inherit sept;
      }
      // config.specialArgs;
    }
  ) machineModules;

  inventoryFile = "${directory}/inventory.json";
in
{
  config = {
    specialArgs.self = lib.mkDefault config.self;

    inventory = lib.mkMerge [
      # As a function it is a module, which can have a location for error messages
      (lib.mkIf (lib.pathExists inventoryFile) (
        _: lib.setDefaultModuleLocation inventoryFile { config = lib.importJSON inventoryFile; }
      ))
      {
        machines = lib.mapAttrs (_: _: { }) config.machines;
      }
    ];

    # septLib.fs can be overridden in tests
    machines = lib.optionalAttrs (septLib.fs.pathExists "${directory}/machines") (
      lib.mapAttrs (name: _: {
        imports = lib.filter lib.pathExists [
          "${directory}/machines/${name}/configuration.nix"
          "${directory}/machines/${name}/hardware-configuration.nix"
          "${directory}/machines/${name}/disko.nix"
        ];
      }) (lib.filterAttrs (_: type: type == "directory") (septLib.fs.readDir "${directory}/machines"))
    );

    inherit nixosConfigurations;

    nixosModules = lib.mapAttrs' (name: lib.nameValuePair "sept-machine-${name}") machineModules;

    septInternals = {
      inherit (config) inventory secrets;

      # Path of the sept directory in the flake, empty if it is the root. Copies of the
      # flake, as in tests, can have a directory outside of it.
      relativeDirectory =
        let
          root = toString config.self + "/";
          path = toString directory;
        in
        lib.optionalString (lib.hasPrefix root path) (lib.removePrefix root path);

      # Unlike below, as configured: services differ between platforms
      state = lib.mapAttrs (_: machine: machine.config.sept.stateReport) nixosConfigurations;

      # Generators run on the admin machine, so the CLI needs every machine evaluated
      # with the packages of the system it runs on.
      machines = lib.genAttrs supportedSystems (
        system:
        lib.mapAttrs (
          _: machine:
          machine.extendModules {
            modules = [
              {
                nixpkgs.hostPlatform = lib.mkForce system;
                nixpkgs.pkgs = lib.mkForce pkgsFor.${system};
              }
            ];
          }
        ) nixosConfigurations
      );
    };
  };
}
