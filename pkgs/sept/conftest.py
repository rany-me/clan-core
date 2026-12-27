import logging

import pytest
from sept_lib.custom_logger import setup_logging

# Every fixture registered here will be available in sept_cli and sept_lib
pytest_plugins = [
    "sept_cli.tests.temporary_dir",
    "sept_cli.tests.root",
    "sept_cli.tests.sshd",
    "sept_cli.tests.hosts",
    "sept_cli.tests.command",
    "sept_cli.tests.ports",
]


# Executed on pytest session start
def pytest_sessionstart(session: pytest.Session) -> None:
    # This function will be called once at the beginning of the test session
    print("Starting pytest session")
    # You can access the session config, items, testsfailed, etc.
    print(f"Session config: {session.config}")

    setup_logging(logging.DEBUG)
