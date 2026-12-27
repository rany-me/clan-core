from dataclasses import dataclass

from clan_lib.async_run import is_async_cancelled
from clan_lib.cmd import run
from clan_lib.errors import ClanError
from clan_lib.machines.machines import Machine
from clan_lib.nix import nix_build


@dataclass
class BuildOptions:
    """Options for building machines."""

    dry_run: bool = False
    no_link: bool = False


def build_machine(machine: Machine, options: BuildOptions) -> str:
    """Build the system of a machine and return its store path.

    Raises:
        ClanError: If the build fails.

    """
    flake = machine.flake.path if machine.flake.is_local else machine.flake.identifier
    cmd = [
        f'{flake}#nixosConfigurations."{machine.name}".config.system.build.toplevel',
        *(machine.flake.nix_options or []),
    ]
    if options.dry_run:
        cmd.append("--dry-run")
    if options.no_link:
        cmd.append("--no-link")
    else:
        cmd.extend(["--out-link", f"result-{machine.name}"])

    proc = run(nix_build(cmd))

    if is_async_cancelled():
        msg = "Build cancelled"
        raise ClanError(msg)

    return proc.stdout.strip()
