# Sept

Sept manages fleets of machines with Nix. This monorepo holds its packages, NixOS modules, CLI tools and tests.

Sept is a fork of [Clan](https://clan.lol/) (`clan-core`), reduced to `lib.sept`, age-encrypted vars and machine deployment. It is developed independently.

- **System deployment:** Build, install and update machines from one flake.
- **Secrets:** Generation, encryption and deployment of keys and passwords.
- **State:** Machines lose everything on reboot except for what the configuration declares.

## Documentation

- [Quick start](docs/src/getting-started/quick-start.md)
- [Managing secrets with vars](docs/src/guides/vars/intro-to-vars.md)
- [Machines](docs/src/guides/machines.md)
- [State](docs/src/guides/state.md)
- [Encryption keys](docs/src/guides/vars/age/secrets.md)
- [Contributing](docs/src/guides/contributing/CONTRIBUTING.md)
