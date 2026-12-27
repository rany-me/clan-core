import logging
from pathlib import Path

from sept_lib.machines.machines import Machine
from sept_lib.ssh.host import Host
from sept_lib.vars.generator import get_machine_generators

log = logging.getLogger(__name__)


def upload_secret_vars(machine: Machine, host: Host) -> None:
    generators = get_machine_generators([machine.name], machine.flake)
    machine.secret_vars_store.upload(
        generators,
        machine.name,
        host,
        phases=["activation", "users", "services"],
    )


def populate_secret_vars(machine: Machine, directory: Path) -> None:
    generators = get_machine_generators([machine.name], machine.flake)
    machine.secret_vars_store.populate_dir(
        generators,
        machine.name,
        directory,
        phases=["activation", "users", "services"],
    )
