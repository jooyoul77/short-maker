"""Convert text into URL-friendly slugs."""

import re

_NON_ALNUM_RUN = re.compile(r"[^a-z0-9]+")


def slugify(text: str) -> str:
    """Lowercase ``text``, replace each run of non-alphanumeric characters
    with a single '-', and strip leading/trailing '-'.

    >>> slugify("Hello, World!")
    'hello-world'
    """
    lowered = text.lower()
    return _NON_ALNUM_RUN.sub("-", lowered).strip("-")
