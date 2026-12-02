"""Strict, opaque MCA institution ID syntax supported by verified list originals.

Existing seven-to-64-character ASCII IDs remain valid. The only new class is
four-to-five ASCII digits, observed as string IDs in cached original HTTP pages.
"""

import re


IDENTIFIER = re.compile(r'(?:[A-Za-z0-9_-]{7,64}|[0-9]{4,5})')


def is_supported_id(value: object) -> bool:
    """Accept a source ID without changing its type, case, or leading zeros."""
    return type(value) is str and IDENTIFIER.fullmatch(value) is not None
