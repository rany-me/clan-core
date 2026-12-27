# Reference

The option and CLI references are generated from the code:

```bash
nix build "github:rany-me/clan-core#module-docs"   # clan and clan.core options
nix build "github:rany-me/clan-core#clan-cli-docs" # every clan subcommand
```

Both write Markdown files to `result/`. `clan --help` shows the same CLI text.
