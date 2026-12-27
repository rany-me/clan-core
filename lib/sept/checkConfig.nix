{ lib }:
/**
  Function to assert sept configuration checks.

  Arguments:

  - 'checks' attribute of sept configuration
  - Any: the returned configuration (can be anything, is just passed through)
*/
checks:
lib.deepSeq (
  lib.mapAttrs (
    id: check:
    if check.ignore || check.assertion then
      null
    else
      throw "sept.checks.${id} failed with message\n${check.message}"
  ) checks
)
