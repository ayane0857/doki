"""Exercise the Store packaging helpers without a Windows SDK or signing key."""

import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile

import build_msix as msix
import pytest
from PIL import Image

from doki.scale.bundled_models import MODELS

CONFIG = {
    "identity_name": "DOSSOK.LocalTest",
    "publisher": "CN=DOSSOK Local Test",
    "publisher_display_name": "テスト & Developer",
    "display_name": 'DOSSOK "テスト"',
    "description": "土器実測図 <解析>",
    "version": "0.1.13",
    "arch": "x64",
}


def test_store_version_is_monotonic_across_first_major_release():
    assert msix.store_version("0.1.13") == "1.1.13.0"
    assert msix.store_version("0.65535.65535") == "1.65535.65535.0"
    assert msix.store_version("1.0.0") == "2.0.0.0"
    assert msix.store_version("65534.65535.65535") == "65535.65535.65535.0"


@pytest.mark.parametrize(
    "invalid",
    ["", "1.2", "1.2.3.4", "1.2.3rc1", "1.-1.0", "65535.0.0", "1.65536.1", "0.1.65536"],
)
def test_invalid_version(invalid):
    with pytest.raises(ValueError):
        msix.store_version(invalid)


@pytest.mark.parametrize(
    ("key", "bad"),
    [
        ("identity_name", ""),
        ("identity_name", "bad_name"),
        ("identity_name", "a" * 51),
        ("publisher", ""),
        ("publisher", "DOSSOK"),
        ("publisher", "CN="),
        ("publisher_display_name", "   "),
        ("display_name", "test\n"),
    ],
)
def test_invalid_identity(key, bad):
    with pytest.raises(ValueError):
        msix.manifest(**{**CONFIG, key: bad})


def test_desktop_manifest_and_icons(tmp_path):
    root = ET.fromstring(msix.manifest(**CONFIG))
    assert root.find("{*}Identity").attrib == {
        "Name": CONFIG["identity_name"],
        "Publisher": CONFIG["publisher"],
        "Version": "1.1.13.0",
        "ProcessorArchitecture": "x64",
    }
    assert root.findtext(".//{*}PublisherDisplayName") == CONFIG["publisher_display_name"]
    assert root.find(".//{*}TargetDeviceFamily").get("Name") == "Windows.Desktop"
    app = root.find(".//{*}Application")
    assert app.get("Id") == "DOSSOK"
    assert app.find(".//{*}ExecutionAlias").get("Alias") == "DOSSOK.exe"
    assert app.get("Executable") == r"PotteryVolume_gui\DOSSOK.exe"
    assert app.get("EntryPoint") == "Windows.FullTrustApplication"
    assert [entry.get("Name") for entry in root.find("{*}Capabilities")] == ["runFullTrust"]
    visual = app.find("{*}VisualElements")
    assert visual.get("DisplayName") == CONFIG["display_name"]
    assert visual.get("Description") == CONFIG["description"]
    assets = tmp_path / "Assets"
    msix.make_assets(assets)
    for filename, size in (
        (visual.get("Square44x44Logo"), 44),
        (visual.get("Square150x150Logo"), 150),
        (root.findtext(".//{*}Logo"), 50),
        ("Assets/Square150x150Logo.scale-400.png", 600),
        ("Assets/Square44x44Logo.targetsize-32_altform-unplated.png", 32),
    ):
        with Image.open(tmp_path / filename.replace("\\", "/")) as icon:
            assert icon.size == (size, size)
            assert icon.mode == "RGBA"
            assert icon.getpixel((0, 0))[3] == 0
            assert icon.getbbox() is not None


def write_pe(path: Path, machine: int) -> None:
    path.write_bytes(
        b"MZ" + bytes(58) + (64).to_bytes(4, "little") + b"PE\0\0" + machine.to_bytes(2, "little")
    )


@pytest.mark.parametrize(("machine", "arch"), [(0x8664, "x64"), (0xAA64, "arm64"), (0x14C, "x86")])
def test_architecture_comes_from_pe(tmp_path, machine, arch):
    executable = tmp_path / "test.exe"
    write_pe(executable, machine)
    assert msix.architecture(executable) == arch
    write_pe(executable, 0)
    with pytest.raises(ValueError, match="PE"):
        msix.architecture(executable)


def test_payload_checks_runtime_plugins_models_and_metadata(tmp_path):
    import rapidocr

    source = tmp_path / "日本語 ビルド"
    internal = source / "_internal"
    for filename in (
        "THIRD_PARTY_LICENSES.txt",
        "README.txt",
        "doki/gui/doki.ico",
        "base_library.zip",
        "vcruntime140.dll",
        "msvcp140.dll",
        "PySide6/Qt6Core.dll",
        "PySide6/Qt6Gui.dll",
        "PySide6/Qt6Widgets.dll",
        "PySide6/plugins/platforms/qwindows.dll",
        "matplotlib/mpl-data/matplotlibrc",
        "onnxruntime/capi/onnxruntime_pybind11_state.pyd",
        "onnxruntime/capi/onnxruntime.dll",
        "rapidocr/config.yaml",
    ):
        path = internal / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"payload")
    write_pe(source / msix.EXE, 0x8664)
    write_pe(internal / "python314.dll", 0x8664)
    (internal / "BUILD_INFO.json").write_text('{"version":"0.1.13"}', encoding="utf-8")
    models = internal / "rapidocr/models"
    models.mkdir()
    for name, _ in MODELS.values():
        (models / name).write_bytes((Path(rapidocr.__file__).parent / "models" / name).read_bytes())
    assert msix.validate_payload(source, "0.1.13") == "x64"
    with pytest.raises(ValueError, match="version"):
        msix.validate_payload(source, "0.1.14")
    (models / MODELS["Det"][0]).write_bytes(b"broken")
    with pytest.raises(ValueError, match="SHA-256"):
        msix.validate_payload(source, "0.1.13")
    write_pe(internal / "python314.dll", 0xAA64)
    with pytest.raises(ValueError, match="runtime"):
        msix.validate_payload(source, "0.1.13")
    (internal / "PySide6/plugins/platforms/qwindows.dll").unlink()
    with pytest.raises(ValueError, match="qwindows"):
        msix.validate_payload(source, "0.1.13")


def test_msix_verification_checks_every_staged_file_and_rejects_signatures(tmp_path):
    staging = tmp_path / "stage"
    staging.mkdir()
    package = tmp_path / "test.msix"
    (staging / "AppxManifest.xml").write_bytes(msix.manifest(**CONFIG))
    (staging / "GMT+0").write_bytes(b"data")
    with ZipFile(package, "w") as archive:
        archive.write(staging / "AppxManifest.xml", "AppxManifest.xml")
        archive.writestr("GMT%2B0", b"data")
        for name in ("AppxBlockMap.xml", "[Content_Types].xml", "resources.pri"):
            archive.writestr(name, b"data")
    msix.verify_package(package, staging)
    (staging / "extra.dll").write_bytes(b"plugin")
    with pytest.raises(ValueError, match="extra.dll"):
        msix.verify_package(package, staging)
    with ZipFile(package, "a") as archive:
        archive.writestr("AppxSignature.p7x", b"signature")
    with pytest.raises(ValueError, match="signature"):
        msix.verify_package(package, staging)
