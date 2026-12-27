{
  description = "Manage a fleet of NixOS machines";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";

    flake-parts.url = "github:hercules-ci/flake-parts";
    flake-parts.inputs.nixpkgs-lib.follows = "nixpkgs";

    disko.url = "github:nix-community/disko";
    disko.inputs.nixpkgs.follows = "nixpkgs";

    sops-nix.url = "github:Mic92/sops-nix";
    sops-nix.inputs.nixpkgs.follows = "nixpkgs";

    systems.url = "github:nix-systems/default/future-26.11";

    treefmt-nix.url = "github:numtide/treefmt-nix";
    treefmt-nix.inputs.nixpkgs.follows = "nixpkgs";

    nix-select.url = "github:rany-me/nix-select";
    nix-select.inputs.nixpkgs.follows = "nixpkgs";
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
