{ ... }:
{
  /**
    Generate nix-unit input overrides for tests

    # Example
    ```nix
    inputOverrides = septLib.flake-inputs.getOverrides inputs;
    ```
  */
  getOverrides =
    inputs:
    builtins.concatStringsSep " " (
      builtins.map (input: " --override-input ${input} ${inputs.${input}}") (
        builtins.filter (name: name != "self") (builtins.attrNames inputs)
      )
    );
}
