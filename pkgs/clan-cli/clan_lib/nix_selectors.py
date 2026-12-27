"""Central registry of all Nix attribute selectors used in clan-lib.

IMPORTANT: All code MUST use these selectors instead of inline strings.
Inline selector strings like "clanInternals.machines..." are forbidden.

This ensures:
1. All selectors are tested to exist in Nix
2. API surface is explicit and discoverable
"""

from collections.abc import Callable

MACHINES = "clanInternals.machines"

type StaticSel = Callable[[], str]
type MachinesSel = Callable[[str, list[str]], str]  # system, machines
type GeneratorSel = Callable[[str, str, str], str]  # system, machine, generator

# Tests registries
# Populated by decorators
# Picked up by unit tests automatically
STATIC_SELECTORS: list[StaticSel] = []
MACHINES_SELECTORS: list[MachinesSel] = []
GENERATOR_SELECTORS: list[GeneratorSel] = []


# Decorator functions
def static_selector[T: StaticSel](func: T) -> T:
    """Register a static selector (no parameters)."""
    STATIC_SELECTORS.append(func)
    return func


def machines_selector[T: MachinesSel](func: T) -> T:
    """Register a multi-machine selector (system, machines[])."""
    MACHINES_SELECTORS.append(func)
    return func


def generator_selector[T: GeneratorSel](func: T) -> T:
    """Register a generator selector (system, machine, generator)."""
    GENERATOR_SELECTORS.append(func)
    return func


# STATIC SELECTORS


@static_selector
def secrets_age_plugins() -> str:
    return "clanInternals.?secrets.?age.?plugins"


@static_selector
def inventory_relative_directory() -> str:
    return "clanInternals.relativeDirectory"


@static_selector
def inventory_machines() -> str:
    return "clanInternals.inventory.machines"


# MULTI-MACHINE SELECTORS (system, machines[])


@machines_selector
def vars_generators_metadata(system: str, machines: list[str]) -> str:
    return f"{MACHINES}.{system}.{{{','.join(machines)}}}.config.clan.core.vars.generators.*.{{share,dependencies,prompts,validationHash}}"


@machines_selector
def vars_generators_files(system: str, machines: list[str]) -> str:
    return f"{MACHINES}.{system}.{{{','.join(machines)}}}.config.clan.core.vars.generators.*.files.*.{{secret,deploy,owner,group,mode,neededFor}}"


@machines_selector
def vars_sops_secret_upload_dir(system: str, machines: list[str]) -> str:
    return f"{MACHINES}.{system}.{{{','.join(machines)}}}.config.clan.core.vars.sops.secretUploadDirectory"


# GENERATOR SELECTORS (system, machine, generator)


@generator_selector
def generator_final_script(system: str, machine: str, generator: str) -> str:
    return f'{MACHINES}.{system}."{machine}".config.clan.core.vars.generators."{generator}".finalScript'
