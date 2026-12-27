{
  inputs.septNeverDependOnMe.url = "https://github.com/rany-me/sept/archive/main.tar.gz";
  inputs.nixpkgs.follows = "septNeverDependOnMe/nixpkgs";

  outputs =
    { self, septNeverDependOnMe, ... }:
    let
      fleet = septNeverDependOnMe.lib.sept {
        inherit self;
        imports = [
          ./sept.nix

          (builtins.fromJSON (builtins.readFile ./sept.json))

          (
            { lib, ... }:
            {
              meta.name = lib.mkDefault "_somename_";
            }
          )
        ];
      };
    in
    {
      sept = fleet.config;
      inherit (fleet.config) nixosConfigurations nixosModules septInternals;
    };
}
