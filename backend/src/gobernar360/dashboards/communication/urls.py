"""The address of a post is its identity: two ways of writing it are the same post."""

from urllib.parse import urlsplit

MAX_LENGTH = 500


def normalise_url(raw: str) -> str:
    """Strip it, lower-case the scheme and the host, and drop the fragment, the query and the
    trailing slash. Raises ValueError for anything that is not an http(s) address."""
    parts = urlsplit(raw.strip())
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        raise ValueError("The address must start with http:// or https://.")
    address = f"{parts.scheme.lower()}://{parts.netloc.lower()}{parts.path.rstrip('/')}"
    if len(address) > MAX_LENGTH:
        raise ValueError("The address is too long.")
    return address
