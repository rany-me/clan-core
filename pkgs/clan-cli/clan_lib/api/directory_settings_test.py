"""Tests for CLI operations respecting the clan.directory setting.

These tests verify that vars operations correctly use
the custom directory path when clan.directory is configured.
"""

import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from clan_cli.tests.age_keys import SopsSetup
from clan_cli.tests.helpers import cli

from clan_lib.flake import Flake

CLAN_NIX_WITH_DIRECTORY = """
{
  directory = ./clan;
  meta.name = "test-directory-settings";
}
"""


def init_git(flake_path: Path) -> None:
    """Initialize git repo for the flake."""
    subprocess.run(["git", "init", "-b", "main"], cwd=flake_path, check=True)
    subprocess.run(["git", "add", "."], cwd=flake_path, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=test",
            "-c",
            "user.email=test@test.com",
            "commit",
            "-m",
            "Initial commit",
        ],
        cwd=flake_path,
        check=True,
    )


@pytest.mark.broken_on_darwin
@pytest.mark.with_core
def test_vars_keygen_with_directory_setting(
    clan_flake: Callable[..., Flake],
    sops_setup: SopsSetup,
) -> None:
    """Test that vars keygen creates admin user in the custom directory."""
    flake = clan_flake(raw=CLAN_NIX_WITH_DIRECTORY)
    clan_dir = flake.path / "clan"
    clan_dir.mkdir(exist_ok=True)

    init_git(flake.path)
    sops_setup.init(flake.path)

    assert (clan_dir / "sops" / "users" / "admin" / "key.json").exists(), (
        "Admin user should be in clan/sops/users/"
    )
    assert not (flake.path / "sops" / "users" / "admin").exists(), (
        "Admin user should NOT be in sops/users/ (flake root)"
    )


CLAN_NIX_WITH_DIRECTORY_AND_MACHINE = """
{
  directory = ./clan;
  meta.name = "test-directory-settings";

  inventory.machines.my_machine = {};

  machines.my_machine = { ... }: {
    nixpkgs.hostPlatform = "x86_64-linux";
    clan.core.vars.generators.my_generator = {
      files.my_secret.secret = true;
      files.my_public.secret = false;
      script = "echo secret_value > $out/my_secret; echo public_value > $out/my_public";
    };
  };
}
"""


@pytest.mark.broken_on_darwin
@pytest.mark.with_core
def test_vars_generate_with_directory_setting(
    clan_flake: Callable[..., Flake],
    sops_setup: SopsSetup,
) -> None:
    """Test that vars generate creates files in the custom directory."""
    flake = clan_flake(raw=CLAN_NIX_WITH_DIRECTORY_AND_MACHINE)
    clan_dir = flake.path / "clan"
    clan_dir.mkdir(exist_ok=True)

    init_git(flake.path)
    sops_setup.init(flake.path)

    cli.run(["vars", "generate", "--flake", str(flake.path), "my_machine"])

    public_var_path = (
        clan_dir
        / "vars"
        / "per-machine"
        / "my_machine"
        / "my_generator"
        / "my_public"
        / "value"
    )
    assert public_var_path.exists(), (
        f"Public var should be in clan/vars/, not found at {public_var_path}"
    )
    assert public_var_path.read_text().strip() == "public_value", (
        "Public var should contain 'public_value'"
    )
    assert not (flake.path / "vars" / "per-machine" / "my_machine").exists(), (
        "Vars should NOT be in vars/ (flake root)"
    )

    secret_path = (
        clan_dir
        / "vars"
        / "per-machine"
        / "my_machine"
        / "my_generator"
        / "my_secret"
        / "secret"
    )
    assert secret_path.exists(), (
        f"Secret var should be in clan/vars/, not found at {secret_path}"
    )
