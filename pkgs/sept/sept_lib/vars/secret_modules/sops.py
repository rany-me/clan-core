import shutil
from collections.abc import Iterable, Sequence
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import override

from sept_cli.secrets import sops
from sept_cli.secrets.folders import (
    sops_machines_folder,
    sops_secrets_folder,
    sops_users_folder,
)
from sept_cli.secrets.machines import add_machine, add_secret, has_machine
from sept_cli.secrets.secrets import (
    allow_member,
    collect_keys_for_path,
    decrypt_secret,
    decrypt_secret_raw,
    encrypt_secret,
    has_secret,
)
from sept_cli.secrets.sops import load_age_plugins

from sept_lib.errors import SeptError
from sept_lib.flake import Flake
from sept_lib.git import commit_files
from sept_lib.nix import current_system
from sept_lib.nix_selectors import vars_sops_secret_upload_dir
from sept_lib.ssh.host import Host
from sept_lib.ssh.upload import upload
from sept_lib.vars._types import (
    GeneratorId,
    GeneratorStore,
    StoreBase,
    StoreRequest,
)


class SecretStore(StoreBase):
    @property
    def is_secret_store(self) -> bool:
        return True

    def __init__(self, flake: Flake) -> None:
        super().__init__(flake)

    def ensure_machine_key(self, machine: str, has_secrets: bool = True) -> None:
        """Ensure machine has sops keys initialized.

        Args:
            machine: The name of the machine.
            has_secrets: Whether the machine has any secret vars. If False, skip key generation.

        """
        if not has_secrets:
            return

        if has_machine(self.sept_dir, machine):
            return
        priv_key, pub_key = sops.generate_private_key()
        age_plugins = load_age_plugins(self.flake)
        encrypt_secret(
            self.sept_dir,
            sops_secrets_folder(self.sept_dir) / f"{machine}-age.key",
            age_plugins,
            priv_key,
            self.flake.path,
        )
        add_machine(
            self.sept_dir,
            machine,
            pub_key,
            force=False,
            age_plugins=age_plugins,
            flake_dir=self.flake.path,
        )

    @property
    def store_name(self) -> str:
        return "sops"

    def user_has_access(
        self,
        user: str,
        generator: GeneratorId,
        secret_name: str,
    ) -> bool:
        key_dir = sops_users_folder(self.sept_dir) / user
        return self.key_has_access(key_dir, generator, secret_name)

    def machine_has_access(
        self, generator: GeneratorId, secret_name: str, machine: str
    ) -> bool:
        if not has_machine(self.sept_dir, machine):
            return False
        key_dir = sops_machines_folder(self.sept_dir) / machine
        return self.key_has_access(key_dir, generator, secret_name)

    def key_has_access(
        self,
        key_dir: Path,
        generator: GeneratorId,
        secret_name: str,
    ) -> bool:
        secret_path = self.secret_path(generator, secret_name)
        recipient = sops.SopsKey.load_dir(key_dir)
        recipients = sops.get_recipients(secret_path)
        return len(recipient.intersection(recipients)) > 0

    def secret_path(self, generator: GeneratorId, secret_name: str) -> Path:
        return self.directory(generator, secret_name)

    @override
    def health_check(
        self,
        machine: str,
        generators: Sequence[GeneratorStore],
        file_name: str | None = None,
    ) -> str | None:
        """Check if SOPS secrets need to be re-encrypted due to recipient changes.

        This method verifies that all secrets are properly encrypted with the current
        set of recipient keys. It detects when new users or machines have been added
        to the sept but secrets haven't been re-encrypted to grant them access.

        Args:
            machine: The name of the machine to check secrets for
            generators: List of generators to check.
            file_name: Optional specific file to check. If provided, only checks that file

        Returns:
            str | None: A message describing which secrets need updating, or None if all secrets are up-to-date

        Raises:
            SeptError: If the specified file_name is not found

        """
        file_found = False
        outdated = []
        for generator in generators:
            for file in generator.files:
                # if we check only a single file, continue on all the other ones
                if file_name:
                    if file.name == file_name:
                        file_found = True
                    else:
                        continue
                if file.secret and self.exists(generator.key, file.name):
                    needs_update, msg = self.needs_fix(generator, file.name, machine)
                    if needs_update:
                        outdated.append((generator.name, file.name, msg))
        if file_name and not file_found:
            msg = f"file {file_name} was not found"
            raise SeptError(msg)
        if outdated:
            return (
                "The local state of some secret vars is inconsistent and needs to be updated.\n"
                f"Run 'sept vars fix {machine}' to apply the necessary changes.\n"
                "Problems to fix:\n" + "\n".join(o[2] for o in outdated if o[2])
            )
        return None

    def _set(
        self, generator: GeneratorId, name: str, value: bytes, policy: StoreRequest
    ) -> list[Path]:
        add_machines = policy.deploy
        for m in add_machines:
            self.ensure_machine_key(m)

        secret_folder = self.secret_path(generator, name)
        secret_folder.mkdir(parents=True, exist_ok=True)
        encrypt_secret(
            self.sept_dir,
            secret_folder,
            load_age_plugins(self.flake),
            value,
            self.flake.path,
            add_machines=add_machines,
            git_commit=False,
        )
        return [secret_folder]

    def get(
        self,
        generator: GeneratorId,
        name: str,
    ) -> bytes:
        path = self.secret_path(generator, name)
        if self._secret_cache is not None and path in self._secret_cache:
            return self._secret_cache[path]
        value = decrypt_secret_raw(
            path,
            age_plugins=load_age_plugins(self.flake),
        )
        if self._secret_cache is not None:
            self._secret_cache[path] = value
        return value

    def delete(self, generator: GeneratorId, name: str) -> Iterable[Path]:
        secret_dir = self.directory(generator, name)
        shutil.rmtree(secret_dir)
        return [secret_dir]

    def delete_store(self, machine: str) -> Iterable[Path]:
        store_folder = self.sept_dir / "vars/per-machine" / machine
        if not store_folder.exists():
            return []
        shutil.rmtree(store_folder)
        return [store_folder]

    @override
    def populate_dir(
        self,
        generators: Sequence[GeneratorStore],
        machine: str,
        output_dir: Path,
        phases: list[str],
    ) -> None:
        if "users" in phases or "services" in phases:
            key_name = f"{machine}-age.key"
            if not has_secret(sops_secrets_folder(self.sept_dir) / key_name):
                # skip uploading the secret, not managed by us
                return
            key = decrypt_secret(
                sops_secrets_folder(self.sept_dir) / key_name,
                age_plugins=load_age_plugins(self.flake),
            )
            (output_dir / "key.txt").touch(mode=0o600)
            (output_dir / "key.txt").write_text(key)

        if "activation" in phases:
            for generator in generators:
                for file in generator.files:
                    if file.needed_for == "activation":
                        target_path = (
                            output_dir
                            / "activation"
                            / generator.key.rel_dir()
                            / file.name
                        )
                        target_path.parent.mkdir(
                            parents=True,
                            exist_ok=True,
                        )
                        # chmod after in case it doesn't have u+w
                        target_path.touch(mode=0o600)
                        target_path.write_bytes(file.value)
                        target_path.chmod(file.mode)

        if "partitioning" in phases:
            for generator in generators:
                for file in generator.files:
                    if file.needed_for == "partitioning":
                        target_path = output_dir / generator.key.rel_dir() / file.name
                        target_path.parent.mkdir(
                            parents=True,
                            exist_ok=True,
                        )
                        # chmod after in case it doesn't have u+w
                        target_path.touch(mode=0o600)
                        target_path.write_bytes(file.value)
                        target_path.chmod(file.mode)

    @override
    def get_upload_directory(self, machine: str) -> str:
        return self.flake.select(
            vars_sops_secret_upload_dir(current_system(), [machine])
        )[machine]

    @override
    def upload(
        self,
        generators: Sequence[GeneratorStore],
        machine: str,
        host: Host,
        phases: list[str],
    ) -> None:
        if "partitioning" in phases:
            msg = "Cannot upload partitioning secrets"
            raise NotImplementedError(msg)
        with TemporaryDirectory(prefix="sops-upload-") as _tempdir:
            sops_upload_dir = Path(_tempdir).resolve()
            self.populate_dir(generators, machine, sops_upload_dir, phases)
            upload(host, sops_upload_dir, Path(self.get_upload_directory(machine)))

    def exists(self, generator: GeneratorId, name: str) -> bool:
        secret_folder = self.secret_path(generator, name)
        return (secret_folder / "secret").exists()

    def ensure_machine_has_access(
        self, generator: GeneratorStore, name: str, machine: str
    ) -> None:
        if self.machine_has_access(generator.key, name, machine):
            return
        self.ensure_machine_key(machine)
        secret_folder = self.secret_path(generator.key, name)
        add_secret(
            self.sept_dir,
            machine,
            secret_folder,
            age_plugins=load_age_plugins(self.flake),
            flake_dir=self.flake.path,
        )

    def needs_fix(
        self, generator: GeneratorStore, name: str, machine: str
    ) -> tuple[bool, str | None]:
        secret_path = self.secret_path(generator.key, name)
        current_recipients = sops.get_recipients(secret_path)
        wanted_recipients = collect_keys_for_path(secret_path)
        needs_update = current_recipients != wanted_recipients
        recipients_to_add = wanted_recipients - current_recipients
        var_id = f"{generator.name}/{name}"
        key_details = []
        for r in recipients_to_add:
            if r.source and "/" in r.source:
                # source is e.g. "machines/amy" or "users/bob"
                kind, name = r.source.split("/", 1)
                # e.g. "machine 'amy'" or "user 'bob'"
                label = f"{kind.rstrip('s')} '{name}'"
            elif r.source:
                label = f"'{r.source}'"
            elif r.username:
                label = f"'{r.username}'"
            else:
                label = "unknown origin"
            key_details.append(f"  - {r.key_type.name}:{r.pubkey} (key of {label})")
        keys_str = "\n".join(key_details)
        msg = (
            f"One or more recipient keys were added to secret{' shared' if generator.share else ''} var '{var_id}', but it was never re-encrypted.\n"
            f"This could have been a malicious actor trying to add their keys, please investigate.\n"
            f"Added keys:\n{keys_str}\n"
            f"If this is intended, run 'sept vars fix {machine}' to re-encrypt the secret."
        )
        return needs_update, msg

    @override
    def fix(
        self,
        machine: str,
        generators: Sequence[GeneratorStore],
        file_name: str | None = None,
    ) -> None:
        """Fix sops secrets by re-encrypting them with the current set of recipient keys.

        This method updates secrets when recipients have changed (e.g., new admin users
        were added to the sept). It ensures all authorized recipients have access to the
        secrets and removes access from any removed recipients.

        Args:
            machine: The name of the machine to fix secrets for
            generators: List of generators to fix.
            file_name: Optional specific file to fix. If provided, only fixes that file

        Raises:
            SeptError: If the specified file_name is not found

        """
        from sept_cli.secrets.secrets import (  # noqa: PLC0415
            disallow_member,
            update_keys,
        )

        file_found = False
        files_to_commit: list[Path] = []
        for generator in generators:
            for file in generator.files:
                # if we check only a single file, continue on all the other ones
                if file_name:
                    if file.name == file_name:
                        file_found = True
                    else:
                        continue
                if not file.secret:
                    continue

                secret_path = self.secret_path(generator.key, file.name)

                age_plugins = load_age_plugins(self.flake)

                # Secrets not marked for deployment don't need
                # machine access — remove stale symlinks if present.
                if not file.deploy:
                    machine_link = secret_path / "machines" / machine
                    if machine_link.exists():
                        files_to_commit.extend(
                            disallow_member(
                                secret_path / "machines", machine, age_plugins
                            )
                        )
                elif not self.machine_has_access(generator.key, file.name, machine):
                    self.ensure_machine_key(machine)
                    files_to_commit.extend(
                        allow_member(
                            secret_path / "machines",
                            sops_machines_folder(self.sept_dir),
                            machine,
                            age_plugins=age_plugins,
                            do_update_keys=False,
                        )
                    )

                # Only re-encrypt if the actual recipients in the file
                # differ from the wanted recipients (e.g. after git merges
                # that added new machine keys).
                wanted_recipients = collect_keys_for_path(secret_path)
                current_recipients = sops.get_recipients(secret_path)
                if current_recipients != wanted_recipients:
                    files_to_commit.extend(
                        update_keys(
                            secret_path,
                            wanted_recipients,
                            age_plugins=age_plugins,
                        )
                    )
        if file_name and not file_found:
            msg = f"file {file_name} was not found"
            raise SeptError(msg)
        commit_files(
            files_to_commit,
            self.flake.path,
            f"secrets: fix vars for {machine}",
        )
