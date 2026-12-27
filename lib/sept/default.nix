## WARNING: Do not add core logic here.
## This is only a wrapper such that 'sept' can be called as a function.
{
  lib,
  septLib,
  defaultNixpkgs,
  septModule,
}:
/**
  Evaluate a sept.

  Takes the options of the 'sept' module as function arguments. 'self', a reference
  to the current flake, is required.

  Returns the evaluated module: the flake outputs are in its 'config'.
*/
{
  self ? lib.warn "Argument: 'self' must be set" null,
  ...
}@m:
let
  configuration = lib.evalModules {
    class = "sept";
    specialArgs = {
      inherit self;
      nixpkgs = self.inputs.nixpkgs or defaultNixpkgs;
    };
    modules = [
      septModule
      m
    ];
  };
in
septLib.checkConfig configuration.config.checks configuration
