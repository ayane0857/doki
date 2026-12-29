"""Main window history table and supplementary dialogs."""

from __future__ import annotations

import csv
import json
import sys
from io import StringIO
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from PySide6.QtCore import QIODevice, QSaveFile, QStandardPaths, Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from doki.gui.helpers import (
    Result,
    outer_volume,
    spreadsheet_cell,
)
from doki.gui.window.export import choose_export_path

if TYPE_CHECKING:
    from doki.gui.window.main import MainWindow


PRIVACY_POLICY_URL = "https://doki.ayane0857.net/privacy/"

HISTORY_HEADERS = (
    "画像ファイル",
    "器高",
    "口径",
    "最大径",
    "内腔容量",
    "器壁体積",
    "全外形体積",
    "パップス検算",
    "パップス差 (%)",
    "寸法単位",
    "体積単位",
)


def _history_path() -> Path:
    directory = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
    if not directory:
        raise OSError("履歴の保存フォルダーを取得できません。")
    return Path(directory) / "history.json"


def _write_file(path: Path, data: bytes) -> None:
    output = QSaveFile(str(path))
    if not output.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(output.errorString())
    if output.write(data) != len(data):
        error = output.errorString()
        output.cancelWriting()
        raise OSError(error)
    if not output.commit():
        raise OSError(output.errorString())


def _load_history(self: MainWindow) -> None:
    try:
        data = json.loads(_history_path().read_text(encoding="utf-8"))
        if not isinstance(data, list) or not all(
            isinstance(row, dict)
            and row.keys() == set(HISTORY_HEADERS)
            and all(isinstance(value, str) for value in row.values())
            for row in data
        ):
            raise ValueError("保存形式が正しくありません。")
        self.history = data
    except FileNotFoundError:
        pass
    except (OSError, ValueError, RecursionError) as exc:
        self.log.appendPlainText(f"測定履歴を読み込めないため、空の履歴で開始します。{exc}")


def _save_history(self: MainWindow) -> None:
    try:
        path = _history_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        _write_file(path, json.dumps(self.history, ensure_ascii=False).encode("utf-8"))
    except (OSError, ValueError) as exc:
        self.log.appendPlainText(f"測定履歴を保存できませんでした。{exc}")


