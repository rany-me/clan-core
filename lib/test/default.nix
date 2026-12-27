_: {
  baseTest = import ./test-base.nix;
  mkEvalCheck = import ./mkEvalCheck.nix;
  minifyModule = ./minify.nix;
}
