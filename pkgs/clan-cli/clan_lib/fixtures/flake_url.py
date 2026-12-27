"""Helpers for pointing test flakes at a local clan-core for offline tests.

This module is intentionally plugin-free (no pytest fixtures) so it can be
imported from modules that are loaded during collection (e.g. test helper
modules) without tripping pytest's "module already imported" assertion-rewrite
warning that registered plugins are subject to.
"""

import re
from pathlib import Path

_CLAN_CORE_ARCHIVE_URL_RE = re.compile(
    r"https://git\.clan\.lol/clan/clan-core/archive/[^\"']+\.tar\.gz"
)


def replace_clan_core_url(content: str, clan_core_path: Path) -> str:
    """Point a test flake's clan-core archive input at a local path for offline eval."""
    return _CLAN_CORE_ARCHIVE_URL_RE.sub(f"path://{clan_core_path}", content)
