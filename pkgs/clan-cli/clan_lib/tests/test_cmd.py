from clan_lib.cmd import RunOpts, run


def test_empty_input() -> None:
    """The command sees the end of its input instead of waiting for more"""
    assert run(["cat"], RunOpts(input=b"", timeout=10)).stdout == ""
