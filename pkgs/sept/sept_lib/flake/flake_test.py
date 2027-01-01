import json
import logging
from pathlib import Path

import pytest
from sept_cli.tests.fixtures_flakes import SeptFlake, create_test_machine_config

from sept_lib.cmd import run
from sept_lib.errors import CmdOut, SeptCmdError
from sept_lib.flake.flake import (
    Flake,
    FlakeCache,
    FlakeCacheEntry,
    SeptSelectError,
    parse_selector,
    selectors_as_dict,
    selectors_as_json,
)
from sept_lib.nix import nix_command

log = logging.getLogger(__name__)


def test_parse_selector() -> None:
    selectors = parse_selector("x")
    assert selectors_as_dict(selectors) == [
        {"type": "str", "value": "x"},
    ]
    selectors = parse_selector("?x")
    assert selectors_as_dict(selectors) == [
        {"type": "maybe", "value": "x"},
    ]
    selectors = parse_selector('"x"')
    assert selectors_as_dict(selectors) == [
        {"type": "str", "value": "x"},
    ]
    selectors = parse_selector("*")
    assert selectors_as_dict(selectors) == [
        {"type": "all"},
    ]
    selectors = parse_selector("{x}")
    assert selectors_as_dict(selectors) == [
        {
            "type": "set",
            "value": [
                {"type": "str", "value": "x"},
            ],
        },
    ]
    selectors = parse_selector("{x}.y")
    assert selectors_as_dict(selectors) == [
        {
            "type": "set",
            "value": [
                {"type": "str", "value": "x"},
            ],
        },
        {"type": "str", "value": "y"},
    ]
    selectors = parse_selector("x.y.z")
    assert selectors_as_dict(selectors) == [
        {"type": "str", "value": "x"},
        {"type": "str", "value": "y"},
        {"type": "str", "value": "z"},
    ]
    selectors = parse_selector("x.*")
    assert selectors_as_dict(selectors) == [
        {"type": "str", "value": "x"},
        {"type": "all"},
    ]
    selectors = parse_selector("*.x")
    assert selectors_as_dict(selectors) == [
        {"type": "all"},
        {"type": "str", "value": "x"},
    ]
    selectors = parse_selector("x.*.z")
    assert selectors_as_dict(selectors) == [
        {"type": "str", "value": "x"},
        {"type": "all"},
        {"type": "str", "value": "z"},
    ]
    selectors = parse_selector("x.{y,z}")
    assert selectors_as_dict(selectors) == [
        {"type": "str", "value": "x"},
        {
            "type": "set",
            "value": [
                {"type": "str", "value": "y"},
                {"type": "str", "value": "z"},
            ],
        },
    ]
    selectors = parse_selector("x.?zzz.{y,?z,x,*}")
    assert selectors_as_dict(selectors) == [
        {"type": "str", "value": "x"},
        {"type": "maybe", "value": "zzz"},
        {
            "type": "set",
            "value": [
                {"type": "str", "value": "y"},
                {"type": "maybe", "value": "z"},
                {"type": "str", "value": "x"},
                {"type": "str", "value": "*"},
            ],
        },
    ]

    selectors = parse_selector('x."?zzz".?zzz\\.asd..{y,\\?z,"x,",*}')
    assert selectors_as_dict(selectors) == [
        {"type": "str", "value": "x"},
        {"type": "str", "value": "?zzz"},
        {"type": "maybe", "value": "zzz.asd"},
        {"type": "str", "value": ""},
        {
            "type": "set",
            "value": [
                {"type": "str", "value": "y"},
                {"type": "str", "value": "?z"},
                {"type": "str", "value": "x,"},
                {"type": "str", "value": "*"},
            ],
        },
    ]


