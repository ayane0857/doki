"""Network metadata and installer download tests for the GUI updater."""

from __future__ import annotations

import hashlib
import io
import urllib.error
from pathlib import Path
from types import SimpleNamespace

import pytest
from cryptography import x509
from sigstore.models import Bundle
from sigstore.verify import Verifier, policy

import doki.updater as updater


class FakeResponse(io.BytesIO):
    def __init__(self, body: bytes) -> None:
        super().__init__(body)
        self.headers = {"Content-Length": str(len(body))}


@pytest.mark.parametrize("value", ["", " " * 2, "x" * 40, "0" * 39, "0" * 41])
def test_release_version_rejects_empty_and_invalid_values(value: str) -> None:
    with pytest.raises(updater.UpdateError, match="最新版情報"):
        updater.parse_release_version(value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [("A" * 40, "a" * 40), ("b" * 40, "b" * 40), (b"C" * 40 + b"\r\n", "c" * 40)],
)
def test_release_version_normalizes_hex_case(value, expected: str) -> None:
    assert updater.parse_release_version(value) == expected


def test_latest_release_uses_short_network_timeout(monkeypatch) -> None:
    requested: dict[str, object] = {}

    def fake_urlopen(request, timeout: float):
        requested.update(
            url=request.full_url,
            accept=request.get_header("Accept"),
            timeout=timeout,
        )
        return FakeResponse(b"A" * 40)

    monkeypatch.setattr(updater.urllib.request, "urlopen", fake_urlopen)

    assert updater.resolve_latest_release() == "a" * 40
    assert requested == {
        "url": updater.GITHUB_LATEST_COMMIT_API_URL,
        "accept": "application/vnd.github.sha",
        "timeout": updater.REQUEST_TIMEOUT_SECONDS,
    }
    assert updater.REQUEST_TIMEOUT_SECONDS <= 10


@pytest.mark.parametrize(
    "metadata", [b"not-a-sha", b"a" * 39, b"a" * 41, b"\xff"]
)
def test_latest_release_rejects_invalid_sha(monkeypatch, metadata: bytes) -> None:
    monkeypatch.setattr(
        updater.urllib.request, "urlopen", lambda *_args, **_kwargs: FakeResponse(metadata)
    )

    with pytest.raises(updater.UpdateError, match="最新版情報"):
        updater.resolve_latest_release()


def test_update_comparison_skips_current_and_dev_builds() -> None:
    commit = "a" * 40

    assert not updater.update_available(commit, commit.upper())
    assert not updater.update_available("dev", "b" * 40)
    assert not updater.update_available("invalid", "b" * 40)
    assert updater.update_available(commit, "b" * 40)


@pytest.mark.parametrize(
    "metadata",
    ["", "  ", "not-a-hash", "g" * 64, "a" * 63, "a" * 65],
)
def test_checksum_metadata_rejects_invalid_first_field(metadata: str) -> None:
    with pytest.raises(updater.UpdateError, match="SHA-256"):
        updater.parse_sha256_metadata(metadata)


def test_checksum_metadata_uses_first_field_and_normalizes_case() -> None:
    assert updater.parse_sha256_metadata("A" * 64 + "  PotteryVolume-Setup.exe\n") == "a" * 64


def test_non_https_urls_are_rejected() -> None:
    for url in ("http://example.com/update", "file:///tmp/setup.exe", "https:///missing-host"):
        with pytest.raises(updater.UpdateError, match="HTTPS"):
            updater.validate_https_url(url)


def test_http_latest_commit_url_is_rejected_before_network_access(monkeypatch) -> None:
    monkeypatch.setattr(
        updater, "GITHUB_LATEST_COMMIT_API_URL", "http://example.com/latest"
    )
    monkeypatch.setattr(
        updater.urllib.request,
        "urlopen",
        lambda *_args, **_kwargs: pytest.fail("HTTP URLs must be rejected before access"),
    )

    with pytest.raises(updater.UpdateError, match="HTTPS"):
        updater.resolve_latest_release()


def test_redirect_to_http_is_rejected(monkeypatch) -> None:
    class RedirectedResponse(FakeResponse):
        def geturl(self) -> str:
            return "http://example.com/latest"

    monkeypatch.setattr(
        updater.urllib.request,
        "urlopen",
        lambda *_args, **_kwargs: RedirectedResponse(b"a" * 40),
    )

    with pytest.raises(updater.UpdateError, match="HTTPS"):
        updater.resolve_latest_release()


@pytest.mark.parametrize("mismatch", [None, "workflow", "commit", "issuer"])
def test_checksum_requires_approved_workflow_commit_and_issuer(monkeypatch, mismatch):
    commit = "d" * 40
    issuer = "https://token.actions.githubusercontent.com"
    workflow = "https://github.com/ayane0857/doki/.github/workflows/build-exe.yml@refs/heads/master"
    if mismatch == "workflow":
        workflow = workflow.replace("master", "other")
    if mismatch == "issuer":
        issuer = "https://example.com"
    actual_commit = "e" * 40 if mismatch == "commit" else commit
    san = x509.SubjectAlternativeName([x509.UniformResourceIdentifier(workflow)])
    extensions = [x509.Extension(san.oid, False, san)]
    for oid, value in (
        (policy.OIDCIssuer.oid, issuer),
        (policy.GitHubWorkflowSHA.oid, actual_commit),
    ):
        extensions.append(x509.Extension(oid, False, x509.UnrecognizedExtension(oid, value.encode())))
    certificate = SimpleNamespace(extensions=x509.Extensions(extensions))
    data = b"checksum bytes\n"
    verified = []

    def verify_artifact(metadata, bundle, expected):
        assert metadata == data and bundle == b"signature"
        expected.verify(certificate)
        verified.append(True)

    monkeypatch.setattr(Bundle, "from_json", staticmethod(lambda raw: raw))
    monkeypatch.setattr(
        Verifier, "production", lambda **kwargs: SimpleNamespace(verify_artifact=verify_artifact)
    )
    if mismatch:
        with pytest.raises(updater.UpdateError, match="署名"):
            updater._verify_setup_checksum(commit, data, b"signature")
        assert not verified
    else:
        updater._verify_setup_checksum(commit, data, b"signature")
        assert verified


