import logging
from collections.abc import Callable
from typing import TYPE_CHECKING

from sept_lib.errors import SeptError
from sept_lib.machines.machines import Machine
from sept_lib.nix_selectors import (
    secrets_age_plugins,
)
from sept_lib.vars import graph
from sept_lib.vars.generator import (
    Generator,
    get_machine_generators,
    get_machine_selectors,
)
from sept_lib.vars.prompt import ask

if TYPE_CHECKING:
    from pathlib import Path

    from sept_lib.vars._types import GeneratorId


log = logging.getLogger(__name__)


def get_generators(
    machines: list[Machine],
    full_closure: bool,
    generator_names: list[str] | None = None,
) -> list[Generator]:
    """Get generators for a machine, with optional closure computation.

    Args:
        machines: The machines to get generators for.
        full_closure: If True, include all dependency generators. If False, only include missing ones.
        generator_names: Names of specific generators to get, or None for all generators.

    Returns:
        List of generators based on the specified selection and closure mode.

    """
    if not machines:
        msg = "At least one machine must be provided"
        raise SeptError(msg)
    flake = machines[0].flake
    all_machines = flake.list_machines().keys()
    flake.precache(get_machine_selectors(all_machines))
    requested_machines = [machine.name for machine in machines]

    # Cache decrypted secrets to avoid repeated decryption for shared generators
    secret_cache: dict[Path, bytes] = {}

    all_generators = get_machine_generators(
        all_machines,
        flake,
    )
    machines_generators = get_machine_generators(
        requested_machines,
        flake,
    )

    # Inject shared secret cache into all secret stores
    for gen in all_generators + machines_generators:
        if gen._secret_store is not None:  # noqa: SLF001
            gen._secret_store._secret_cache = secret_cache  # noqa: SLF001

    requested_generators = {
        generator.key: generator for generator in machines_generators
    }

    # Select root generators
    roots: list[GeneratorId]
    if not generator_names:
        roots = list(requested_generators.keys())
    else:
        name_set = set(generator_names)
        roots = [key for key in requested_generators if key.name in name_set]

        # Abort if any generator is not found
        found_names = {key.name for key in roots}
        missing = name_set - found_names
        if missing:
            msg = f"Generator(s) {', '.join(sorted(missing))!r} not found in machines {requested_machines}"
            raise SeptError(msg)

    # Compute closure based on mode
    closure_func = (
        graph.requested_closure if full_closure else graph.all_missing_closure
    )
    return closure_func(
        roots, {generator.key: generator for generator in all_generators}
    )


def _ensure_healthy(
    machine: "Machine",
    generators: list[Generator] | None = None,
) -> None:
    """Run health checks on the provided generators.
    Fails if any of the generators' health checks fail.
    """
    if generators is None:
        generators = get_machine_generators([machine.name], machine.flake)

    public_health_check_msg = machine.public_vars_store.health_check(
        machine.name,
        generators,
    )
    secret_health_check_msg = machine.secret_vars_store.health_check(
        machine.name,
        generators,
    )

    if public_health_check_msg or secret_health_check_msg:
        msg = f"Health check failed for machine {machine.name}:\n"
        if public_health_check_msg:
            msg += f"Public vars store: {public_health_check_msg}\n"
        if secret_health_check_msg:
            msg += f"Secret vars store: {secret_health_check_msg}"
        raise SeptError(msg)


PromptFunc = Callable[[Generator], dict[str, str]]
"""Type for a function that collects prompt values for a generator.

The function receives a Generator and should return a dictionary mapping
prompt names to their values. This allows for custom prompt collection
strategies (e.g., interactive CLI, GUI, or programmatic).
"""


def _default_prompt_func(auto_accept_prompts: bool) -> PromptFunc:
    """Create a prompt function that optionally auto-accepts previous values.

    Args:
        auto_accept_prompts: If True, use previous values without asking when available.

    Returns:
        A prompt function suitable for run_generators.

    """

    def prompt_func(g: Generator) -> dict[str, str]:
        prompt_values: dict[str, str] = {}
        for prompt in g.prompts:
            previous_value = g.get_previous_value(prompt)
            # Auto-accept if enabled and previous value exists
            if auto_accept_prompts and previous_value is not None:
                prompt_values[prompt.name] = previous_value
            else:
                # Ask interactively
                var_id = f"{g.name}/{prompt.name}"
                prompt_values[prompt.name] = ask(
                    var_id,
                    prompt.prompt_type,
                    prompt.description if prompt.description != prompt.name else None,
                    g.machines,
                    previous_value=previous_value,
                )
        return prompt_values

    return prompt_func


def run_generators(
    machines: list[Machine],
    generators: list[str] | None = None,
    full_closure: bool = False,
    prompt_values: dict[str, dict[str, str]] | PromptFunc | None = None,
    no_sandbox: bool = False,
    auto_accept_prompts: bool = True,
) -> None:
    """Run the specified generators for machines.

    Args:
        machines: The machines to run generators for.
        generators: Can be:
            - None: Run all generators (with closure based on full_closure parameter)
            - list[str]: Specific generator names to run (with closure based on full_closure parameter).
        full_closure: Whether to include all dependencies (True) or only missing ones (False).
        prompt_values: A dictionary mapping generator names to their prompt values,
            or a function that returns prompt values for a generator.
            If None, uses the default prompt function.
        no_sandbox: Whether to disable sandboxing when executing the generator.
        auto_accept_prompts: If True (default), reuse a prompt's previously
            stored value when one exists instead of asking again; prompts with
            no stored value are still asked. Set False (e.g. `--regenerate`) to
            re-ask even when a value exists. Only applies when prompt_values is
            None (using the default prompt function).

    Raises:
        SeptError: If the machine or generator is not found, or if there are issues with
        executing the generator.

    """
    if not machines:
        msg = "At least one machine must be provided"
        raise SeptError(msg)

    all_generators = get_generators(machines, full_closure=True)

    generators_to_run = get_generators(
        machines,
        full_closure=full_closure if not generators else True,
        generator_names=generators,
    )

    # Handle prompt values - can be None, callable, or dict
    # TODO: make this more lazy and ask for every generator on execution
    if prompt_values is None:
        # Use default prompt function with auto_accept_prompts setting
        prompt_func = _default_prompt_func(auto_accept_prompts)
        prompt_values = {
            generator.name: prompt_func(generator) for generator in generators_to_run
        }
    elif callable(prompt_values):
        prompt_values = {
            generator.name: prompt_values(generator) for generator in generators_to_run
        }

    # execute health check
    for machine in machines:
        _ensure_healthy(machine=machine)

    # get the flake via any machine (they are all the same)
    flake = machines[0].flake

    # preheat the select cache, to reduce repeated calls during execution
    flake.precache(
        [
            secrets_age_plugins(),
            *(generator.final_script_selector() for generator in generators_to_run),
        ]
    )

    # execute generators
    for generator in generators_to_run:
        if not generator.machines:
            msg = "This should never happen"
            raise SeptError(msg)

        generator.execute(
            prompt_values=prompt_values.get(generator.name, {}),
            no_sandbox=no_sandbox,
        )

    # Re-encrypt shared secrets if recipients changed (e.g. machine added)
    for generator in [g for g in all_generators if g.share]:
        for file in generator.files:
            # Skip files that are either:
            # - Not encrypted
            # - Don't exist yet
            if not file.secret or not file.exists:
                continue

            for machine in [
                Machine(name=machine_name, flake=flake)
                for machine_name in generator.machines
            ]:
                machine.secret_vars_store.fix(
                    machine.name,
                    [generator],
                    file_name=file.name,
                )

    flake.invalidate_cache()
