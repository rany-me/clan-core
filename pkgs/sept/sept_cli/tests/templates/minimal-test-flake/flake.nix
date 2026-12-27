{
  inputs.sept.url = "https://github.com/rany-me/sept/archive/main.tar.gz";
  inputs.nixpkgs.follows = "sept/nixpkgs";

  outputs =
    inputs@{
      self,
      sept,
      nixpkgs,
      ...
    }:
    let
      lib = nixpkgs.lib;
      # Usage see: https://github.com/rany-me/sept/tree/main/docs/src
      fleet = sept.lib.sept {
        imports =
          lib.optionals (lib.pathExists ./sept.json) [
            (lib.importJSON ./sept.json)
          ]
          ++ lib.optionals (lib.pathExists ./sept.nix) [
            ./sept.nix
          ];
        inherit self;
        # Change this to your sept name
        # Setting a name is required
        meta.name = inputs.nixpkgs.lib.mkDefault "__sept__";
        meta.domain = inputs.nixpkgs.lib.mkDefault "changeme";
      };
    in
    {
      # all machines managed by Sept
      inherit (fleet.config) nixosConfigurations nixosModules septInternals;
      sept = fleet.config;
    };
}
