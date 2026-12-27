import logging
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Any

from sept_lib.errors import SeptError
from sept_lib.flake import Flake
from sept_lib.machines.inventory import Deploy, get_machine
from sept_lib.ssh.localhost import LocalHost
from sept_lib.ssh.remote import Remote

if TYPE_CHECKING:
    from sept_lib.vars.public_modules.in_repo import VarsStore
    from sept_lib.vars.secret_modules.sops import SecretStore

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Machine:
    name: str
    flake: Flake

    @property
    def deploy(self) -> Deploy:
        return get_machine(self.flake, self.name)["deploy"]

    def get_id(self) -> str:
        return f"{self.flake}#{self.name}"

    def flush_caches(self) -> None:
        self.flake.invalidate_cache()

    def __str__(self) -> str:
        return f"Machine(name={self.name}, flake={self.flake})"

    def __repr__(self) -> str:
        return str(self)

    def debug(self, msg: str, *args: Any, **kwargs: Any) -> None:
        kwargs.update({"extra": {"command_prefix": self.name}})
        log.debug(msg, *args, **kwargs)

    def info(self, msg: str, *args: Any, **kwargs: Any) -> None:
        kwargs.update({"extra": {"command_prefix": self.name}})
        log.info(msg, *args, **kwargs)

    def warn(self, msg: str, *args: Any, **kwargs: Any) -> None:
        kwargs.update({"extra": {"command_prefix": self.name}})
        log.warning(msg, *args, **kwargs)

    def error(self, msg: str, *args: Any, **kwargs: Any) -> None:
        kwargs.update({"extra": {"command_prefix": self.name}})
        log.error(msg, *args, **kwargs)

    @property
    def system(self) -> str:
        return self.flake.select(
            f'nixosConfigurations."{self.name}".pkgs.stdenv.hostPlatform.system',
        )

    # The stores import this module

    @cached_property
    def secret_vars_store(self) -> "SecretStore":
        from sept_lib.vars.secret_modules.sops import SecretStore  # noqa: PLC0415

        return SecretStore(flake=self.flake)

    @cached_property
    def public_vars_store(self) -> "VarsStore":
        from sept_lib.vars.public_modules.in_repo import VarsStore  # noqa: PLC0415

        return VarsStore(flake=self.flake)

    @property
    def flake_dir(self) -> Path:
        return self.flake.path

    def remote(self, address: str) -> Remote:
        """A host used to deploy this machine, with its forwarding setting"""
        return Remote.from_ssh_uri(machine_name=self.name, address=address).override(
            forward_agent=self.deploy.get("forwardAgent", False)
        )

    def target_host(self) -> Remote:
        """The host to deploy to."""
        host = self.deploy.get("targetHost")
        if not host:
            msg = (
                f"No target host for machine '{self.name}'. Set "
                f"'inventory.machines.{self.name}.deploy.targetHost' or pass --target-host "
                "to commands that support it."
            )
            raise SeptError(msg)
        return self.remote(host)

    def build_host(self) -> Remote | LocalHost | None:
        """The host where the machine is built and deployed from.

        None if it is built on the target host.
        """
        host = self.deploy.get("buildHost")
        if not host:
            return None
        return LocalHost() if host == "localhost" else self.remote(host)
