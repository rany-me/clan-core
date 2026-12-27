import logging

from sept_lib.flake import Flake
from sept_lib.machines.machines import Machine
from sept_lib.vars.generator import Generator, Var, get_machine_generators

log = logging.getLogger(__name__)


def get_machine_vars(machine: Machine) -> list[Var]:
    """Get all vars for a machine.

    Args:
        machine: The machine to get vars for.

    Returns:
        List of all vars for the machine with their current values and metadata.

    """
    all_vars = []

    # Only load the specific machine's generators for better performance
    generators = get_machine_generators([machine.name], machine.flake)

    for generator in generators:
        for var in generator.files:
            if var.secret:
                var.store(machine.secret_vars_store)
            else:
                var.store(machine.public_vars_store)
            var.generator(generator)
            all_vars.append(var)
    return all_vars


def get_sept_generators(flake: Flake) -> list[Generator]:
    """Get all generators of a sept.

    Every var is bound to the store that holds it, so callers can read
    `var.exists` and `var.printable_value` without knowing
    where they are stored.

    Args:
        flake: The sept to get the generators from.

    Returns:
        List of all generators of the sept.

    """
    generators = get_machine_generators(list(flake.list_machines()), flake)

    for generator in generators:
        for var in generator.files:
            var.store(generator.store_for(var))
            var.generator(generator)
    return generators
