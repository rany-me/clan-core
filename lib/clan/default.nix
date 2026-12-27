## WARNING: Do not add core logic here.
## This is only a wrapper such that 'clan' can be called as a function.
{
  lib,
  clanLib,
  defaultNixpkgs,
  clanModule,
}:
/**
  Evaluate a clan.

  Takes the options of the 'clan' module as function arguments. 'self', a reference
  to the current flake, is required.

  Returns the evaluated module: the flake outputs are in its 'config'.
*/
{
  self ? lib.warn "Argument: 'self' must be set" null,
  ...
}@m:
let
  configuration = lib.evalModules {
    class = "clan";
    specialArgs = {
      inherit self;
      nixpkgs = self.inputs.nixpkgs or defaultNixpkgs;
    };
    modules = [
      clanModule
      m
    ];
  };
in
clanLib.checkConfig configuration.config.checks configuration