class HistoryTable(QTableWidget):
    """Spreadsheet-like history grid with copy and cell-clearing support."""

    copied = Signal(str)
    saved = Signal(str)
    changed = Signal()
    undo_available = Signal(bool)

    def __init__(
        self, records: list[dict[str, str]], parent: QWidget | None = None
    ) -> None:
        super().__init__(0, len(HISTORY_HEADERS), parent)
        self._records = records
        self._undo: list[list[tuple[int, int, str]]] = []
        self.setHorizontalHeaderLabels(list(HISTORY_HEADERS))
        self.append_new_records()
        self.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectItems)
        self.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
        self.setShowGrid(True)
        self.setCornerButtonEnabled(True)  # top-left corner = select all
        self.verticalHeader().setDefaultSectionSize(24)
        self.resizeColumnsToContents()
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_menu)
        if records:
            self.setCurrentCell(0, 0)

    def append_new_records(self) -> None:
        """Include analyses completed while the modal history window is open."""
        first = self.rowCount()
        self.setRowCount(len(self._records))
        for row in range(first, len(self._records)):
            for col, header in enumerate(HISTORY_HEADERS):
                item = QTableWidgetItem(self._records[row].get(header, ""))
                if col:
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )
                self.setItem(row, col, item)

    def _cell(self, row: int, col: int) -> str:
        item = self.item(row, col)
        return spreadsheet_cell(item.text() if item else "", protect_formula=col == 0)

    def selection_tsv(self, with_header: bool = False) -> str:
        """Return the selected cells as TSV; the bounding box is used like Excel."""
        indexes = self.selectedIndexes()
        if not indexes:
            return ""
        selected = {(index.row(), index.column()) for index in indexes}
        rows = range(min(r for r, _ in selected), max(r for r, _ in selected) + 1)
        cols = range(min(c for _, c in selected), max(c for _, c in selected) + 1)
        lines: list[str] = []
        if with_header:
            lines.append("\t".join(HISTORY_HEADERS[c] for c in cols))
        for row in rows:
            cells = [self._cell(row, col) if (row, col) in selected else "" for col in cols]
            lines.append("\t".join(cells))
        return "\n".join(lines)

    def write_csv(self, path: Path) -> None:
        """Atomically save all displayed rows, including cleared cells, for Excel."""
        if path.suffix.lower() != ".csv" or path.resolve().suffix.lower() != ".csv":
            raise ValueError("保存先のファイル名は .csv で終わるようにしてください。")
        buffer = StringIO(newline="")
        writer = csv.writer(buffer)
        writer.writerow(HISTORY_HEADERS)
        for row in range(self.rowCount()):
            writer.writerow(self._cell(row, col) for col in range(self.columnCount()))
        _write_file(path, buffer.getvalue().encode("utf-8-sig"))

    def save_csv(self) -> None:
        documents = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        path = choose_export_path(self, "測定履歴を保存", Path(documents) / "測定履歴.csv")
        if path is None:
            return
        try:
            self.write_csv(path)
        except (OSError, ValueError, csv.Error) as exc:
            QMessageBox.warning(self, "CSV の保存エラー", f"測定履歴を保存できませんでした。\n{path}\n{exc}")
            return
        self.saved.emit(f"測定履歴を全{self.rowCount():,}件保存しました（{path.name}）。")

    def copy_selection(self, with_header: bool = False) -> None:
        text = self.selection_tsv(with_header)
        if not text:
            return
        QApplication.clipboard().setText(text)
        row_count = text.count("\n") + 1 - (1 if with_header else 0)
        self.copied.emit(
            f"{row_count}行をコピーしました。Excelにそのまま貼り付けできます。"
        )

    def _set_cell(self, row: int, col: int, value: str) -> None:
        item = self.item(row, col)
        if item is not None:
            item.setText(value)
        self._records[row][HISTORY_HEADERS[col]] = value

    def undo_clear(self) -> None:
        if not self._undo:
            return
        for row, col, value in self._undo.pop():
            self._set_cell(row, col, value)
        self.undo_available.emit(bool(self._undo))
        self.changed.emit()

    def keyPressEvent(self, event: Any) -> None:
        if event.matches(QKeySequence.StandardKey.Copy):
            self.copy_selection()
            event.accept()
            return
        if event.matches(QKeySequence.StandardKey.Undo):
            self.undo_clear()
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            cells = [
                (item.row(), item.column(), item.text())
                for item in self.selectedItems() if item.text()
            ]
            if cells:
                self._undo.append(cells)
                for row, col, _ in cells:
                    self._set_cell(row, col, "")
                self.undo_available.emit(True)
                self.changed.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def _show_menu(self, position: Any) -> None:
        menu = QMenu(self)
        copy = menu.addAction("コピー (Ctrl+C)")
        copy_header = menu.addAction("見出し付きでコピー")
        menu.addSeparator()
        select_all = menu.addAction("すべて選択 (Ctrl+A)")
        has_selection = bool(self.selectedIndexes())
        copy.setEnabled(has_selection)
        copy_header.setEnabled(has_selection)
        chosen = menu.exec(self.viewport().mapToGlobal(position))
        if chosen is copy:
            self.copy_selection()
        elif chosen is copy_header:
            self.copy_selection(with_header=True)
        elif chosen is select_all:
            self.selectAll()