def test_select() -> None:
    test_cache = FlakeCacheEntry()

    test_cache.insert("bla", parse_selector("a.b.c"))
    assert test_cache.select(parse_selector("a.b.c")) == "bla"
    assert test_cache.select(parse_selector("a.b")) == {"c": "bla"}
    assert test_cache.select(parse_selector("a")) == {"b": {"c": "bla"}}
    assert test_cache.select(parse_selector("a.b.?c")) == {"c": "bla"}
    assert test_cache.select(parse_selector("a.?b.?c")) == {"b": {"c": "bla"}}
    assert test_cache.select(parse_selector("a.?c")) == {}
    assert test_cache.select(parse_selector("a.?x.c")) == {}
    assert test_cache.select(parse_selector("a.*")) == {"b": {"c": "bla"}}
    assert test_cache.select(parse_selector("a.*.*")) == {"b": {"c": "bla"}}
    assert test_cache.select(parse_selector("a.*.c")) == {"b": "bla"}
    assert test_cache.select(parse_selector("a.b.*")) == {"c": "bla"}
    assert test_cache.select(parse_selector("a.{b}.c")) == {"b": "bla"}
    assert test_cache.select(parse_selector("a.{b}.{c}")) == {"b": {"c": "bla"}}
    assert test_cache.select(parse_selector("a.b.{c}")) == {"c": "bla"}
    assert test_cache.select(parse_selector("a.{?b}.c")) == {"b": "bla"}
    assert test_cache.select(parse_selector("a.{?b,?x}.c")) == {"b": "bla"}
    with pytest.raises(KeyError):
        test_cache.select(parse_selector("a.b.x"))
    with pytest.raises(KeyError):
        test_cache.select(parse_selector("a.b.c.x"))
    with pytest.raises(KeyError):
        test_cache.select(parse_selector("a.{b,x}.c"))

    testdict = {"x": {"y": [123, 345, 456], "z": "bla"}}
    test_cache.insert(testdict, parse_selector("testdict"))
    assert test_cache["testdict"]["x"]["z"].value == "bla"
    selectors = parse_selector("testdict.x.z")
    assert test_cache.select(selectors) == "bla"
    selectors = parse_selector("testdict.x.z.z")
    with pytest.raises(KeyError):
        test_cache.select(selectors)
    selectors = parse_selector("testdict.x.y.0")
    assert test_cache.select(selectors) == 123
    selectors = parse_selector("testdict.x.z.1")
    with pytest.raises(KeyError):
        test_cache.select(selectors)

    testdict2 = {"x": {"y": {"a": 1, "b": 2}, "z": None}, "n": {}}
    test_cache.insert(testdict2, parse_selector("testdict2"))
    assert test_cache.select(parse_selector("testdict2.n")) == {}
    assert test_cache.select(parse_selector("testdict2.?n")) == {"n": {}}
    assert test_cache.select(parse_selector("testdict2.x.*.?a")) == {"y": {"a": 1}}
    assert test_cache.select(parse_selector("testdict2.x.z.?a")) == {}
    assert test_cache.select(parse_selector("testdict2.x.z.{?a}")) == {}
    assert test_cache.select(parse_selector("testdict2.x.z.{}")) == {}
    with pytest.raises(KeyError):
        test_cache.select(parse_selector("testdict2.x.z.a"))
    with pytest.raises(KeyError):
        test_cache.select(parse_selector("testdict2.x.z.{a}"))
    with pytest.raises(KeyError):
        test_cache.select(parse_selector("testdict2.x.z.{a,?b}"))


def test_apply_selectors() -> None:
    """Evaluate select.nix on selectors parsed by parse_selector."""
    testdata = {
        "somedict": {
            "hello": "world",
            "foo": {"something": {"x": "hi", "y": "there", "z": "sup"}},
            "foo.bar": "baz",
            "foo.baz": "bar",
            "foo,baz": "foo",
        },
        "somelists": [
            {"name": "foo", "data": {"a": ":)"}},
            {"name": "bar", "data": {"b": ":|"}},
            {"name": "baz", "data": {"c": ":("}},
        ],
        "null": None,
    }
    cases = {
        "somelists.0.name": "foo",
        "somelists.*.name": ["foo", "bar", "baz"],
        "somelists.{0,2}.name": ["foo", "baz"],
        "somelists.?2.data.c": [":("],
        "somelists.?3": [],
        "somedict.hello": "world",
        'somedict."foo.bar"': "baz",
        "somedict.foo.something.{x,y}": {"x": "hi", "y": "there"},
        "somedict.foo.something.*": {"x": "hi", "y": "there", "z": "sup"},
        'somedict.{"foo.bar",foo.baz,"foo,baz"}': {
            "foo.bar": "baz",
            "foo.baz": "bar",
            "foo,baz": "foo",
        },
        "somedict.foo.?something.x": {"something": "hi"},
        "somedict.foo.?nothing.x": {},
        "somedict.foo.something.{?x,?z,?a}": {"x": "hi", "z": "sup"},
        "null.{?no}": {},
        "null.?no": {},
        "null.{}": {},
    }
    select_nix = Path(__file__).parent / "select.nix"
    args = json.dumps(
        {
            "testdata": testdata,
            "selectors": [
                json.loads(selectors_as_json(parse_selector(selector)))
                for selector in cases
            ],
        }
    )
    expr = f"""
        let
          applySelectors = ({select_nix.read_text()});
          args = builtins.fromJSON ''{args}'';
        in
          map (selectors: applySelectors selectors args.testdata) args.selectors
    """
    results = json.loads(run(nix_command(["eval", "--json", "--expr", expr])).stdout)
    assert dict(zip(cases, results, strict=True)) == cases


