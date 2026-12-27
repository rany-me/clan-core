{
  lib,
  nix-unit,
  sept,
  mkShell,
  ruff,
  self,
  self',
}:

mkShell {
  name = "sept";
  packages = [
    (sept.pythonRuntime.withPackages (
      ps:
      with ps;
      [
        mypy
        pytest-cov
      ]
      ++ (sept.devshellPyDeps ps)
    ))
    ruff
    nix-unit
  ]
  ++ sept.runtimeDependencies
  ++ sept.testRuntimeDependencies;

  inputsFrom = [ self'.devShells.default ];

  SEPT_PROVIDED_PACKAGES = lib.concatStringsSep ":" (
    lib.attrNames sept.passthru.runtimeDependenciesMap
  );

  shellHook = ''
    export GIT_ROOT="$(git rev-parse --show-toplevel)"
    export PKG_ROOT="$GIT_ROOT/pkgs/sept"
    export PYTHONWARNINGS=error

    export SEPT_SRC_PATH="$GIT_ROOT"

     # used for tests without flakes
    export NIXPKGS=${self.inputs.nixpkgs.outPath}

    # Add current package to PYTHONPATH
    export PYTHONPATH="$PKG_ROOT''${PYTHONPATH:+:$PYTHONPATH:}"

    # Add sept command to PATH
    export PATH="$PKG_ROOT/bin":"$PATH"
  '';
}