def _history_row(self: MainWindow, result: Result, path: Path) -> dict[str, str]:
    is_mm = result["mm_per_px"] is not None
    capacity = (
        cast(float, result.get("capacity_ml")) if is_mm else result["capacity"]
    )
    wall = (
        cast(float, result.get("wall_volume_ml"))
        if is_mm
        else result["wall_volume"]
    )
    pappus = (
        cast(float, result.get("pappus_wall_volume_ml"))
        if is_mm
        else result["pappus_wall_volume"]
    )
    return {
        "\u753b\u50cf\u30d5\u30a1\u30a4\u30eb": path.name,
        "\u5668\u9ad8": f"{result['vessel_height']:.2f}",
        "\u53e3\u5f84": f"{result['mouth_diameter']:.2f}",
        "\u6700\u5927\u5f84": f"{result['maximum_diameter']:.2f}",
        "\u5185\u8154\u5bb9\u91cf": f"{capacity:.2f}",
        "\u5668\u58c1\u4f53\u7a4d": f"{wall:.2f}",
        "全外形体積": f"{outer_volume(result, scaled=is_mm):.2f}",
        "\u30d1\u30c3\u30d7\u30b9\u691c\u7b97": f"{pappus:.2f}",
        "\u30d1\u30c3\u30d7\u30b9\u5dee (%)": f"{result['pappus_difference_percent']:.2f}",
        "\u5bf8\u6cd5\u5358\u4f4d": str(result["units"]["length"]),
        "\u4f53\u7a4d\u5358\u4f4d": (
            "mL" if is_mm else str(result["units"]["volume"])
        ),
    }


def show_history(self: MainWindow) -> None:
    dialog = QDialog(self)
    dialog.setWindowTitle("測定履歴一覧")
    screen = self.screen().availableGeometry()
    dialog.resize(min(1200, screen.width() - 32), min(420, screen.height() - 64))
    layout = QVBoxLayout(dialog)
    hint = QLabel(
        "セルをドラッグ・Shift/Ctrl+クリックで選択し、Ctrl+C でコピーできます。"
        "Delete/Backspace で選択セルを消去し、Ctrl+Z で元に戻せます。"
        "列見出し・行番号のクリックで列・行ごと選択、右クリックで見出し付きコピー。"
    )
    if not self.history:
        hint.setText("「計算する」を押すと、ここに測定結果が追加されます。")
    hint.setObjectName("caption")
    hint.setTextFormat(Qt.TextFormat.PlainText)
    hint.setWordWrap(True)
    layout.addWidget(hint)
    table = HistoryTable(self.history)
    table.copied.connect(hint.setText)
    table.saved.connect(hint.setText)
    table.changed.connect(self._save_history)
    layout.addWidget(table, 1)
    footer = QHBoxLayout()
    count = QLabel(f"全{table.rowCount():,}件" if self.history else "まだ測定していません。")
    footer.addWidget(count)
    footer.addStretch(1)
    undo = QPushButton("消去を元に戻す (Ctrl+Z)")
    undo.setEnabled(False)
    undo.clicked.connect(table.undo_clear)
    table.undo_available.connect(undo.setEnabled)
    footer.addWidget(undo)
    save = QPushButton("CSV に保存…")
    save.setToolTip("選択範囲にかかわらず、見出しとすべての測定結果を保存します。")
    save.setEnabled(bool(self.history))
    save.clicked.connect(table.save_csv)
    footer.addWidget(save)
    close = QPushButton("閉じる")
    close.setDefault(True)
    close.setMinimumWidth(96)
    close.clicked.connect(dialog.accept)
    footer.addWidget(close)
    layout.addLayout(footer)
    def include_measurement() -> None:
        table.append_new_records()
        count.setText(f"全{table.rowCount():,}件")
        hint.setText("新しい測定結果を追加しました。CSV にはすべての行が含まれます。")
        save.setEnabled(True)

    self.history_appended.connect(include_measurement)
    try:
        dialog.exec()
    finally:
        self.history_appended.disconnect(include_measurement)
        dialog.deleteLater()