def test_out_path() -> None:
    testdict = {"x": {"y": [123, 345, 456], "z": "/nix/store/abc-bla"}}
    test_cache = FlakeCacheEntry()
    test_cache.insert(testdict, [])
    selectors = parse_selector("x.z")
    assert test_cache.select(selectors) == "/nix/store/abc-bla"
    selectors = parse_selector("x.z.outPath")
    assert test_cache.select(selectors) == "/nix/store/abc-bla"


def test_out_path_in_multiselect_raises_exception() -> None:
    with pytest.raises(ValueError, match="Cannot use 'outPath' in multiselect"):
        parse_selector("{outPath}")

    with pytest.raises(ValueError, match="Cannot use 'outPath' in multiselect"):
        parse_selector("x.{y,outPath}")

    with pytest.raises(ValueError, match="Cannot use 'outPath' in multiselect"):
        parse_selector("a.b.{c,d,outPath,e}")

    with pytest.raises(ValueError, match="Cannot use 'outPath' in multiselect"):
        parse_selector("{?outPath}")


@pytest.mark.broken_on_darwin
@pytest.mark.with_core
def test_conditional_all_selector(flake: SeptFlake) -> None:
    flake.machines["machine1"] = create_test_machine_config()
    flake.refresh()

    flake1 = Flake(str(flake.path))
    flake2 = Flake(str(flake.path))
    flake1.invalidate_cache()
    flake2.invalidate_cache()
    assert isinstance(flake1._cache, FlakeCache)
    assert isinstance(flake2._cache, FlakeCache)

    log.info("First select")
    res1 = flake1.select("inputs.*.{?narHash,?missing}")

    log.info("Second (cached) select")
    res2 = flake1.select("inputs.*.{?narHash,?missing}")

    assert res1 == res2
    assert "narHash" in res1["sept"]
    assert "missing" not in res1["sept"]

    flake2.invalidate_cache()


def _create_mock_cmd_error(stderr: str) -> SeptCmdError:
    """Create a mock SeptCmdError with the given stderr."""
    cmd_out = CmdOut(
        stdout="",
        stderr=stderr,
        env=None,
        cwd=Path("/tmp"),  # noqa: S108
        command_list=["nix", "build"],
        returncode=1,
        msg=None,
    )
    return SeptCmdError(cmd_out)


def test_sept_select_error_single_line_error() -> None:
    """Test that SeptSelectError correctly extracts single line error messages."""
    stderr = """
       (stack trace truncated; use '--show-trace' to show the full, detailed trace)

       error: attribute 'foo' missing
Return Code: 1
"""
    cmd_error = _create_mock_cmd_error(stderr)
    error = SeptSelectError(
        flake_identifier="/tmp/test-flake",  # noqa: S108
        selectors=["foo.bar"],
        cmd_error=cmd_error,
    )
    assert error.description is not None
    assert "attribute 'foo' missing" in error.description


