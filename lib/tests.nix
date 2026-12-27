{
  lib,
  clan-core,
}:
let
  # Shallowly force all attribute values to be evaluated.
  shallowForceAllAttributes = lib.foldlAttrs (
    _acc: _name: value:
    lib.seq value true
  ) true;
  inherit (clan-core.clanLib) clan;
in
#######
{
  autoloading = import ./dir_test.nix { inherit lib; };
  test_missing_self =
    let
      eval = clan {
        meta.name = "test";
        directory = ./.;
      };
    in
    {
      expr = shallowForceAllAttributes eval.config;
      expected = true;
    };

  test_only_required =
    let
      eval = clan {
        self = {
          inputs = { };
          outPath = ./.;
        };
        meta.name = "test";
      };
    in
    {
      expr = shallowForceAllAttributes eval.config;
      expected = true;
    };

  test_all_simple =
    let
      eval = clan {
        self = {
          inputs = { };
        };
        directory = ./.;
        machines = { };
        meta.name = "test";
      };
    in
    {
      expr = eval.config ? inventory;
      expected = true;
    };

  test_single_letter_domain =
    let
      eval = clan {
        self = {
          inputs = { };
        };
        directory = ./.;
        meta.name = "test";
        meta.domain = "x";
      };
    in
    {
      expr = eval.config.meta.domain;
      expected = "x";
    };

  test_fn_simple =
    let
      eval = clan {
        self = {
          inputs = { };
        };
        directory = ./.;
        meta.name = "test";
      };
    in
    {
      expr = lib.isAttrs eval.config.clanInternals;
      expected = true;
    };

  # What the CLI reads
  test_clan_internals =
    let
      eval = clan {
        self = {
          inputs = { };
          outPath = ./.;
        };
        directory = ./clan;
        meta.name = "test";
        secrets.age.plugins = [ "age-plugin-yubikey" ];
        inventory.machines.jon.deploy.targetHost = "root@jon";
        machines.jon.nixpkgs.hostPlatform = "x86_64-linux";
      };
      inherit (eval.config) clanInternals;
    in
    {
      expr = {
        inherit (clanInternals) relativeDirectory;
        inherit (clanInternals.secrets.age) plugins;
        inherit (clanInternals.inventory) machines;
        # Built for the machine the CLI runs on, whatever the host's platform
        system = clanInternals.machines.aarch64-linux.jon.pkgs.stdenv.hostPlatform.system;
      };
      expected = {
        relativeDirectory = "clan";
        plugins = [ "age-plugin-yubikey" ];
        machines.jon = {
          deploy = {
            targetHost = "root@jon";
            buildHost = null;
            forwardAgent = false;
          };
          installedAt = null;
        };
        system = "aarch64-linux";
      };
    };

  # Machines can be imported by the user, for example into tests
  test_machines_are_modules =
    let
      eval = clan {
        self = {
          inputs = { };
        };
        directory = ./.;
        meta.name = "test";
        machines.jon = { };
      };
    in
    {
      expr = builtins.attrNames eval.config.nixosModules;
      expected = [ "clan-machine-jon" ];
    };

  test_clan_all_machines =
    let
      eval = clan {
        self = {
          inputs = { };
        };
        directory = ./.;
        meta.name = "test";

        inventory.machines.machine1 = { };
        machines.machine2 = { };
      };
    in
    {
      expr = builtins.attrNames eval.config.nixosConfigurations;
      expected = [
        "machine1"
        "machine2"
      ];
    };

  test_clan_specialArgs =
    let
      eval = clan {
        self = {
          inputs = { };
        };
        directory = ./.;
        meta.name = "test";
        specialArgs.foo = "dream2nix";
        machines.machine2 =
          { foo, ... }:
          {
            networking.hostName = foo;
            nixpkgs.hostPlatform = "x86_64-linux";
          };
      };
    in
    {
      expr = eval.config.nixosConfigurations.machine2.config.networking.hostName;
      expected = "dream2nix";
    };

  test_clan_check_simple_fail =
    let
      eval = clan {
        checks.constFail = {
          assertion = false;
          message = "This is a constant failure";
        };
      };
    in
    {
      result = eval;
      expr = eval.config;
      expectedError.type = "ThrownError";
      expectedError.msg = "This is a constant failure";
    };
  test_clan_check_simple_pass =
    let
      eval = clan {
        checks.constFail = {
          assertion = true;
          message = "This is a constant success";
        };
      };
    in
    {
      result = eval;
      expr = lib.seq eval.config 42;
      expected = 42;
    };

  test_clan_all_machines_laziness =
    let
      eval = clan {
        self = {
          inputs = { };
        };
        directory = ./.;
        meta.name = "test";

        machines.machine1.non_existent_option = throw "eval error";
      };
    in
    {
      expr = builtins.attrNames eval.config.nixosConfigurations;
      expected = [
        "machine1"
      ];
    };
}
