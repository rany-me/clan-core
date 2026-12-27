# Reference

The option and CLI references are generated from the code:

```bash
nix build "github:rany-me/sept#module-docs" # sept.nix and NixOS options
nix build "github:rany-me/sept#sept-docs"   # every sept subcommand
```

Both write Markdown files to `result/`. `sept --help` shows the same CLI text.