def test_sept_select_error_multiline_error() -> None:
    """Test that SeptSelectError correctly extracts multiline error messages."""
    stderr = """
       (stack trace truncated; use '--show-trace' to show the full, detailed trace)

       error: Instance: 'instances.monitoring' uses the following roles:
       ["telegraf"]

       But the sept-service module 'monitoring' only defines roles:
       ["client","server"]

       Error context: <sept>-monitoring

Return Code: 1
"""
    cmd_error = _create_mock_cmd_error(stderr)
    error = SeptSelectError(
        flake_identifier="/tmp/test-flake",  # noqa: S108
        selectors=["instances.monitoring"],
        cmd_error=cmd_error,
    )
    assert error.description is not None
    # Verify the full multiline message is captured, not just the first line
    assert (
        "Instance: 'instances.monitoring' uses the following roles:"
        in error.description
    )
    assert '["telegraf"]' in error.description
    assert (
        "But the sept-service module 'monitoring' only defines roles:"
        in error.description
    )
    assert '["client","server"]' in error.description
    assert "Error context: <sept>-monitoring" in error.description


def test_sept_select_error_multiline_preserves_structure() -> None:
    """Test that SeptSelectError preserves the structure of multiline errors."""
    stderr = """error: evaluation aborted with the following error message:

       This is line 1.
       This is line 2.
       This is line 3.

"""
    cmd_error = _create_mock_cmd_error(stderr)
    error = SeptSelectError(
        flake_identifier="/tmp/test-flake",  # noqa: S108
        selectors=["test"],
        cmd_error=cmd_error,
    )
    assert error.description is not None
    assert "line 1" in error.description
    assert "line 2" in error.description
    assert "line 3" in error.description


def test_sept_select_error_no_cmd_error() -> None:
    """Test SeptSelectError without cmd_error uses provided description."""
    error = SeptSelectError(
        flake_identifier="/tmp/test-flake",  # noqa: S108
        selectors=["foo.bar"],
        cmd_error=None,
        description="Custom description",
    )
    assert error.description == "Custom description"


def test_sept_select_error_explicit_description_overrides_cmd_error() -> None:
    """Test that explicit description is not overridden by cmd_error extraction."""
    stderr = "error: some error from nix"
    cmd_error = _create_mock_cmd_error(stderr)
    error = SeptSelectError(
        flake_identifier="/tmp/test-flake",  # noqa: S108
        selectors=["foo.bar"],
        cmd_error=cmd_error,
        description="Explicit description",
    )
    # When description is explicitly provided, it should not be overridden
    assert error.description == "Explicit description"


def test_sept_select_error_no_error_pattern_in_stderr() -> None:
    """Test SeptSelectError when stderr doesn't contain 'error:' pattern."""
    stderr = "some other output without error pattern"
    cmd_error = _create_mock_cmd_error(stderr)
    error = SeptSelectError(
        flake_identifier="/tmp/test-flake",  # noqa: S108
        selectors=["foo.bar"],
        cmd_error=cmd_error,
    )
    # No description should be extracted if pattern doesn't match
    assert error.description is None


def test_sept_select_error_newline_after_colon() -> None:
    """Nix wraps long messages to the line after 'error:' — with nothing but
    whitespace on the 'error:' line itself. The parser must still extract them.
    """
    stderr = """error:
       The `coredns` sept service has been moved out of sept and now lives in
       the `sept-community` flake.
"""
    cmd_error = _create_mock_cmd_error(stderr)
    error = SeptSelectError(
        flake_identifier="/tmp/test-flake",  # noqa: S108
        selectors=["septInternals.machines"],
        cmd_error=cmd_error,
    )
    assert error.description is not None
    assert "coredns" in error.description
    assert "sept-community" in error.description


def test_sept_select_error_takes_last_error_marker() -> None:
    """When --show-trace produces many 'error:' markers, the last one is the
    user-facing throw message. Picking the first captures the whole trace.
    """
    stderr = """error:
       … while calling the 'derivationStrict' builtin
       … while evaluating attribute 'result'
       … while evaluating the file 'foo.nix':
       … while calling the 'throw' builtin

       error:
       The actual user-facing message lives here.
"""
    cmd_error = _create_mock_cmd_error(stderr)
    error = SeptSelectError(
        flake_identifier="/tmp/test-flake",  # noqa: S108
        selectors=["septInternals.foo"],
        cmd_error=cmd_error,
    )
    assert error.description is not None
    assert "The actual user-facing message lives here." in error.description
    assert "derivationStrict" not in error.description
