import re
import textwrap

import pytest
from clan_cli.tests.fixtures_flakes import ClanFlake
from clan_cli.tests.helpers import cli

ANSI = re.compile(r"\033\[[0-9;]*m")


@pytest.mark.broken_on_darwin
@pytest.mark.with_core
def test_vars_list_covers_every_placement(
    monkeypatch: pytest.MonkeyPatch,
    flake_with_sops: ClanFlake,
    capsys: pytest.CaptureFixture,
) -> None:
    """`clan vars list` without a machine lists shared and per-machine vars."""
    flake = flake_with_sops
    flake.clan_nix_raw = textwrap.dedent(r"""
        {
            machines.jon = {
                clan.core.vars.generators.wifi = {
                    files.ssid.secret = false;
                    files.password.deploy = true;
                    script = ''
                        echo "home-network" > $out/ssid
                        echo "s3cret" > $out/password
                    '';
                };
                clan.core.vars.generators.root-ca = {
                    share = true;
                    files.cert.secret = false;
                    files.key.deploy = false;
                    script = ''
                        echo "CA-CERT-BODY" > $out/cert
                        echo "CA-KEY-BODY" > $out/key
                    '';
                };
            };
            machines.sara = { };
        }
    """)
    flake.refresh()
    monkeypatch.chdir(flake.path)

    cli.run(["vars", "generate", "--flake", str(flake.path)])

    capsys.readouterr()
    cli.run(["vars", "list", "--flake", str(flake.path)])
    out = ANSI.sub("", capsys.readouterr().out)
    lines = out.split("\n")

    assert "Shared" in out
    assert "Per-Machine" in out
    # A shared public var is deployed to every machine that declares it
    assert any("○ cert" in line and line.endswith("(jon)") for line in lines)
    assert any("● key" in line and line.endswith("no-deploy") for line in lines)
    # per-machine scope, grouped by machine and generator, without the machine
    assert "jon" in out
    assert any(line.endswith("○ ssid") for line in lines)
    assert any(line.endswith("● password") for line in lines)
    assert "(jon)" not in out.split("Per-Machine")[1]
    # every no-deploy starts at the same column
    assert len({line.index("no-deploy") for line in lines if "no-deploy" in line}) == 1
    # no value is ever printed, public or secret
    assert "home-network" not in out
    assert "s3cret" not in out
    assert "CA-KEY-BODY" not in out

    # With a machine the flat listing is unchanged
    capsys.readouterr()
    cli.run(["vars", "list", "jon", "--flake", str(flake.path)])
    machine_out = ANSI.sub("", capsys.readouterr().out)
    assert "wifi/ssid: home-network" in machine_out
    assert "wifi/password: ********" in machine_out
