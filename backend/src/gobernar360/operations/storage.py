"""Where backups are kept: a directory and, if there is one, a storage that speaks S3."""

import hashlib
import hmac
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol
from urllib.parse import quote, urlsplit
from xml.etree import ElementTree

import httpx2

from gobernar360.core.config import Settings

PIECE = 1024 * 1024


class Storage(Protocol):
    name: str

    def names(self) -> list[str]: ...
    def put(self, path: Path) -> None: ...
    def get(self, name: str, path: Path) -> None: ...
    def delete(self, name: str) -> None: ...


class Directory:
    """The backups themselves are written here; see `backups.create`."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.name = str(path)

    def names(self) -> list[str]:
        return sorted(file.name for file in self.path.glob("*")) if self.path.exists() else []

    def put(self, path: Path) -> None:
        """It is already there."""

    def get(self, name: str, path: Path) -> None:
        path.write_bytes((self.path / name).read_bytes())

    def delete(self, name: str) -> None:
        (self.path / name).unlink()


def _hmac(key: bytes, message: str) -> bytes:
    return hmac.new(key, message.encode(), hashlib.sha256).digest()


def authorization(
    method: str,
    url: str,
    headers: dict[str, str],
    payload_hash: str,
    region: str,
    access_key: str,
    secret_key: str,
) -> str:
    """The `Authorization` header of AWS Signature Version 4, for the `s3` service. `headers`
    are all the signed ones, with `x-amz-date` among them."""
    parts = urlsplit(url)
    signed = {name.lower(): value.strip() for name, value in headers.items()}
    names = ";".join(sorted(signed))
    query = "&".join(sorted(parts.query.split("&"))) if parts.query else ""
    request = "\n".join(
        [
            method,
            parts.path or "/",
            query,
            *(f"{name}:{signed[name]}" for name in sorted(signed)),
            "",
            names,
            payload_hash,
        ]
    )
    moment = signed["x-amz-date"]
    scope = f"{moment[:8]}/{region}/s3/aws4_request"
    to_sign = "\n".join(
        ["AWS4-HMAC-SHA256", moment, scope, hashlib.sha256(request.encode()).hexdigest()]
    )
    key = f"AWS4{secret_key}".encode()
    for part in (moment[:8], region, "s3", "aws4_request"):
        key = _hmac(key, part)
    signature = hmac.new(key, to_sign.encode(), hashlib.sha256).hexdigest()
    return (
        f"AWS4-HMAC-SHA256 Credential={access_key}/{scope},"
        f"SignedHeaders={names},Signature={signature}"
    )


def _file_hash(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _read(path: Path) -> Iterator[bytes]:
    with path.open("rb") as file:
        while piece := file.read(PIECE):
            yield piece


EMPTY = hashlib.sha256(b"").hexdigest()
# One request uploads a file of up to 5 GB, which is what S3 allows.
TIMEOUT_SECONDS = 600


class S3:
    def __init__(self, settings: Settings, http: httpx2.Client | None = None) -> None:
        self._settings = settings
        self._http = http or httpx2.Client(timeout=TIMEOUT_SECONDS)
        self._base = f"{settings.backup_s3_endpoint.rstrip('/')}/{settings.backup_s3_bucket}"
        self.name = f"s3://{settings.backup_s3_bucket}/{settings.backup_s3_prefix}"

    def _headers(
        self, method: str, url: str, payload_hash: str, more: dict[str, str]
    ) -> dict[str, str]:
        settings = self._settings
        headers = {
            "host": urlsplit(url).netloc,
            "x-amz-content-sha256": payload_hash,
            "x-amz-date": datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"),
            **more,
        }
        headers["authorization"] = authorization(
            method,
            url,
            headers,
            payload_hash,
            settings.backup_s3_region,
            settings.backup_s3_access_key,
            settings.backup_s3_secret_key,
        )
        return headers

    def _address(self, name: str) -> str:
        return f"{self._base}/{quote(self._settings.backup_s3_prefix + name)}"

    def names(self) -> list[str]:
        prefix, found, token = self._settings.backup_s3_prefix, [], ""
        while True:
            query = {"list-type": "2", "prefix": prefix}
            if token:
                query["continuation-token"] = token
            url = f"{self._base}?" + "&".join(
                f"{name}={quote(value, safe='')}" for name, value in sorted(query.items())
            )
            response = self._http.get(url, headers=self._headers("GET", url, EMPTY, {}))
            response.raise_for_status()
            tree = ElementTree.fromstring(response.content)  # noqa: S314 - of our own storage
            namespace = tree.tag.partition("}")[0] + "}" if tree.tag.startswith("{") else ""
            found += [
                (key.text or "").removeprefix(prefix)
                for key in tree.iterfind(f"{namespace}Contents/{namespace}Key")
            ]
            token = tree.findtext(f"{namespace}NextContinuationToken") or ""
            if not token:
                return sorted(found)

    def put(self, path: Path) -> None:
        url, digest = self._address(path.name), _file_hash(path)
        headers = self._headers("PUT", url, digest, {"content-length": str(path.stat().st_size)})
        self._http.put(url, headers=headers, content=_read(path)).raise_for_status()

    def get(self, name: str, path: Path) -> None:
        url = self._address(name)
        headers = self._headers("GET", url, EMPTY, {})
        with self._http.stream("GET", url, headers=headers) as response, path.open("wb") as file:
            response.raise_for_status()
            for piece in response.iter_bytes(PIECE):
                file.write(piece)

    def delete(self, name: str) -> None:
        url = self._address(name)
        headers = self._headers("DELETE", url, EMPTY, {})
        self._http.delete(url, headers=headers).raise_for_status()


def storages(settings: Settings) -> list[Storage]:
    kept: list[Storage] = [Directory(Path(settings.backup_dir))]
    if settings.backup_s3_endpoint:
        kept.append(S3(settings))
    return kept
