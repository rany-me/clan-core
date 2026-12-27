{ self, lib, ... }:
{
  perSystem =
    { pkgs, self', ... }:
    let
      eval = self.lib.sept {
        self = { };
        directory = ./.;
        meta.name = "docs";
        machines.docs.nixpkgs.hostPlatform = "x86_64-linux";
      };

      # Link to the source instead of to a store path
      transformOptions =
        opt:
        opt
        // {
          # Internals of the module system
          visible = (opt.visible or true) && !lib.hasInfix "_module" opt.name;
          declarations = map (
            declaration:
            let
              path = lib.removePrefix "${self}/" (toString declaration);
            in
            {
              name = path;
              url = "https://github.com/rany-me/sept/blob/main/${path}";
            }
          ) opt.declarations;
        };

      optionsMarkdown =
        options:
        (pkgs.nixosOptionsDoc {
          inherit options transformOptions;
          warningsAreErrors = true;
        }).optionsCommonMark;
    in
    {
      packages = {
        module-docs = pkgs.linkFarm "module-docs" {
          "sept.nix.md" = optionsMarkdown (removeAttrs eval.options [ "_module" ]);
          "nixos.md" = optionsMarkdown { inherit (eval.config.nixosConfigurations.docs.options) sept; };
        };

        sept-docs = pkgs.runCommand "sept-docs" { nativeBuildInputs = [ pkgs.python3 ]; } ''
          export PYTHONPATH=${self'.packages.sept}/${pkgs.python3.sitePackages}
          COLUMNS=80 NO_COLOR=1 python ${./cli.py} "$out"
        '';
      };
    };
}
