# Contributing

This guide walks you through setting up a Clan development environment from scratch. By the end you will have a working checkout, a devshell that provides the `clan` CLI, and pre-commit hooks that keep your changes formatted.

Clan supports development on Linux and macOS.

:::admonition[How changes get tested]{type=note}
GitHub Actions only checks file sizes on pull requests. Run `nix fmt` and the checks relevant to your change locally before you push.
:::

## 1. Install Nix and direnv

If you do not have them yet, follow [Install Nix and direnv](/docs/getting-started/install-nix) and come back here once `nix --version` works and direnv is hooked into your shell.

## 2. Fork and clone clan-core

Fork [clan-core](https://github.com/rany-me/clan-core) on GitHub. Clone your fork, then add the upstream remote so you can pull in changes from `main`:

```bash
git remote add upstream https://github.com/rany-me/clan-core.git
```

## 3. Activate the devshell

`cd` into the directory that corresponds to the area you are working on and allow its `.envrc`. For most CLI work, that is `pkgs/clan-cli`:

```bash
cd clan-core/pkgs/clan-cli
direnv allow
```

On the first `direnv allow` you will usually see a message like this:

```bash
direnv: error .envrc is blocked. Run `direnv allow` to approve its content
```

`direnv allow` approves the `.envrc` so that direnv can execute it on every entry. The devshell brings in every tool you need (`clan`, Python, formatters, test runners) and sets up the symlinks that let `clan-cli` run from the checkout. From now on, entering the directory re-enters the devshell automatically.

## 4. (Optional) Install the pre-commit hook

To format and lint your changes before each commit:

```bash
./scripts/pre-commit
```

This installs a git hook that runs `nix fmt` and the lint checks on staged files. You can always run the formatter manually:

```bash
nix fmt
```

## Working on documentation

Documentation changes have their own workflow. The source lives in `docs/src/` and the dev server lives in `pkgs/clan-site`. See [Writing Documentation](/docs/guides/contributing/writing-documentation) for how to preview your changes with hot reload, register new pages in the navigation, and follow the [style guide](/docs/guides/contributing/styleguide).

## Overriding related projects for local development

Clan depends on several sibling projects that you may want to patch alongside your changes:

- [nixos-facter](https://github.com/nix-community/nixos-facter)
- [nixos-anywhere](https://github.com/nix-community/nixos-anywhere)
- [disko](https://github.com/nix-community/disko)

If your fix touches one of these, clone it locally and point Clan at your checkout instead of the pinned version. For example, `clan-cli` invokes `nixos-anywhere` like this:

```python
run(
    nix_shell(
        ["nixos-anywhere"],
        cmd,
    ),
    RunOpts(log=Log.BOTH, prefix=machine.name, needs_user_terminal=True),
)
```

Replace the package reference with a local path:

```python
run(
    nix_shell(
        ["<path_to_local_src>#nixos-anywhere"],
        cmd,
    ),
    RunOpts(log=Log.BOTH, prefix=machine.name, needs_user_terminal=True),
)
```

`<path_to_local_src>` is any valid [flake reference](https://nix.dev/manual/nix/2.26/command-ref/new-cli/nix3-flake.html#flake-references), so it does not have to be a local directory. You can point it at a branch on a fork or even an open PR to test a patch end-to-end before merging.

## Coding standards

A few conventions that reviewers will flag if you miss them:

- New module names are kebab-case.
- `vars` definitions are kebab-case wherever the surrounding code allows it.
- CLI help strings start with a capital letter and do not end in a period.

## Documentation style

When you write or edit docs, follow the [style guide](/docs/guides/contributing/styleguide). It covers admonition syntax, code block highlighting, capitalisation, and the writing principles Clan's docs are built around.
