"""Self-updating is only safe when Windows reports no package identity."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from doki import updater, windows_package
from doki.gui import app


@pytest.mark.parametrize(
    ("result", "packaged", "allowed"),
    [(122, True, False), (0, True, False), (15700, False, True), (5, None, False)],
)
def test_package_probe(monkeypatch, result, packaged, allowed):
    monkeypatch.setattr(windows_package, "_query_package", lambda: result)
    windows_package.has_package_identity.cache_clear()
    try:
        assert windows_package.has_package_identity() is packaged
        assert windows_package.self_updates_allowed() is allowed
    finally:
        windows_package.has_package_identity.cache_clear()


def test_non_windows_does_not_load_kernel32(monkeypatch):
    monkeypatch.setattr(windows_package, "os", SimpleNamespace(name="posix"))
    assert windows_package._query_package() == 15700


def test_unavailable_api_blocks_updates(monkeypatch):
    def unavailable():
        raise OSError("unavailable")

    monkeypatch.setattr(windows_package, "_query_package", unavailable)
    windows_package.has_package_identity.cache_clear()
    try:
        assert not windows_package.self_updates_allowed()
    finally:
        windows_package.has_package_identity.cache_clear()


def test_msix_never_accesses_github_or_setup_files(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(windows_package, "has_package_identity", lambda: True)
    monkeypatch.setattr(updater, "_open_https_url", lambda *a, **kw: pytest.fail("network"))
    commit = "a" * 40
    destination = tmp_path / "download/Setup.exe"
    assert not updater.update_available(commit, "b" * 40)
    with pytest.raises(updater.UpdateError, match="アプリ内更新"):
        updater.resolve_latest_release()
    with pytest.raises(updater.UpdateError, match="アプリ内更新"):
        updater.fetch_setup_sha256(commit)
    with pytest.raises(updater.UpdateError, match="アプリ内更新"):
        updater.download_setup(commit, destination)
    assert not destination.parent.exists()


def test_packaged_app_does_not_share_settings_or_inno_mutex(monkeypatch):
    monkeypatch.setattr(windows_package, "has_package_identity", lambda: False)
    assert app._application_name() == "PotteryVolume"
    monkeypatch.setattr(windows_package, "has_package_identity", lambda: True)
    assert app._application_name() == "PotteryVolumeMSIX"
    monkeypatch.setattr(app, "_APPLICATION_MUTEX_HANDLE", None)
    app._retain_application_mutex()
    assert app._APPLICATION_MUTEX_HANDLE is None


def test_packaged_ocr_uses_bundled_models_without_downloading(monkeypatch):
    from rapidocr.utils.download_file import DownloadFile

    from doki.analysis.image import read_image
    from doki.scale import ocr

    monkeypatch.setattr(windows_package, "has_package_identity", lambda: True)
    monkeypatch.setattr(DownloadFile, "run", lambda *_: pytest.fail("model download"))
    image = read_image(Path(__file__).parent / "fixtures/scale_image.png")
    ocr._ocr_engine.cache_clear()
    try:
        engine = ocr._ocr_engine()
        result = engine(image)
        assert result.txts
        assert engine.text_det and engine.text_cls and engine.text_rec
    finally:
        ocr._ocr_engine.cache_clear()
