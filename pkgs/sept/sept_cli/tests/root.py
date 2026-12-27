import os
from pathlib import Path

import pytest

TEST_ROOT = Path(__file__).parent.resolve()
PROJECT_ROOT = TEST_ROOT.parent
if SEPT_SRC_ := os.environ.get("SEPT_SRC_PATH"):
    SEPT_SRC = Path(SEPT_SRC_)
else:
    SEPT_SRC = PROJECT_ROOT.parent.parent.parent


@pytest.fixture(scope="session")
def project_root() -> Path:
    """Root directory the sept"""
    return PROJECT_ROOT


@pytest.fixture(scope="session")
def test_root() -> Path:
    """Root directory of the tests"""
    return TEST_ROOT


@pytest.fixture(scope="session")
def test_lib_root() -> Path:
    """Root directory of the sept-lib tests"""
    return PROJECT_ROOT.parent / "sept_lib" / "tests"


@pytest.fixture(scope="session")
def sept_src() -> Path:
    """Directory of the sept flake"""
    return SEPT_SRC
