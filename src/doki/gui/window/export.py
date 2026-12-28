"""Shared save dialog for exporting results from the desktop window."""

from pathlib import Path

from PySide6.QtWidgets import QDialog, QFileDialog, QWidget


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
