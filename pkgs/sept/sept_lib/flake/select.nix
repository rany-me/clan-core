/**
  applySelectors :: [ Selector ] -> dict/list -> Any

  Selects values from nested lists and attribute sets. The selectors are the
  output of `parse_selector` in flake.py, which also embeds this file as text
  into the expression it evaluates, so it can't import other files.

  Example:
    applySelectors [ { type = "all"; } { type = "str"; value = "foo"; } ] { x.foo = "bar"; }
  => { x = "bar"; }
*/
selectors: obj:
let
  recurse =
    selectors: idx: obj:
    if builtins.length selectors == idx then
      obj

    else
      let
        selector = builtins.elemAt selectors idx;
        toInt =
          str:
          let
            x = builtins.fromJSON str;
          in
          if builtins.isInt x then x else throw "cannot convert ${str} to int";
      in
      # lists
      if builtins.isList obj then
        if selector.type == "all" then
          builtins.map (item: recurse selectors (idx + 1) item) obj
        else if selector.type == "str" then
          recurse selectors (idx + 1) (builtins.elemAt obj (toInt selector.value))
        else if selector.type == "set" then
          let
            listSelectors = builtins.map (
              x:
              if x.type == "str" then
                toInt x.value
              else if x.type == "maybe" then
                throw "maybe type not supported for lists in set"
              else
                throw "unexpected type ${x.type}"
            ) selector.value;
          in
          builtins.map (i: recurse selectors (idx + 1) (builtins.elemAt obj i)) listSelectors
        else if selector.type == "maybe" then
          if (builtins.length obj) > (toInt selector.value) then
            [ (recurse selectors (idx + 1) (builtins.elemAt obj (toInt selector.value))) ]
          else
            [ ]
        else
          throw "unexpected type ${selector.type}"

      # attrs
      else if builtins.isAttrs obj then
        if selector.type == "all" then
          builtins.mapAttrs (_: v: recurse selectors (idx + 1) v) obj
        else if selector.type == "str" then
          recurse selectors (idx + 1) (builtins.getAttr selector.value obj)
        else if selector.type == "set" then
          let
            attrsAvailable = builtins.filter (
              x: (x.type == "str") || (builtins.hasAttr x.value obj)
            ) selector.value;
            filteredAttrs = builtins.listToAttrs (
              map (x: {
                name = x.value;
                value = builtins.getAttr x.value obj;
              }) attrsAvailable
            );
          in
          builtins.mapAttrs (_: v: recurse selectors (idx + 1) v) filteredAttrs
        else if selector.type == "maybe" then
          if builtins.hasAttr selector.value obj then
            { ${selector.value} = recurse selectors (idx + 1) (builtins.getAttr selector.value obj); }
          else
            { }
        else
          throw "unexpected type ${selector.type}"
      else if selector.type == "maybe" then
        { }
      else if selector.type == "set" then
        builtins.foldl' (
          acc: sel:
          if sel.type == "maybe" then
            acc
          else if sel.type == "str" then
            acc
            // {
              ${sel.value} = builtins.getAttr sel.value obj;
            }
          else
            throw "unexpected selector type ${sel.type} with ${sel.value}"
        ) { } selector.value

      else
        throw "unexpected type ${builtins.typeOf obj}";
in
recurse selectors 0 obj
