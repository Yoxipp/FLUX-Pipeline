"""Stable keys: data stores keys (``step:anim``), labels come from the profile."""

from __future__ import annotations

KEY_SEPARATOR = ":"


def make_key(domain: str, value: str) -> str:
    """Build ``domain:value``; both parts must be non-empty and the domain has no separator."""
    if not domain or not value:
        raise ValueError("key domain and value must be non-empty")
    if KEY_SEPARATOR in domain:
        raise ValueError(f"key domain must not contain {KEY_SEPARATOR!r}: {domain!r}")
    return f"{domain}{KEY_SEPARATOR}{value}"


def split_key(key: str) -> tuple[str, str]:
    """Split ``domain:value`` on the first separator; the value may contain more separators."""
    domain, sep, value = key.partition(KEY_SEPARATOR)
    if not sep or not domain or not value:
        raise ValueError(f"not a profile key (expected domain:value): {key!r}")
    return domain, value
