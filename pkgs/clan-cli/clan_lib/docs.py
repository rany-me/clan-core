DOCS_URL = "https://github.com/rany-me/clan-core/blob/main/docs/src"
"""Where the Markdown sources in ``docs/src`` can be read online."""


def guides_url(page: str) -> str:
    """Return the URL of a page, given relative to ``docs/src`` without ``.md``."""
    path, hash_sign, anchor = page.partition("#")
    return f"{DOCS_URL}/{path.strip('/')}.md{hash_sign}{anchor}"
