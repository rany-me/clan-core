import argparse
import logging
import sys

from sept_lib.async_run import AsyncContext, AsyncOpts, AsyncRuntime
from sept_lib.errors import SeptError
from sept_lib.flake import require_flake
from sept_lib.machines.build import BuildOptions, build_machine
from sept_lib.machines.suggestions import validate_machine_names
from sept_lib.vars.generate import run_generators

from sept_cli.completions import (
    add_dynamic_completer,
    complete_machines,
)

log = logging.getLogger(__name__)


def build_command(args: argparse.Namespace) -> None:
    """Build machine configurations."""
    try:
        flake = require_flake(args.flake)

        machines = flake.list_machines()
        machines_to_build = [
            machines[name]
            for name in validate_machine_names(args.machines, flake) or machines
        ]

        if not machines_to_build:
            print("No machines to build.")
            return

        print(f"Building {len(machines_to_build)} machine(s)...")

        build_options = BuildOptions(
            dry_run=args.dry_run,
            no_link=args.no_link,
        )

        build_outputs: list[str] = []
        errors: dict[str, Exception] = {}

        run_generators(machines_to_build, full_closure=False)

        with AsyncRuntime() as runtime:
            futures = []
            for machine in machines_to_build:
                future = runtime.async_run(
                    AsyncOpts(
                        tid=machine.name,
                        async_ctx=AsyncContext(prefix=machine.name),
                    ),
                    build_machine,
                    machine=machine,
                    options=build_options,
                )
                futures.append(future)

            runtime.join_all()

            for i, future in enumerate(futures):
                machine_name = machines_to_build[i].name
                aresult = future.get_result()
                if aresult is None:
                    msg = "Build result should never be None"
                    raise SeptError(msg)
                if aresult.error is not None:
                    errors[machine_name] = aresult.error
                    continue
                build_outputs.append(aresult.result)

        for output in build_outputs:
            print(output)

        for machine_name, error in errors.items():
            msg = f"Build failed for {machine_name}: {error}"
            raise SeptError(msg) from error

    except KeyboardInterrupt:
        log.warning("Interrupted by user")
        sys.exit(1)


def register_build_parser(parser: argparse.ArgumentParser) -> None:
    """Register the build subcommand parser."""
    machines_parser = parser.add_argument(
        "machines",
        type=str,
        nargs="*",
        default=[],
        metavar="MACHINE",
        help="Machine(s) to build. If no machines are specified, all machines will be built.",
    )
    add_dynamic_completer(machines_parser, complete_machines)

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Perform a dry run to validate the configuration without actually building.",
    )

    parser.add_argument(
        "--no-link",
        action="store_true",
        help="Do not create result symlinks.",
    )

    parser.set_defaults(func=build_command)
