# This file maps generators to sops.secrets
{
  lib ? import <nixpkgs/lib>,
  # Can be mocked for testing
  pathExists ? builtins.pathExists,
  path ? builtins.path,
}:
let
  inherit (lib)
    filterAttrs
    mapAttrsToList
    ;

  relevantFiles = filterAttrs (
    _name: f: f.secret && f.deploy && (f.neededFor == "users" || f.neededFor == "services")
  );

  extractSecretDefinitions =
    generators:
    builtins.concatLists (
      mapAttrsToList (
        gen_name: generator:
        mapAttrsToList (fname: file: {
          name = fname;
          generator = gen_name;
          neededForUsers = file.neededFor == "users";
          inherit (generator) share;
          inherit (file)
            owner
            group
            mode
            restartUnits
            rel_dir
            ;
        }) (relevantFiles generator.files)
      ) generators
    );

  mapGeneratorsToSopsSecrets =
    {
      directory,
      generators,
    }:
    let
      getSecretPath = secret: "${directory}/vars/${secret.rel_dir}/${secret.name}/secret";
    in
    lib.listToAttrs (
      map (secret: {
        name = "vars/${secret.rel_dir}/${secret.name}";
        value = {
          inherit (secret)
            owner
            group
            mode
            neededForUsers
            restartUnits
            ;
          # builtins.path: aliased to override during unit-testing
          # Needed because it requires the file to exist at eval time
          sopsFile = path {
            name = lib.strings.sanitizeDerivationName "${secret.rel_dir}_${secret.name}";
            path = getSecretPath secret;
          };
          format = "binary";
        };
      }) (builtins.filter (x: pathExists (getSecretPath x)) (extractSecretDefinitions generators))
    );
in
mapGeneratorsToSopsSecrets
