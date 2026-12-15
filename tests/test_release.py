import hashlib
import io
import tarfile

import httpx
import pytest

from mandi.ingest import release


def make_archive() -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        data = b'{"key": "x"}\n'
        info = tarfile.TarInfo("bronze/manifest.jsonl")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def client_for(archive: bytes, checksum: str) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith(".sha256"):
            return httpx.Response(200, text=f"{checksum}  bronze-state33.tar.gz\n")
        return httpx.Response(200, content=archive)
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_fetch_verifies_and_unpacks(tmp_path):
    archive = make_archive()
    root = release.fetch(33, tmp_path, client=client_for(archive, hashlib.sha256(archive).hexdigest()))
    assert (root / "manifest.jsonl").read_text() == '{"key": "x"}\n'
    assert not (tmp_path / "bronze-state33.tar.gz").exists()  # archive cleaned up


def test_fetch_rejects_wrong_checksum(tmp_path):
    with pytest.raises(ValueError, match="checksum mismatch"):
        release.fetch(33, tmp_path, client=client_for(make_archive(), "0" * 64))
    assert not (tmp_path / "bronze").exists()


def test_names():
    assert release.tag_name(33) == "data-bronze-state33"
    assert release.asset_name(33) == "bronze-state33.tar.gz"
