"""Package the existing PyInstaller GUI directory for Microsoft Store submission."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote
from zipfile import BadZipFile, ZipFile

from PIL import Image

BUILD = Path(__file__).resolve().parents[1]
ROOT = BUILD.parent
GUI = "PotteryVolume_gui"
EXE = "DOSSOK.exe"
ICON = ROOT / "src/doki/gui/doki.ico"
TEMPLATE = BUILD / "msix/AppxManifest.xml"

if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "src"))

from doki.scale.bundled_models import model_parameters  # noqa: E402


def store_version(version: str) -> str:
    # The Store reserves revision and disallows major zero. Offset every major
    # so the first 1.x release still ranks above all previously submitted 0.x.
    if not re.fullmatch(r"(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}", version):
        raise ValueError(f"Expected numeric project.version X.Y.Z, got {version!r}")
    major, minor, build = map(int, version.split("."))
    if max(major + 1, minor, build) > 65535:
        raise ValueError("MSIX version component exceeds 65535 after the major offset")
    return f"{major + 1}.{minor}.{build}.0"


def architecture(executable: Path) -> str:
    """Read the PE machine field, independent of the SDK host and Python bitness."""
    with executable.open("rb") as file:
        if file.read(2) == b"MZ":
            file.seek(0x3C)
            file.seek(int.from_bytes(file.read(4), "little"))
            if file.read(4) == b"PE\0\0":
                machine = int.from_bytes(file.read(2), "little")
                arches = {0x8664: "x64", 0xAA64: "arm64", 0x014C: "x86"}
                if machine in arches:
                    return arches[machine]
    raise ValueError(f"Invalid or unsupported Windows PE: {executable}")


def manifest(
    *,
    identity_name: str,
    publisher: str,
    publisher_display_name: str,
    display_name: str,
    description: str,
    version: str,
    arch: str,
) -> bytes:
    for field, value in (
        ("Identity Name", identity_name),
        ("Publisher", publisher),
        ("PublisherDisplayName", publisher_display_name),
        ("DisplayName", display_name),
        ("Description", description),
    ):
        if not value or value != value.strip() or not value.isprintable():
            raise ValueError(f"Missing or invalid {field}")
    if not re.fullmatch(r"[A-Za-z0-9.-]{3,50}", identity_name):
        raise ValueError("Invalid Identity Name: expected 3-50 letters, digits, dots or hyphens")
    if not re.fullmatch(r"CN=[^,\s].*", publisher):
        raise ValueError("Invalid Publisher: copy the full CN=... value from Partner Center")

    for _, (prefix, uri) in ET.iterparse(TEMPLATE, events=["start-ns"]):
        ET.register_namespace(prefix, uri)
    root = ET.parse(TEMPLATE).getroot()
    root.find("{*}Identity").attrib.update(
        Name=identity_name,
        Publisher=publisher,
        Version=store_version(version),
        ProcessorArchitecture=arch,
    )
    properties = root.find("{*}Properties")
    properties.find("{*}DisplayName").text = display_name
    properties.find("{*}PublisherDisplayName").text = publisher_display_name
    properties.find("{*}Description").text = description
    root.find(".//{*}VisualElements").attrib.update(
        DisplayName=display_name, Description=description
    )
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def make_assets(directory: Path) -> None:
    directory.mkdir()
    with Image.open(ICON) as icon:
        source = icon.convert("RGBA")  # Pillow selects the largest frame.
    for name, base in (("Square44x44Logo", 44), ("Square150x150Logo", 150), ("StoreLogo", 50)):
        for scale in (100, 125, 150, 200, 400):
            size = (base * scale + 50) // 100
            image = source.resize((size, size), Image.Resampling.LANCZOS)
            image.save(directory / f"{name}.scale-{scale}.png")
            if scale == 100:
                image.save(directory / f"{name}.png")
    for size in (16, 20, 24, 30, 32, 36, 40, 48, 60, 64, 72, 80, 96, 256):
        image = source.resize((size, size), Image.Resampling.LANCZOS)
        for theme in ("", "_altform-unplated", "_altform-lightunplated"):
            image.save(directory / f"Square44x44Logo.targetsize-{size}{theme}.png")


def validate_payload(source: Path, version: str) -> str:
    if not (source / EXE).is_file():
        raise ValueError(f"Missing {source / EXE}. Run build\\build_exe.bat first.")
    internal = source / "_internal"
    for pattern in (
        "BUILD_INFO.json",
        "THIRD_PARTY_LICENSES.txt",
        "README.txt",
        "doki/gui/doki.ico",
        "base_library.zip",
        "vcruntime140.dll",
        "msvcp140.dll",
        "PySide6/Qt6Core.dll",
        "PySide6/Qt6Gui.dll",
        "PySide6/Qt6Widgets.dll",
        "PySide6/**/platforms/qwindows.dll",
        "matplotlib/mpl-data/matplotlibrc",
        "onnxruntime/capi/onnxruntime_pybind11_state*.pyd",
        "onnxruntime/capi/onnxruntime.dll",
        "rapidocr/config.yaml",
    ):
        if not any(path.is_file() and path.stat().st_size for path in internal.glob(pattern)):
            raise ValueError(f"Missing or empty PyInstaller file: _internal/{pattern}")
    if json.loads((internal / "BUILD_INFO.json").read_text(encoding="utf-8"))["version"] != version:
        raise ValueError("GUI version differs from project.version. Rebuild the EXE.")
    arch = architecture(source / EXE)
    runtimes = list(internal.glob("python3[0-9][0-9].dll"))
    if len(runtimes) != 1 or architecture(runtimes[0]) != arch:
        raise ValueError(f"Expected one matching {arch} Python runtime DLL")
    model_parameters(internal / "rapidocr/models")
    return arch


def verify_package(package: Path, staging: Path) -> None:
    """Check all staged files, including plugins and data added by future hooks."""
    with ZipFile(package) as archive:
        # MakeAppx encodes OPC part names, e.g. tzdata/zoneinfo/GMT%2B0.
        entries = {
            unquote(entry.filename.replace("\\", "/")): entry for entry in archive.infolist()
        }
        if "AppxSignature.p7x" in entries:
            raise ValueError("Unexpected package signature")
        for name in (
            "AppxBlockMap.xml",
            "[Content_Types].xml",
            "resources.pri",
            "AppxManifest.xml",
        ):
            if name not in entries or not entries[name].file_size:
                raise ValueError(f"Missing MSIX component: {name}")
        for path in staging.rglob("*"):
            if path.is_file():
                name = path.relative_to(staging).as_posix()
                if name not in entries or entries[name].file_size != path.stat().st_size:
                    raise ValueError(f"Missing or truncated MSIX file: {name}")
        if archive.read(entries["AppxManifest.xml"]) != (staging / "AppxManifest.xml").read_bytes():
            raise ValueError("Packaged manifest differs from generated manifest")
        bad_file = archive.testzip()
        if bad_file:
            raise ValueError(f"Corrupt MSIX entry: {bad_file}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk-bin", type=Path, required=True)
    parser.add_argument("--identity-name", required=True)
    parser.add_argument("--publisher", required=True)
    parser.add_argument("--publisher-display-name", required=True)
    parser.add_argument("--display-name", required=True)
    parser.add_argument("--local-test", action="store_true")
    args = parser.parse_args()
    with (ROOT / "pyproject.toml").open("rb") as file:
        project = tomllib.load(file)["project"]
    version = project["version"]
    source = BUILD / "dist" / GUI
    arch = validate_payload(source, version)
    xml = manifest(
        identity_name=args.identity_name,
        publisher=args.publisher,
        publisher_display_name=args.publisher_display_name,
        display_name=args.display_name,
        description=project["description"],
        version=version,
        arch=arch,
    )
    print(f"Store version: {store_version(version)} ({arch})", flush=True)
    output = BUILD / "dist" / ("msix-local" if args.local_test else "msix")
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUILD, prefix="msix-") as temp:
        staging = Path(temp) / "stage"
        staging.mkdir()
        manifest_path = staging / "AppxManifest.xml"
        make_assets(staging / "Assets")
        pri = Path(temp) / "resources.pri"
        subprocess.run(
            [
                args.sdk_bin / "MakePri.exe",
                "new",
                "/pr",
                staging,
                "/cf",
                BUILD / "msix/priconfig.xml",
                "/in",
                args.identity_name,
                "/of",
                pri,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        pri.replace(staging / pri.name)
        manifest_path.write_bytes(xml)
        shutil.copy2(ROOT / "LICENSE", staging)
        shutil.copytree(source, staging / GUI)
        suffix = "-local-unsigned" if args.local_test else ""
        package = Path(temp) / f"DOSSOK-{version}-{arch}{suffix}.msix"
        subprocess.run(
            [
                args.sdk_bin / "MakeAppx.exe",
                "pack",
                "/d",
                staging,
                "/p",
                package,
                "/h",
                "SHA256",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        verify_package(package, staging)
        with package.open("rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        checksum = package.with_suffix(".msix.sha256")
        checksum.write_text(f"{digest}  {package.name}\n", encoding="ascii")
        for path in (package, checksum):
            path.replace(output / path.name)
            print(f"Created {output / path.name}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, BadZipFile, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"MSIX build failed: {exc}") from exc
