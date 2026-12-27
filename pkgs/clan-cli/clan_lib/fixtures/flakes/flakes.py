import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from clan_lib.cmd import RunOpts, run
from clan_lib.flake.flake import Flake


@pytest.fixture(scope="session")
def offline_template(tmp_path_factory: Any, offline_session_flake_hook: Any) -> Path:
    base_tmp = tmp_path_factory.mktemp("minimal-clan-template")
    template = Path(__file__).parent / Path("lib_clan")
    dst_dir = base_tmp / "offline"

    shutil.copytree(template, dst_dir, dirs_exist_ok=True, symlinks=True)

    # Empty clan.nix file for evaluation of the template
    clan_nix_file = dst_dir / "clan.nix"
    with (clan_nix_file).open("w") as f:
        f.write(r"""{ }""")

    clan_json_file = dst_dir / "clan.json"
    with (clan_json_file).open("w") as f:
        f.write(r"""{ }""")

    inventory_json_file = dst_dir / "inventory.json"
    with (inventory_json_file).open("w") as f:
        f.write(r"""{ }""")

    # expensive call ~6 seconds
    # Run in session scope to avoid repeated calls
    offline_session_flake_hook(dst_dir)

    return dst_dir


@pytest.fixture
def clan_flake(
    tmp_path: Path,
    offline_template: Path,
) -> Callable[..., Flake]:
    def factory(
        clan: dict[str, Any] | None = None,
        raw: str | None = None,
    ) -> Flake:
        if clan is None and raw is None:
            msg = "Either 'clan' or 'raw' must be provided to create a Flake."
            raise ValueError(msg)

        dest = tmp_path / "my-clan"
        # Has a lock file, which would take ~6 seconds to generate
        shutil.copytree(offline_template, dest, symlinks=True)
        run(["git", "init"], RunOpts(cwd=dest))
        run(["git", "add", "."], RunOpts(cwd=dest))

        if clan is not None:
            with (dest / "clan.json").open("w") as f:
                f.write(json.dumps(clan))

        if raw is not None:
            with (dest / "clan.nix").open("w") as f:
                f.write(raw)

        return Flake(str(dest))

    return factory