@pytest.mark.parametrize("signature", [b"", b"{}", b"X" * (256 * 1024 + 1)])
def test_invalid_signature_stops_before_setup_download(monkeypatch, tmp_path, signature):
    requested = []

    def fake_urlopen(url, timeout):
        requested.append(url)
        if url.endswith(".sha256"):
            return FakeResponse(b"0" * 64 + b"  PotteryVolume-Setup.exe\n")
        return FakeResponse(signature)

    monkeypatch.setattr(updater.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(updater.UpdateError):
        updater.download_setup("b" * 40, tmp_path / "setup.exe")
    assert all(not url.endswith(".exe") for url in requested)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("name", [b"other.exe", b"PotteryVolume-Setup.exe\nextra", b""])
def test_signed_checksum_must_name_only_the_setup(monkeypatch, name):
    def fake_urlopen(url, timeout):
        if url.endswith(".sha256"):
            return FakeResponse(b"0" * 64 + b"  " + name + b"\n")
        return FakeResponse(b"signature")

    monkeypatch.setattr(updater.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(updater, "_verify_setup_checksum", lambda *_: None)
    with pytest.raises(updater.UpdateError, match="ファイル名"):
        updater.fetch_setup_sha256("a" * 40)


def test_setup_download_streams_verifies_and_replaces_destination(
    monkeypatch, tmp_path: Path
) -> None:
    version = "d" * 40
    payload = b"verified setup"
    expected = hashlib.sha256(payload).hexdigest()
    destination = tmp_path / "download" / "PotteryVolume-Setup.exe"
    destination.parent.mkdir()
    destination.write_bytes(b"old setup")
    requested: list[str] = []
    checked = []
    checksum = f"{expected}  PotteryVolume-Setup.exe\n".encode("ascii")

    def fake_urlopen(url: str, timeout: float):
        requested.append(url)
        if url.endswith(".sha256"):
            return FakeResponse(checksum)
        if url.endswith(".sigstore.json"):
            return FakeResponse(b"signature")
        assert checked == [(version, checksum, b"signature")]
        return FakeResponse(payload)

    monkeypatch.setattr(updater, "_verify_setup_checksum", lambda *args: checked.append(args))
    monkeypatch.setattr(updater.urllib.request, "urlopen", fake_urlopen)
    progress: list[tuple[int, int | None]] = []

    result = updater.download_setup(
        version, destination, progress=lambda received, total: progress.append((received, total)) or True
    )

    assert result == destination
    assert destination.read_bytes() == payload
    assert requested == [
        f"{updater.PAYLOAD_BASE_URL}/PotteryVolume-Setup.exe.sha256",
        f"{updater.PAYLOAD_BASE_URL}/PotteryVolume-Setup.exe.sha256.sigstore.json",
        f"{updater.PAYLOAD_BASE_URL}/PotteryVolume-Setup.exe",
    ]
    assert progress[-1] == (len(payload), len(payload))
    assert not destination.with_name(destination.name + ".part").exists()


def test_hash_mismatch_does_not_publish_setup_or_leave_partial_file(
    monkeypatch, tmp_path: Path
) -> None:
    version = "e" * 40
    payload = b"tampered setup"
    destination = tmp_path / "PotteryVolume-Setup.exe"
    destination.write_bytes(b"existing verified setup")

    monkeypatch.setattr(updater, "fetch_setup_sha256", lambda *_: "0" * 64)
    monkeypatch.setattr(updater.urllib.request, "urlopen", lambda *a, **kw: FakeResponse(payload))

    with pytest.raises(updater.UpdateError, match="一致しません"):
        updater.download_setup(version, destination)

    assert destination.read_bytes() == b"existing verified setup"
    assert not destination.with_name(destination.name + ".part").exists()


def test_cancelled_setup_download_removes_partial_file(monkeypatch, tmp_path: Path) -> None:
    version = "f" * 40
    payload = b"setup bytes"
    expected = hashlib.sha256(payload).hexdigest()

    monkeypatch.setattr(updater, "fetch_setup_sha256", lambda *_: expected)
    monkeypatch.setattr(updater.urllib.request, "urlopen", lambda *a, **kw: FakeResponse(payload))
    destination = tmp_path / "setup.exe"

    with pytest.raises(updater.DownloadCancelled):
        updater.download_setup(version, destination, progress=lambda _received, _total: False)

    assert not destination.exists()
    assert not destination.with_name(destination.name + ".part").exists()


def test_network_failure_is_propagated_for_worker_to_log(monkeypatch) -> None:
    def offline(*_args, **_kwargs):
        raise urllib.error.URLError("offline")

    monkeypatch.setattr(updater.urllib.request, "urlopen", offline)

    with pytest.raises(urllib.error.URLError):
        updater.resolve_latest_release()
