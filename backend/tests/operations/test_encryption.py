import io

import pytest
from cryptography.fernet import Fernet

from gobernar360.operations import encryption
from gobernar360.operations.encryption import MAGIC, WrongKeyOrDamaged, decrypt, encrypt

KEY = Fernet.generate_key().decode()


@pytest.fixture(autouse=True)
def small_pieces(monkeypatch):
    monkeypatch.setattr(encryption, "PIECE", 10)


def _sealed(content: bytes) -> bytes:
    target = io.BytesIO()
    encrypt(io.BytesIO(content), target, KEY)
    return target.getvalue()


def _opened(sealed: bytes, key: str = KEY) -> bytes:
    target = io.BytesIO()
    decrypt(io.BytesIO(sealed), target, key)
    return target.getvalue()


@pytest.mark.parametrize("size", [0, 1, 9, 10, 11, 20, 35])
def test_it_comes_back_as_it_was(size):
    content = bytes(range(size))
    sealed = _sealed(content)

    assert _opened(sealed) == content
    assert size < 9 or content not in sealed
    # The same content is never written the same way twice.
    assert _sealed(content) != sealed


def test_another_key_does_not_open_it():
    with pytest.raises(WrongKeyOrDamaged, match="The key is not the one"):
        _opened(_sealed(b"secret"), Fernet.generate_key().decode())


def _swap(sealed: bytes) -> bytes:
    start, piece = len(MAGIC) + 7, 10 + 16
    first, second = sealed[start : start + piece], sealed[start + piece : start + 2 * piece]
    return sealed[:start] + second + first + sealed[start + 2 * piece :]


@pytest.mark.parametrize(
    "change",
    [
        lambda sealed: sealed[:-1] + bytes([sealed[-1] ^ 1]),
        # Without its last piece, which would be a shorter backup that looks whole.
        lambda sealed: sealed[: len(MAGIC) + 7 + 2 * 26],
        _swap,
        lambda sealed: sealed + sealed[-26:],
    ],
)
def test_any_change_is_noticed(change):
    with pytest.raises(WrongKeyOrDamaged):
        _opened(change(_sealed(b"x" * 30)))


def test_something_else_is_not_a_backup():
    with pytest.raises(WrongKeyOrDamaged, match="It is not a backup of gobernar360"):
        _opened(b"PGDMP...")
