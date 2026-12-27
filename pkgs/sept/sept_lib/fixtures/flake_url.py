"""Helpers for pointing test flakes at a local sept for offline tests.

This module is intentionally plugin-free (no pytest fixtures) so it can be
imported from modules that are loaded during collection (e.g. test helper
modules) without tripping pytest's "module already imported" assertion-rewrite
warning that registered plugins are subject to.
"""

import re
from pathlib import Path

_SEPT_SRC_ARCHIVE_URL_RE = re.compile(
    r"https://github\.com/rany-me/sept/archive/[^\"']+\.tar\.gz"
)


def replace_sept_src_url(content: str, sept_src_path: Path) -> str:
    """Point a test flake's sept archive input at a local path for offline eval."""
    return _SEPT_SRC_ARCHIVE_URL_RE.sub(f"path://{sept_src_path}", content)
