"""The storage that speaks S3, against a small one that checks what a real one would."""

import hashlib
from urllib.parse import parse_qs, unquote, urlsplit

import httpx2
import pytest

from gobernar360.core.config import Settings
from gobernar360.operations.storage import S3, Directory, authorization, storages

ACCESS, SECRET = "AKIAIOSFODNN7EXAMPLE", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"


def test_the_signature_is_the_one_of_the_examples_of_amazon():
    """ "GET Object" and "List Objects" of its documentation of Signature Version 4."""
    empty = hashlib.sha256(b"").hexdigest()
    common = {
        "host": "examplebucket.s3.amazonaws.com",
        "x-amz-content-sha256": empty,
        "x-amz-date": "20130524T000000Z",
    }
    base = "https://examplebucket.s3.amazonaws.com"

    def signature(url: str, headers: dict) -> str:
        return authorization("GET", url, headers, empty, "us-east-1", ACCESS, SECRET)

    assert signature(f"{base}/test.txt", common | {"range": "bytes=0-9"}) == (
        f"AWS4-HMAC-SHA256 Credential={ACCESS}/20130524/us-east-1/s3/aws4_request,"
        "SignedHeaders=host;range;x-amz-content-sha256;x-amz-date,"
        "Signature=f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41"
    )
    assert signature(f"{base}/?prefix=J&max-keys=2", common).endswith(
        "Signature=34b48302e7b5fa45bde8084f4b7868a86f0a534bc59db6670ed5711ef69dc6f7"
    )


class FakeS3:
    """Keeps objects in memory and refuses what is not signed as it should be."""

    def __init__(self, page: int = 2) -> None:
        self.objects: dict[str, bytes] = {}
        self._page = page

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        content = request.read()
        sent = dict(request.headers)
        signed = sent["authorization"].split("SignedHeaders=")[1].split(",")[0].split(";")
        expected = authorization(
            request.method,
            str(request.url),
            {name: sent[name] for name in signed},
            sent["x-amz-content-sha256"],
            "cordoba",
            ACCESS,
            SECRET,
        )
        if (
            sent["authorization"] != expected
            or hashlib.sha256(content).hexdigest() != sent["x-amz-content-sha256"]
        ):
            return httpx2.Response(403)
        path = unquote(urlsplit(str(request.url)).path)
        assert path.startswith("/copias")
        key = path.removeprefix("/copias").removeprefix("/")
        if request.method == "PUT":
            # S3 does not take an upload whose size it is not told.
            assert sent["content-length"] == str(len(content))
            self.objects[key] = content
            return httpx2.Response(200)
        if request.method == "DELETE":
            del self.objects[key]
            return httpx2.Response(204)
        if key:
            found = self.objects.get(key)
            return httpx2.Response(404) if found is None else httpx2.Response(200, content=found)
        return self._list(parse_qs(urlsplit(str(request.url)).query))

    def _list(self, query: dict[str, list[str]]) -> httpx2.Response:
        keys = sorted(key for key in self.objects if key.startswith(query["prefix"][0]))
        start = int(query.get("continuation-token", ["0"])[0])
        end = start + self._page
        more = f"<NextContinuationToken>{end}</NextContinuationToken>" if end < len(keys) else ""
        items = "".join(f"<Contents><Key>{key}</Key></Contents>" for key in keys[start:end])
        return httpx2.Response(
            200,
            text='<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
            f"{items}{more}</ListBucketResult>",
        )


def _settings(**changes) -> Settings:
    return Settings(
        _env_file=None,
        backup_s3_endpoint="https://s3.example.test/",
        backup_s3_bucket="copias",
        backup_s3_region="cordoba",
        backup_s3_access_key=ACCESS,
        backup_s3_secret_key=SECRET,
        **changes,
    )


def test_files_are_put_listed_brought_back_and_deleted(tmp_path):
    fake = FakeS3()
    storage = S3(_settings(), httpx2.Client(transport=httpx2.MockTransport(fake)))
    for number in range(5):
        (tmp_path / f"copia-{number}").write_bytes(b"contenido %d" % number)
        storage.put(tmp_path / f"copia-{number}")
    fake.objects["otra cosa"] = b"de otro"

    assert storage.name == "s3://copias/gobernar360/"
    # All of them, though they come in pages, and nothing outside its prefix.
    assert storage.names() == [f"copia-{number}" for number in range(5)]
    storage.get("copia-3", tmp_path / "vuelta")
    assert (tmp_path / "vuelta").read_bytes() == b"contenido 3"
    storage.delete("copia-3")
    assert "copia-3" not in storage.names()


def test_a_refusal_is_an_error(tmp_path):
    wrong = _settings().model_copy(update={"backup_s3_secret_key": "otra"})
    storage = S3(wrong, httpx2.Client(transport=httpx2.MockTransport(FakeS3())))
    (tmp_path / "copia").write_bytes(b"x")

    for action in (
        storage.names,
        lambda: storage.put(tmp_path / "copia"),
        lambda: storage.get("copia", tmp_path / "vuelta"),
        lambda: storage.delete("copia"),
    ):
        with pytest.raises(httpx2.HTTPStatusError):
            action()


def test_the_directory_is_always_one_of_them_and_s3_when_it_is_set(tmp_path):
    kept = storages(_settings(backup_dir=str(tmp_path / "nuevo")))

    assert [type(storage) for storage in kept] == [Directory, S3]
    assert kept[0].names() == []
    assert len(storages(Settings(_env_file=None))) == 1
