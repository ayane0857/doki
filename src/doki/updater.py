"""GUI updater network and file-verification logic, independent of Qt."""

from __future__ import annotations

import hashlib
import os
import re
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from doki import windows_package

GITHUB_REPOSITORY = "ayane0857/doki"
GITHUB_RELEASES_BASE_URL = f"https://github.com/{GITHUB_REPOSITORY}/releases/download"
GITHUB_LATEST_COMMIT_API_URL = (
    f"https://api.github.com/repos/{GITHUB_REPOSITORY}/commits/latest"
)
PAYLOAD_BASE_URL = f"{GITHUB_RELEASES_BASE_URL}/latest"
UPDATE_WORKFLOW = (
    f"https://github.com/{GITHUB_REPOSITORY}/.github/workflows/build-exe.yml@refs/heads/master"
)
GITHUB_ISSUER = "https://token.actions.githubusercontent.com"
REQUEST_TIMEOUT_SECONDS = 8
DOWNLOAD_CHUNK_SIZE = 1024 * 256
_RELEASE_PATTERN = re.compile(r"[0-9a-fA-F]{40}\Z")
_SHA256_PATTERN = re.compile(r"[0-9a-fA-F]{64}\Z")


class UpdateError(RuntimeError):
    """Raised when release metadata or a downloaded installer is invalid."""


class DownloadCancelled(UpdateError):
    """Raised when the user cancels an installer download."""


ProgressCallback = Callable[[int, int | None], bool]


def _require_self_updates() -> None:
    if not windows_package.self_updates_allowed():
        raise UpdateError("この環境ではアプリ内更新を利用できません。")


def validate_https_url(url: str) -> str:
    """Return a URL only when it uses HTTPS and has a host name."""
    parsed = urlparse(url)
    if parsed.scheme.lower() != "https" or not parsed.netloc:
        raise UpdateError("HTTPS 以外の更新URLは利用できません。")
    return url


def _open_https_url(
    url: str, timeout: float, *, headers: dict[str, str] | None = None
) -> Any:
    """Open a URL and reject redirects whose final URL is not HTTPS."""
    request = urllib.request.Request(url, headers=headers) if headers else url
    response = urllib.request.urlopen(request, timeout=timeout)
    try:
        get_url = getattr(response, "geturl", None)
        if callable(get_url):
            final_url = get_url()
            if not isinstance(final_url, str):
                raise UpdateError("更新サーバーの応答URLが不正です。")
            validate_https_url(final_url)
    except Exception:
        response.close()
        raise
    return response


def parse_release_version(content: str | bytes) -> str:
    """Parse and normalize a 40-character hexadecimal release commit."""
    try:
        value = content.decode("ascii") if isinstance(content, bytes) else content
    except UnicodeDecodeError as exc:
        raise UpdateError("最新版情報の形式が不正です。") from exc
    value = value.strip()
    if not _RELEASE_PATTERN.fullmatch(value):
        raise UpdateError("最新版情報の形式が不正です。")
    return value.lower()


def resolve_latest_release(timeout: float = REQUEST_TIMEOUT_SECONDS) -> str:
    """Fetch the commit targeted by the rolling GitHub latest tag."""
    _require_self_updates()
    url = validate_https_url(GITHUB_LATEST_COMMIT_API_URL)
    with _open_https_url(
        url, timeout, headers={"Accept": "application/vnd.github.sha"}
    ) as response:
        return parse_release_version(response.read(256))


def update_available(build_commit: str, latest_commit: str) -> bool:
    """Return whether a packaged build should offer the specified release."""
    if not windows_package.self_updates_allowed():
        return False
    if build_commit.lower() == "dev" or not _RELEASE_PATTERN.fullmatch(build_commit):
        return False
    latest = parse_release_version(latest_commit)
    return build_commit.lower() != latest


def sha256(path: Path) -> str:
    """Return the lowercase SHA-256 digest for a file."""
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(DOWNLOAD_CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_sha256_metadata(metadata: str | bytes) -> str:
    """Read the first SHA-256 field from a standard .sha256 file."""
    try:
        value = metadata.decode("ascii") if isinstance(metadata, bytes) else metadata
    except UnicodeDecodeError as exc:
        raise UpdateError("Setup.exe の SHA-256 情報が不正です。") from exc
    fields = value.strip().split()
    if not fields or not _SHA256_PATTERN.fullmatch(fields[0]):
        raise UpdateError("Setup.exe の SHA-256 情報が不正です。")
    return fields[0].lower()


def _verify_setup_checksum(commit: str, metadata: bytes, signature: bytes) -> None:
    """Authenticate the exact checksum bytes against the approved workflow and commit."""
    from sigstore.models import Bundle
    from sigstore.verify import Verifier, policy

    expected = policy.AllOf([
        policy.Identity(identity=UPDATE_WORKFLOW, issuer=GITHUB_ISSUER),
        policy.GitHubWorkflowSHA(commit),
    ])
    try:
        bundle = Bundle.from_json(signature)
        Verifier.production(offline=True).verify_artifact(metadata, bundle, expected)
    except Exception as exc:
        raise UpdateError(
            "更新の署名または対象コミットを確認できません。更新を再確認してください。"
        ) from exc


def _fetch_metadata(url: str, timeout: float, limit: int) -> bytes:
    with _open_https_url(url, timeout) as response:
        data: bytes = response.read(limit + 1)
    if not data or len(data) > limit:
        raise UpdateError("更新情報のサイズが不正です。")
    return data


def fetch_setup_sha256(commit: str, timeout: float = REQUEST_TIMEOUT_SECONDS) -> str:
    """Reject unsigned metadata and releases that changed after user confirmation."""
    _require_self_updates()
    commit = parse_release_version(commit)
    url = validate_https_url(f"{PAYLOAD_BASE_URL}/PotteryVolume-Setup.exe.sha256")
    metadata = _fetch_metadata(url, timeout, 4096)
    signature = _fetch_metadata(url + ".sigstore.json", timeout, 256 * 1024)
    _verify_setup_checksum(commit, metadata, signature)
    if metadata.split()[1:] != [b"PotteryVolume-Setup.exe"]:
        raise UpdateError("更新情報のファイル名が一致しません。")
    return parse_sha256_metadata(metadata)


def download_setup(
    commit: str,
    destination: Path,
    *,
    progress: ProgressCallback | None = None,
    timeout: float = REQUEST_TIMEOUT_SECONDS,
) -> Path:
    """Download a Setup.exe, verify its checksum, then atomically publish it."""
    _require_self_updates()
    expected_hash = fetch_setup_sha256(commit, timeout)
    url = validate_https_url(
        f"{PAYLOAD_BASE_URL}/PotteryVolume-Setup.exe"
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".part")
    temporary.unlink(missing_ok=True)
    digest = hashlib.sha256()
    received = 0
    try:
        with _open_https_url(url, timeout) as response:
            raw_length = getattr(response, "headers", {}).get("Content-Length")
            total = int(raw_length) if raw_length and raw_length.isdigit() else None
            if progress is not None and not progress(0, total):
                raise DownloadCancelled("更新プログラムのダウンロードを中止しました。")
            with temporary.open("wb") as file:
                while chunk := response.read(DOWNLOAD_CHUNK_SIZE):
                    file.write(chunk)
                    digest.update(chunk)
                    received += len(chunk)
                    if progress is not None and not progress(received, total):
                        raise DownloadCancelled(
                            "更新プログラムのダウンロードを中止しました。"
                        )
        if digest.hexdigest() != expected_hash:
            raise UpdateError("Setup.exe の SHA-256 が一致しません。")
        os.replace(temporary, destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return destination
