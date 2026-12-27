import argparse
import logging
import os
import sys
from typing import TYPE_CHECKING, get_args

from clan_lib.async_run import AsyncContext, AsyncOpts, AsyncRuntime
from clan_lib.docs import guides_url
from clan_lib.errors import ClanError
from clan_lib.flake import require_flake
from clan_lib.flake.flake import Flake
from clan_lib.machines.machines import Machine
from clan_lib.machines.suggestions import validate_machine_names
from clan_lib.machines.update import run_machine_update
from clan_lib.ssh.host_key import HostKeyCheck
from clan_lib.ssh.localhost import LocalHost
from clan_lib.ssh.remote import Remote
from clan_lib.vars.generate import run_generators
from clan_lib.vars.generator import get_machine_selectors

from clan_cli.completions import (
    add_dynamic_completer,
    complete_build_host,
    complete_machines,
)
from clan_cli.hyperlink import help_hyperlink

if TYPE_CHECKING:
    from clan_lib.ssh.host import Host

log = logging.getLogger(__name__)


def run_update(
    machine: Machine,
    build_host: Remote | LocalHost | None,
    upload_inputs: bool,
    host_key_check: HostKeyCheck,
    target_host_override: str | None = None,
    specialisation: str | None = None,
) -> None:
    """Update a machine, at `target_host_override` if given."""
    if target_host_override:
        target_host = machine.remote(target_host_override)
    else:
        target_host = machine.target_host()

    run_machine_update(
        machine=machine,
        target_host=target_host.override(host_key_check=host_key_check),
        build_host=build_host,
        upload_inputs=upload_inputs,
        specialisation=specialisation,
    )


def get_machines_for_update(flake: Flake, explicit_names: list[str]) -> list[Machine]:
    """The given machines, or all that have a target host if none are given."""
    machines = flake.list_machines()
    if explicit_names:
        return [
            machines[name] for name in validate_machine_names(explicit_names, flake)
        ]

    deployable = []
    for machine in machines.values():
        if machine.deploy.get("targetHost"):
            deployable.append(machine)
        else:
            log.warning(f"Skipping {machine.name} as it has no target host configured.")
    return deployable


def update_command(args: argparse.Namespace) -> None:
    if args.no_check:
        os.environ["NIXOS_NO_CHECK"] = "1"
    try:
        flake = require_flake(args.flake)
        machines_to_update = get_machines_for_update(flake, args.machines)

        if args.target_host is not None and len(machines_to_update) > 1:
            msg = "Target Host can only be set for one machines"
            raise ClanError(msg)

        # Prepopulate the cache
        all_machines = list(flake.list_machines().values())
        flake.precache(get_machine_selectors([m.name for m in all_machines]))

        run_generators(all_machines, full_closure=False)

        with AsyncRuntime() as runtime:
            for machine in machines_to_update:
                # figure out on which machine to build on
                build_host: Host | None = None
                if args.build_host:
                    if args.build_host == "localhost":
                        build_host = LocalHost()
                    else:
                        build_host = machine.remote(args.build_host).override(
                            host_key_check=args.host_key_check
                        )
                else:
                    build_host = machine.build_host()

                # Schedule the update
                runtime.async_run(
                    AsyncOpts(
                        tid=machine.name,
                        async_ctx=AsyncContext(prefix=machine.name),
                    ),
                    run_update,
                    machine=machine,
                    build_host=build_host,
                    upload_inputs=args.upload_inputs,
                    host_key_check=args.host_key_check,
                    target_host_override=args.target_host,
                    specialisation=args.specialisation,
                )
            runtime.join_all()
            runtime.check_all()

    except KeyboardInterrupt:
        log.warning("Interrupted by user")
        sys.exit(1)


def register_update_parser(parser: argparse.ArgumentParser) -> None:
    machines_parser = parser.add_argument(
        "machines",
        type=str,
        nargs="*",
        default=[],
        metavar="MACHINE",
        help="Machine to update. If no machines are specified, all machines that have a target host will be updated.",
    )
    add_dynamic_completer(machines_parser, complete_machines)

    parser.add_argument(
        "--host-key-check",
        choices=list(get_args(HostKeyCheck)),
        default="ask",
        help="Host key (.ssh/known_hosts) check mode.",
    )
    parser.add_argument(
        "--target-host",
        type=str,
        help="Address of the machine to update, in the format of user@host:1234.",
    )
    build_host_parser = parser.add_argument(
        "--build-host",
        type=str,
        help=(
            "The machine on which to build the machine configuration.\n"
            "Pass 'localhost' to build on the local machine, or an ssh address like user@host:1234\n"
        ),
    )
    add_dynamic_completer(build_host_parser, complete_build_host)
    parser.add_argument(
        "--upload-inputs",
        action="store_true",
        help=(
            "Upload all flake inputs from the local machine instead of the build host/target host.\n"
            "This is useful if downloading the inputs requires authentication "
            "which is only available to the local machine"
        ),
    )
    specialisation_guide = help_hyperlink(
        "specialisations guide",
        guides_url("guides/specialisations"),
    )
    parser.add_argument(
        "--specialisation",
        type=str,
        help="Activate a NixOS specialisation on the target machine. "
        "Specialisations are named, pre-built alternative system configurations "
        "that can be switched to without rebuilding. "
        f"See {specialisation_guide}",
    )
    parser.add_argument(
        "--no-check",
        action="store_true",
        help="Skip NixOS pre-switch safety checks (switch inhibitors). "
        "Use when you know the live switch is safe despite critical component changes. "
        "Equivalent to setting NIXOS_NO_CHECK=1.",
    )
    parser.set_defaults(func=update_command)
