{ lib, nixpkgs, ... }:
{
  checks.minNixpkgsVersion = {
    assertion = lib.versionAtLeast nixpkgs.lib.version "25.11";
    message = ''
      Nixpkgs version: ${nixpkgs.lib.version} is incompatible with sept. (>= 25.11 is recommended)
      ---
      Your version of 'nixpkgs' seems too old for sept.
      Please read: https://github.com/rany-me/sept/blob/main/docs/src/getting-started/quick-start.md

      You can ignore this check by setting:
      sept.checks.minNixpkgsVersion.ignore = true;
      ---
    '';
  };
}
