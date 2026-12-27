{ self, ... }:
let
  inherit (self.septLib.flakes)
    mkOfflineFlakeLock
    ;
in
{
  perSystem =
    {
      pkgs,
      ...
    }:
    {
      packages.sept-flake =
        let
          package =
            {
              septSrc,
            }:
            pkgs.runCommand "sept-flake"
              {
                buildInputs = [
                  pkgs.findutils
                  pkgs.git
                  pkgs.jq
                  pkgs.nix
                ];
              }
              ''
                set -e
                export HOME=$(realpath .)
                export NIX_STATE_DIR=$HOME
                export NIX_STORE_DIR=$HOME
                cp -r ${septSrc} $out
                chmod +w -R $out
                cp ${mkOfflineFlakeLock self} $out/flake.lock
                nix flake lock $out --extra-experimental-features 'nix-command flakes'
                septSrcHash=$(nix hash path ${septSrc} --extra-experimental-features 'nix-command')
              '';
        in
        pkgs.callPackage package {
          septSrc = self.filter {
            name = "sept-source-without-tests";
            exclude = [
              (
                _root: path: _type:
                (builtins.match ".*/test_[^/]+\\.py" path) != null # matches test_*.py
                || (builtins.match ".*/[^/]+_test\\.py" path) != null # matches *_test.py
              )
              # exclude all pkgs/sept/sept_cli/tests, except flake-module.nix
              (
                _root: path: _type:
                (builtins.match ".*/pkgs/sept/sept_cli/tests/.*" path) != null
                && (builtins.match ".*/pkgs/sept/sept_cli/tests/flake-module\\.nix" path) == null
              )
            ];
          };
        };
    };
}
