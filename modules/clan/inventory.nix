{ lib, ... }:
let
  inherit (lib) mkOption types;

  sshHost = mkOption {
    type = types.nullOr types.str;
    default = null;
  };

  machine = {
    options = {
      installedAt = mkOption {
        type = types.nullOr types.int;
        default = null;
        description = ''
          Unix time of the first installation, in seconds.

          Set by `clan machines install`.
        '';
      };
      deploy = {
        targetHost = sshHost // {
          example = "root@example.com:2222";
          description = ''
            SSH address of the host to deploy the machine to.

            Format: `user@host:port?SSH_OPTION=SSH_VALUE[&SSH_OPTION_2=VALUE_2]`
          '';
        };
        buildHost = sshHost // {
          example = "root@builder.example.com";
          description = ''
            SSH address of the host to build the machine on.

            Builds on the target host if unset. Same format as `deploy.targetHost`.
          '';
        };
        forwardAgent = mkOption {
          type = types.bool;
          default = false;
          description = ''
            Whether to forward the local SSH agent to the build and target hosts.

            This lets them fetch private flake inputs with your keys. Only enable it for
            hosts you trust: they can use the agent for as long as the connection is open.
          '';
        };
      };
    };
  };
in
{
  options.inventory = mkOption {
    type = types.submodule {
      options.machines = mkOption {
        type = types.lazyAttrsOf (types.submodule machine);
        default = { };
        description = ''
          What the CLI needs to know about each machine.

          Machines defined in `clan.machines` or as a directory in `machines/` are added
          by themselves. Their NixOS configuration belongs in `clan.machines`.
        '';
      };
    };
    default = { };
    description = ''
      The machines of the clan as seen by the CLI.

      Merged with `inventory.json` in the clan directory, which the CLI writes to.
    '';
  };
}
