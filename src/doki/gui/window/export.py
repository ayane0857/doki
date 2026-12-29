"""Shared save dialog for exporting results from the desktop window."""

import json
from pathlib import Path

from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox, QWidget

from doki.analysis.visualization import DEBUG_FILENAMES


def confirm_overwrite(parent: QWidget, target: Path, image: Path, *, debug: bool = False) -> bool:
    """Ask before automatic writes when existing files may belong to another image."""
    if debug:
        # Debug PNGs contain no reliable source path, including legacy output.
        if not any((target / name).exists() for name in DEBUG_FILENAMES):
            return True
        kind = "デバッグ画像"
    else:
        if not target.exists():
            return True
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
            source = data.get("input") if isinstance(data, dict) else None
            if isinstance(source, str) and Path(source).is_absolute():
                if Path(source).resolve() == image.resolve():
                    return True
        except (OSError, ValueError, RecursionError):
            pass
        kind = "JSON"
    answer = QMessageBox.question(
        parent,
        "上書きの確認",
        f"別の画像の結果が含まれている可能性があります。\n"
        f"{image.name} の結果で既存の{kind}を上書きしますか？\n{target}",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    )
    return answer == QMessageBox.StandardButton.Yes


def choose_export_path(parent: QWidget, title: str, suggested: Path) -> Path | None:
    """Let Qt add the default extension before asking about existing files."""
    extension = suggested.suffix[1:].lower()
    dialog = QFileDialog(
        parent, title, str(suggested.parent), f"{extension.upper()} ファイル (*.{extension})"
    )
    dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
    dialog.setDefaultSuffix(extension)
    dialog.selectFile(suggested.name)
    try:
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        return Path(dialog.selectedFiles()[0])
    finally:
        dialog.deleteLater()
