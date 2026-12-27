import argparse
import contextlib
import json
import subprocess
import threading
from collections.abc import Callable, Iterable
from pathlib import Path
from types import ModuleType
from typing import Any

from clan_lib.api.directory import get_clan_dir
from clan_lib.cmd import run
from clan_lib.dirs import get_clan_flake_toplevel_or_env
from clan_lib.errors import ClanError
from clan_lib.flake.flake import Flake
from clan_lib.nix import nix_eval

"""
This module provides dynamic completions.
The completions should feel fast.
We target a maximum of 1second on our average machine.

Note: All completion functions have 'prefix' as their first parameter (required
by argcomplete's API) but don't use it internally.
"""


argcomplete: ModuleType | None = None
with contextlib.suppress(ImportError):
    import argcomplete  # type: ignore[no-redef]


# The default completion timeout for commands
COMPLETION_TIMEOUT: int = 3


def clan_dir(flake: str | None) -> str | None:
    if flake is not None:
        return flake

    path_result = get_clan_flake_toplevel_or_env()
    return str(path_result) if path_result is not None else None


def complete_machines(
    prefix: str,  # noqa: ARG001
    parsed_args: argparse.Namespace,
    **_kwargs: Any,
) -> Iterable[str]:
    """Provides completion functionality for machine names configured in the clan."""
    machines: list[str] = []

    def run_cmd() -> None:
        try:
            if (
                clan_dir_result := clan_dir(getattr(parsed_args, "flake", None))
            ) is not None:
                flake = clan_dir_result
            else:
                flake = "."

            machines.extend(Flake(str(flake)).list_machines())

        except subprocess.CalledProcessError:
            pass

    thread = threading.Thread(target=run_cmd, daemon=True)
    thread.start()
    thread.join(timeout=COMPLETION_TIMEOUT)

    if thread.is_alive():
        return iter([])

    return dict.fromkeys(machines, "machine")


def complete_services_for_machine(
    prefix: str,  # noqa: ARG001
    parsed_args: argparse.Namespace,
    **_kwargs: Any,
) -> Iterable[str]:
    """Provides completion functionality for machine vars generators."""
    services: list[str] = []
    # TODO: consolidate, if multiple machines are used
    machines: list[str] = parsed_args.machines

    def run_cmd() -> None:
        try:
            if (
                clan_dir_result := clan_dir(getattr(parsed_args, "flake", None))
            ) is not None:
                flake = clan_dir_result
            else:
                flake = "."
            services_result = json.loads(
                run(
                    nix_eval(
                        flags=[
                            f"{flake}#nixosConfigurations.{machines[0]}.config.clan.core.vars.generators",
                            "--apply",
                            "builtins.attrNames",
                        ],
                    ),
                ).stdout.strip(),
            )

            services.extend(services_result)
        except subprocess.CalledProcessError:
            pass

    thread = threading.Thread(target=run_cmd, daemon=True)
    thread.start()
    thread.join(timeout=COMPLETION_TIMEOUT)

    if thread.is_alive():
        return iter([])

    return dict.fromkeys(services, "service")


def complete_vars_for_machine(
    prefix: str,  # noqa: ARG001
    parsed_args: argparse.Namespace,
    **_kwargs: Any,
) -> Iterable[str]:
    """Provides completion functionality for variable names for a specific machine.
    Only completes vars that already exist in the vars directory on disk.
    This is fast as it only scans the filesystem without any evaluation.
    """
    machine_name = getattr(parsed_args, "machine", None) or getattr(
        parsed_args,
        "source_machine",  # for `vars cp`
        None,
    )
    if not machine_name:
        return []

    if (clan_dir_result := clan_dir(getattr(parsed_args, "flake", None))) is not None:
        flake_path = Path(clan_dir_result)
    else:
        flake_path = Path()

    try:
        clan_dir_path = get_clan_dir(Flake(str(flake_path)))
    except ClanError:
        clan_dir_path = flake_path

    vars_dir = clan_dir_path / "vars" / "per-machine" / machine_name
    vars_list: list[str] = []

    if vars_dir.exists() and vars_dir.is_dir():
        try:
            for generator_dir in vars_dir.iterdir():
                if not generator_dir.is_dir():
                    continue

                generator_name = generator_dir.name

                for var_dir in generator_dir.iterdir():
                    if var_dir.is_dir():
                        var_name = var_dir.name
                        var_id = f"{generator_name}/{var_name}"
                        vars_list.append(var_id)

        except (OSError, PermissionError):
            pass

    return dict.fromkeys(vars_list, "var")


def complete_target_host(
    prefix: str,  # noqa: ARG001
    parsed_args: argparse.Namespace,
    **_kwargs: Any,
) -> Iterable[str]:
    """Provides completion functionality for target_host for a specific machine"""
    target_hosts: list[str] = []
    machine: str = parsed_args.machine

    def run_cmd() -> None:
        try:
            if (
                clan_dir_result := clan_dir(getattr(parsed_args, "flake", None))
            ) is not None:
                flake = clan_dir_result
            else:
                flake = "."
            target_host_result = json.loads(
                run(
                    nix_eval(
                        flags=[
                            f"{flake}#clanInternals.inventory.machines.{machine}.deploy.targetHost",
                        ],
                    ),
                ).stdout.strip(),
            )

            target_hosts.append(target_host_result)
        except subprocess.CalledProcessError:
            pass

    thread = threading.Thread(target=run_cmd, daemon=True)
    thread.start()
    thread.join(timeout=COMPLETION_TIMEOUT)

    if thread.is_alive():
        return iter([])

    return dict.fromkeys(target_hosts, "target_host")


def complete_build_host(
    prefix: str,  # noqa: ARG001
    parsed_args: argparse.Namespace,  # noqa: ARG001
    **_kwargs: Any,
) -> Iterable[str]:
    """Provides completion functionality for build host.
    Returns 'localhost' as a suggestion while allowing arbitrary SSH addresses.
    """
    return dict.fromkeys(["localhost"], "build_host")


def add_dynamic_completer(
    action: argparse.Action,
    completer: Callable[..., Iterable[str]],
) -> None:
    """Add a completion function to an argparse action, this will only be added,
    if the argcomplete module is loaded.
    """
    if argcomplete:
        # mypy doesn't check this correctly, so we ignore it
        action.completer = completer  # type: ignore[attr-defined]
