{
  description = "Manage a fleet of NixOS machines";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";

    flake-parts.url = "github:hercules-ci/flake-parts";
    flake-parts.inputs.nixpkgs-lib.follows = "nixpkgs";

    disko.url = "github:nix-community/disko";
    disko.inputs.nixpkgs.follows = "nixpkgs";

    impermanence.url = "github:nix-community/impermanence";
    impermanence.inputs.nixpkgs.follows = "";
    impermanence.inputs.home-manager.follows = "";

    systems.url = "github:nix-systems/default/future-26.11";

    treefmt-nix.url = "github:numtide/treefmt-nix";
    treefmt-nix.inputs.nixpkgs.follows = "nixpkgs";
  };

  outputs =
    inputs@{ flake-parts, systems, ... }:
    flake-parts.lib.mkFlake { inherit inputs; } (
      { lib, ... }:
      {
        systems = import systems;
        imports = [
          flake-parts.flakeModules.modules
        ]
        # The eval checks copy only the files they need, so tolerate missing ones.
        ++ lib.filter lib.pathExists [
          ./apps.nix
          ./checks/flake-module.nix
          ./devShell.nix
          ./lib/filter-sept/flake-module.nix
          ./lib/flake-module.nix
          ./modules/flake-module.nix
          ./nixosModules/sept/vars/flake-module.nix
          ./nixosModules/flake-module.nix
          ./pkgs/flake-module.nix
        ]
        # treefmt-nix is optional: consumers can point the input at nothing.
        ++ lib.optional (
          lib.pathExists ./formatter.nix && inputs.treefmt-nix ? flakeModule
        ) ./formatter.nix;
      }
    );
}
