"""Files encrypted in pieces, so that a large one is never whole in memory.

Each piece is sealed with AES-256-GCM under a nonce made of a random prefix, its number and
whether it is the last one: changing, reordering, dropping or cutting pieces is noticed.
"""

import os
from base64 import urlsafe_b64decode
from collections.abc import Iterable, Iterator
from typing import BinaryIO

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"G360BK1\n"
PIECE = 1024 * 1024
TAG = 16
PREFIX = 7


class WrongKeyOrDamaged(Exception):
    """It was encrypted with another key, or it is not as it was written."""


def _cipher(key: str) -> AESGCM:
    return AESGCM(urlsafe_b64decode(key))


def _nonce(prefix: bytes, number: int, is_last: bool) -> bytes:
    return prefix + number.to_bytes(4) + bytes([is_last])


def _with_last[T](items: Iterable[T]) -> Iterator[tuple[T, bool]]:
    iterator = iter(items)
    current = next(iterator)
    for following in iterator:
        yield current, False
        current = following
    yield current, True


def _pieces(source: BinaryIO, size: int) -> Iterator[bytes]:
    """Full pieces and a shorter one; an empty file is an empty piece."""
    piece = source.read(size)
    yield piece
    while piece := source.read(size):
        yield piece


def encrypt(source: BinaryIO, target: BinaryIO, key: str) -> None:
    cipher, prefix = _cipher(key), os.urandom(PREFIX)
    target.write(MAGIC + prefix)
    for number, (piece, is_last) in enumerate(_with_last(_pieces(source, PIECE))):
        target.write(cipher.encrypt(_nonce(prefix, number, is_last), piece, MAGIC))


def decrypt(source: BinaryIO, target: BinaryIO, key: str) -> None:
    """Nothing read from `target` can be trusted until this ends without an error."""
    if source.read(len(MAGIC)) != MAGIC:
        raise WrongKeyOrDamaged("It is not a backup of gobernar360.")
    cipher, prefix = _cipher(key), source.read(PREFIX)
    try:
        for number, (piece, is_last) in enumerate(_with_last(_pieces(source, PIECE + TAG))):
            target.write(cipher.decrypt(_nonce(prefix, number, is_last), piece, MAGIC))
    except InvalidTag:
        raise WrongKeyOrDamaged(
            "The key is not the one it was encrypted with, or the file is damaged."
        ) from None