def show_license(self: MainWindow) -> None:
    meipass = getattr(sys, "_MEIPASS", None)
    candidates = [Path(meipass) / "THIRD_PARTY_LICENSES.txt"] if meipass else []
    candidates.append(Path(__file__).resolve().parents[4] / "THIRD_PARTY_LICENSES.txt")
    path = next((item for item in candidates if item.is_file()), None)
    dialog = QDialog(self)
    dialog.setWindowTitle("各種表記")
    dialog.resize(760, 640)
    dialog.setMinimumSize(560, 440)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(12)

    header = QHBoxLayout()
    header.setSpacing(10)
    icon = self.windowIcon()
    if icon.isNull():
        app = QApplication.instance()
        if isinstance(app, QApplication):
            icon = app.windowIcon()
    if not icon.isNull():
        icon_label = QLabel()
        icon_label.setPixmap(icon.pixmap(36, 36))
        icon_label.setFixedSize(36, 36)
        header.addWidget(icon_label, 0, Qt.AlignmentFlag.AlignVCenter)
    title_col = QVBoxLayout()
    title_col.setSpacing(1)
    title_row = QHBoxLayout()
    title_row.setSpacing(8)
    title = QLabel("DOSSOK")
    title.setObjectName("noticesTitle")
    version_text = f"v{self.build_version}" if self.build_version != "dev" else "開発版"
    badge = QLabel(version_text)
    badge.setObjectName("noticesBadge")
    title_row.addWidget(title)
    title_row.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)
    title_row.addStretch(1)
    subtitle = QLabel("土器体積・容量推定")
    subtitle.setObjectName("caption")
    title_col.addLayout(title_row)
    title_col.addWidget(subtitle)
    header.addLayout(title_col, 1)
    layout.addLayout(header)

    privacy_box = QGroupBox("プライバシーポリシー")
    privacy_layout = QHBoxLayout(privacy_box)
    privacy_layout.setContentsMargins(12, 10, 12, 10)
    privacy_layout.setSpacing(12)
    privacy_info = QVBoxLayout()
    privacy_info.setSpacing(3)
    privacy_desc = QLabel("データの取り扱いについては、Web ページで確認できます。")
    privacy_desc.setObjectName("caption")
    privacy_desc.setWordWrap(True)
    privacy_url = QLabel(PRIVACY_POLICY_URL)
    privacy_url.setObjectName("noticesUrl")
    privacy_url.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    privacy_info.addWidget(privacy_desc)
    privacy_info.addWidget(privacy_url)
    privacy_layout.addLayout(privacy_info, 1)
    privacy = QLabel(f'<a href="{PRIVACY_POLICY_URL}">プライバシーポリシーを開く ↗</a>')
    privacy.setObjectName("noticesLink")
    privacy.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
    privacy.setOpenExternalLinks(True)
    privacy.setCursor(Qt.CursorShape.PointingHandCursor)
    privacy.setToolTip(PRIVACY_POLICY_URL)
    privacy_layout.addWidget(privacy, 0, Qt.AlignmentFlag.AlignVCenter)
    layout.addWidget(privacy_box)

    license_box = QGroupBox("第三者ソフトウェアのライセンス")
    license_layout = QVBoxLayout(license_box)
    license_layout.setContentsMargins(12, 10, 12, 10)
    license_layout.setSpacing(8)
    license_caption = QLabel("同梱されている主な第三者ライブラリーおよびライセンス情報（THIRD_PARTY_LICENSES.txt）")
    license_caption.setObjectName("caption")
    license_caption.setWordWrap(True)
    license_layout.addWidget(license_caption)
    text = QTextBrowser()
    text.setObjectName("licenseText")
    text.setLineWrapMode(QTextBrowser.LineWrapMode.WidgetWidth)
    text.document().setDocumentMargin(10)
    if path is None:
        text.setPlainText("THIRD_PARTY_LICENSES.txt が見つかりません。")
    else:
        try:
            text.setPlainText(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError):
            text.setPlainText("THIRD_PARTY_LICENSES.txt を読み込めませんでした。")
    license_layout.addWidget(text, 1)
    layout.addWidget(license_box, 1)

    footer = QHBoxLayout()
    footer.addStretch(1)
    close = QPushButton("閉じる")
    close.setMinimumWidth(96)
    close.setDefault(True)
    close.clicked.connect(dialog.accept)
    footer.addWidget(close)
    layout.addLayout(footer)
    dialog.exec()
    dialog.deleteLater()
