import argparse

import pytest
from clan_cli.machines.cli import register_parser as register_machines_parser
from clan_cli.secrets.folders import sops_machines_folder, sops_secrets_folder
from clan_cli.secrets.machines import add_machine
from clan_cli.secrets.secrets import encrypt_secret
from clan_cli.tests import fixtures_flakes
from clan_cli.tests.age_keys import SopsSetup, assert_secrets_file_recipients
from clan_cli.tests.fixtures_flakes import create_test_machine_config
from clan_cli.tests.helpers import cli
from clan_lib.errors import ClanError


def test_machines_metavar_completeness() -> None:
    """Test that the metavar in machines CLI includes all registered subcommands
    except those explicitly ignored.
    """
    ignored_subcommands = ["b", "u"]

    parser = argparse.ArgumentParser()
    register_machines_parser(parser)

    subparsers_action = None
    if parser._subparsers is not None:
        for action in parser._subparsers._actions:
            if isinstance(action, argparse._SubParsersAction):
                subparsers_action = action
                break

    assert subparsers_action is not None, "No subparser found in parser"
    assert subparsers_action.choices is not None, "Subparser has no choices"
    registered_subcommands = set(subparsers_action.choices.keys())

    assert subparsers_action.metavar is not None, "Subparser metavar not set"
    metavar_str = (
        subparsers_action.metavar
        if isinstance(subparsers_action.metavar, str)
        else ",".join(subparsers_action.metavar)
    )
    metavar_commands = set(metavar_str.strip("{}").split(","))

    expected_commands = registered_subcommands - set(ignored_subcommands)
    missing = expected_commands - metavar_commands
    extra = metavar_commands - expected_commands

    assert metavar_commands == expected_commands, (
        f"Metavar mismatch.\n"
        f"Expected: {sorted(expected_commands)}\n"
        f"Got: {sorted(metavar_commands)}\n"
        + (f"Missing: {sorted(missing)}\n" if missing else "")
        + (f"Extra: {sorted(extra)}" if extra else "")
    )


@pytest.mark.broken_on_darwin
@pytest.mark.with_core
def test_machines_update_nonexistent_machine(
    test_flake_with_core: fixtures_flakes.FlakeForTest,
) -> None:
    """Test that update command gives helpful error messages for non-existent machines."""
    with pytest.raises(ClanError) as exc_info:
        cli.run(
            [
                "machines",
                "update",
                "--flake",
                str(test_flake_with_core.path),
                "nonexistent-machine",
            ],
        )

    error_message = str(exc_info.value)
    assert "nonexistent-machine" in error_message
    assert "not found." in error_message
    # Should suggest similar machines (vm1, vm2 exist in test flake)
    assert "Did you mean:" in error_message or "Available machines:" in error_message


@pytest.mark.broken_on_darwin
@pytest.mark.with_core
def test_machines_update_typo_in_machine_name(
    test_flake_with_core: fixtures_flakes.FlakeForTest,
) -> None:
    """Test that update command suggests similar machine names for typos."""
    with pytest.raises(ClanError) as exc_info:
        cli.run(
            [
                "machines",
                "update",
                "--flake",
                str(test_flake_with_core.path),
                "v1",  # typo of "vm1"
            ],
        )

    error_message = str(exc_info.value)
    assert "v1" in error_message
    assert "not found." in error_message
    assert "Did you mean:" in error_message
    # Should suggest vm1 as it's the closest match
    assert "vm1" in error_message


@pytest.mark.broken_on_darwin
@pytest.mark.with_core
@pytest.mark.usefixtures("sticky_flake_select")
def test_machine_delete(
    monkeypatch: pytest.MonkeyPatch,
    flake_with_sops: fixtures_flakes.ClanFlake,
    sops_setup: SopsSetup,
) -> None:
    flake = flake_with_sops

    admin_key, machine_key, machine2_key, *_xs = sops_setup.keys

    # create a couple machines with their keys
    flake.machines["my-machine2"] = create_test_machine_config()
    for name, key in (("my-machine", machine_key), ("my-machine2", machine2_key)):
        add_machine(
            flake.path, name, key.pubkey, False, age_plugins=[], flake_dir=flake.path
        )

    # create a secret shared by both machines
    shared_secret_name = "shared_secret"
    encrypt_secret(
        flake.path,
        sops_secrets_folder(flake.path) / shared_secret_name,
        [],
        "secret_value",
        flake.path,
        add_machines=["my-machine", "my-machine2"],
    )

    my_machine_sops_folder = sops_machines_folder(flake.path) / "my-machine"
    assert my_machine_sops_folder.is_dir(), (
        "A sops folder for `my-machine` should have been created with its public key"
    )

    # define some vars generator for `my-machine`:
    config = flake.machines["my-machine"] = create_test_machine_config()
    my_generator = config["clan"]["core"]["vars"]["generators"]["my_generator"]
    my_generator["files"]["my_value"]["secret"] = False
    my_generator["files"]["my_secret"]["secret"] = True
    my_generator["script"] = (
        'echo -n public > "$out"/my_value;'
        'echo -n secret > "$out"/my_secret;'
        'echo -n non-default > "$out"/value_with_default'
    )
    flake.refresh()  # saves "my_generator"
    monkeypatch.chdir(flake.path)

    cli.run(["vars", "generate", "--flake", str(flake.path), "my-machine"])
    my_machine_vars_store = flake.path / "vars/per-machine" / "my-machine"
    assert my_machine_vars_store.is_dir(), (
        "A vars directory should have been created for `my-machine`"
    )

    cli.run(["machines", "delete", "--flake", str(flake.path), "my-machine"])
    assert not my_machine_vars_store.exists(), (
        "The vars directory for `my-machine` should have been deleted"
    )
    assert not my_machine_sops_folder.exists(), (
        "The sops folder holding the public key for `my-machine` should have been deleted"
    )
    expected_recipients = [admin_key, machine2_key]
    assert_secrets_file_recipients(flake.path, shared_secret_name, expected_recipients)
