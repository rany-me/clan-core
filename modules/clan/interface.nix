{
  config,
  lib,
  self,
  ...
}:
let
  inherit (lib) mkOption types;

  # Results, which consumers re-export as flake outputs.
  output = mkOption {
    visible = false;
    type = types.lazyAttrsOf types.raw;
    default = { };
  };
in
{
  options = {
    self = mkOption {
      type = types.raw;
      default = self;
      defaultText = "Reference to the current flake";
      description = "The flake that contains the clan.";
    };

    directory = mkOption {
      type = types.path;
      default = toString config.self;
      defaultText = "Root directory of the flake";
      description = ''
        The directory containing the clan.

        This is where `machines/`, `vars/`, `sops/` and `inventory.json` are looked up.
      '';
    };

    meta = {
      name = mkOption {
        type = types.strMatching "[a-zA-Z0-9_-]*";
        example = "my_clan";
        description = "Name of the clan.";
      };
      domain = mkOption {
        type = types.strMatching "^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*$";
        default = "clan";
        example = "example.com";
        description = ''
          Domain of the clan.

          Machines can read it from `clan.core.settings.domain`.
        '';
      };
    };

    machines = mkOption {
      type = types.attrsOf types.deferredModule;
      default = { };
      description = "The NixOS configuration of each machine.";
      example = lib.literalExpression ''
        {
          my-machine = {
            imports = [ ./modules/base.nix ];
          };
        }
      '';
    };

    specialArgs = mkOption {
      type = types.attrsOf types.raw;
      default = { };
      description = "Extra arguments passed to the modules of every machine.";
    };

    pkgsForSystem = mkOption {
      type = types.functionTo (types.nullOr types.attrs);
      default = _system: null;
      defaultText = "system: null";
      description = ''
        A function from a system to the package set that vars generators run with.

        Return `null` to use the `legacyPackages` of the nixpkgs input.
      '';
      example = lib.literalExpression ''
        system: import nixpkgs { inherit system; config.allowUnfree = true; }
      '';
    };

    secrets = mkOption {
      type = types.submodule ./secrets.nix;
      default = { };
      description = "Settings for encrypting and decrypting secrets with the CLI.";
    };

    checks = mkOption {
      type = types.attrsOf (
        types.submodule {
          options = {
            ignore = mkOption {
              type = types.bool;
              default = false;
              description = "Whether to skip this check.";
            };
            assertion = mkOption {
              type = types.bool;
              readOnly = true;
              description = "The condition that must hold.";
            };
            message = mkOption {
              type = types.str;
              description = "Message shown when the assertion is false.";
            };
          };
        }
      );
      default = { };
      description = ''
        Assertions about the clan.

        Evaluation is aborted with the message if one of them does not hold.
      '';
    };

    nixosConfigurations = output;
    nixosModules = output;

    # Read by the CLI
    clanInternals = mkOption {
      visible = false;
      type = types.lazyAttrsOf types.raw;
      default = { };
    };
  };
}
