"""Excel export and interaction tests for the measurement history."""

from __future__ import annotations

import codecs
import csv
from io import StringIO
from pathlib import Path

import pytest
from PySide6.QtCore import QSaveFile, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QFileDialog, QLabel, QMessageBox, QPushButton

from doki.gui.window.history import HISTORY_HEADERS, HistoryTable
from doki.gui.window.main import MainWindow


@pytest.fixture
def table(qt_app):
    records = [
        {
            "画像ファイル": '=土器,"甲".png',
            "器高": "45.25",
            "内腔容量": "123.45",
            "寸法単位": "mm",
            "体積単位": "mL",
        },
        {
            "画像ファイル": "乙.png",
            "器高": "120.00",
            "内腔容量": "987.65",
            "寸法単位": "px",
            "体積単位": "px3",
        },
    ]
    widget = HistoryTable(records)
    yield widget
    widget.deleteLater()


def test_history_csv_saves_all_rows_with_units_and_preserves_cleared_cells(tmp_path, table):
    table.setCurrentCell(0, 1)
    QTest.keyClick(table, Qt.Key.Key_Delete)
    table.setCurrentCell(1, 1)
    before = table.selection_tsv(with_header=True)
    assert before == "器高\n120.00"
    destination = tmp_path / "測定履歴.CSV"
    table.write_csv(destination)

    content = destination.read_bytes()
    assert content.startswith(codecs.BOM_UTF8)
    reader = csv.DictReader(StringIO(content.decode("utf-8-sig")))
    assert reader.fieldnames == list(HISTORY_HEADERS)
    first, second = list(reader)
    assert first["画像ファイル"] == "'=土器,\"甲\".png"
    assert first["器高"] == ""
    assert (first["内腔容量"], first["寸法単位"], first["体積単位"]) == ("123.45", "mm", "mL")
    assert second["画像ファイル"] == "乙.png"
    assert (second["内腔容量"], second["寸法単位"], second["体積単位"]) == ("987.65", "px", "px3")
    assert table.selection_tsv(with_header=True) == before


def test_history_undo_restores_whole_selection_and_records(table):
    table.selectAll()
    before = table.selection_tsv()
    QTest.keyClick(table, Qt.Key.Key_Backspace)
    assert table._records[0]["器高"] == ""
    QTest.keyClick(table, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    QTest.keyRelease(table, Qt.Key.Key_Control)
    assert table.selection_tsv() == before
    assert table._records[0]["器高"] == "45.25"
    assert table._records[1]["内腔容量"] == "987.65"


def test_history_survives_restart_clear_and_undo(qt_app, monkeypatch):
    from doki.cli import analyze_detailed
    from doki.gui.workers import AnalysisFinished

    image = Path(__file__).parent / "fixtures/pottery_image.png"
    window = MainWindow(image)
    output = analyze_detailed(window._analysis_params())
    window._analysis_finished(AnalysisFinished(window.analysis_generation, output))
    saved = window.history[0].copy()
    window.close()
    window.deleteLater()

    def inspect(dialog):
        table = dialog.findChild(HistoryTable)
        table.setCurrentCell(0, 1)
        QTest.keyClick(table, Qt.Key.Key_Delete)
        assert read_history()[0]["器高"] == ""
        QTest.keyClick(table, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        QTest.keyRelease(table, Qt.Key.Key_Control)
        assert read_history() == [saved]

    def read_history():
        reopened = MainWindow(None)
        reopened.deleteLater()
        return reopened.history

    monkeypatch.setattr(QDialog, "exec", inspect)
    restored = MainWindow(None)
    try:
        assert restored.history == [saved]
        restored.show_history()
    finally:
        restored.deleteLater()


@pytest.mark.parametrize("data", [b"{", b"null", b'[{"bad":3}]', b"\xff"])
def test_corrupt_history_does_not_prevent_startup(qt_app, isolate_measurement_history, data):
    path = isolate_measurement_history
    path.write_bytes(data)
    window = MainWindow(None)
    try:
        assert window.history == []
        assert "履歴" in window.log.toPlainText()
        assert path.read_bytes() == data
    finally:
        window.deleteLater()


@pytest.mark.parametrize("prefix", ["=", "+", "-", "@", "  =", "\t+"])
def test_history_formula_protection_matches_tsv(tmp_path, table, prefix):
    table.item(0, 0).setText(prefix + "2+2.png")
    table.setCurrentCell(0, 0)
    name = table.selection_tsv()
    assert name == "'" + prefix.replace("\t", " ") + "2+2.png"
    path = tmp_path / "測定.csv"
    table.write_csv(path)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        assert next(csv.DictReader(stream))["画像ファイル"] == name


def test_history_save_rejects_an_image_path(tmp_path, table):
    image = tmp_path / "土器.png"
    image.write_bytes(b"original")
    with pytest.raises(ValueError, match="csv"):
        table.write_csv(image)
    assert image.read_bytes() == b"original"


def test_history_save_failure_warns_and_preserves_previous_file(tmp_path, table, monkeypatch):
    destination = tmp_path / "測定.csv"
    destination.write_bytes(b"previous result")
    messages = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: messages.append(args[-1]))
    monkeypatch.setattr(QFileDialog, "exec", lambda _: QDialog.DialogCode.Accepted)
    monkeypatch.setattr(QFileDialog, "selectedFiles", lambda _: [str(destination)])
    write = QSaveFile.write
    monkeypatch.setattr(QSaveFile, "write", lambda self, data: write(self, data[:10]))
    table.save_csv()
    assert destination.read_bytes() == b"previous result"
    assert list(tmp_path.iterdir()) == [destination]
    assert len(messages) == 1 and str(destination) in messages[0]


@pytest.mark.parametrize("empty", [True, False])
def test_history_dialog_offers_all_row_export_when_populated(
    qt_app, tmp_path, monkeypatch, empty
):
    window = MainWindow(None)
    if not empty:
        window.history = [{"画像ファイル": "土器.png"}, {"画像ファイル": "土器2.png"}]
    destination = tmp_path / "測定履歴.csv"
    file_dialogs = []

    def choose_file(dialog):
        file_dialogs.append((dialog.defaultSuffix(), dialog.nameFilters(), dialog.acceptMode()))
        return QDialog.DialogCode.Rejected if len(file_dialogs) == 1 else QDialog.DialogCode.Accepted

    def inspect_history(dialog):
        dialog.show()
        qt_app.processEvents()
        assert dialog.width() <= window.screen().availableGeometry().width()
        buttons = {button.text(): button for button in dialog.findChildren(QPushButton)}
        labels = [label.text() for label in dialog.findChildren(QLabel)]
        save = buttons["CSV に保存…"]
        assert save.isEnabled() == (not empty)
        assert ("まだ測定していません。" if empty else "全2件") in labels
        save.click()
        assert not destination.exists()
        if not empty:
            save.click()
            assert destination.is_file()
            assert any("全2件保存" in label.text() for label in dialog.findChildren(QLabel))
        buttons["閉じる"].click()
        assert not dialog.isVisible()

    monkeypatch.setattr(QDialog, "exec", inspect_history)
    monkeypatch.setattr(QFileDialog, "exec", choose_file)
    monkeypatch.setattr(QFileDialog, "selectedFiles", lambda _: [str(destination)])
    try:
        window.show_history()
        assert file_dialogs == [
            ("csv", ["CSV ファイル (*.csv)"], QFileDialog.AcceptMode.AcceptSave)
        ] * (0 if empty else 2)
    finally:
        window.close()
        window.deleteLater()


def test_measurement_finishing_with_history_open_is_included_in_csv(
    qt_app, tmp_path, monkeypatch
):
    from doki.cli import analyze_detailed
    from doki.gui.workers import AnalysisFinished

    image = Path(__file__).parent / "fixtures/pottery_image.png"
    window = MainWindow(image)
    output = analyze_detailed(window._analysis_params())
    destination = tmp_path / "履歴.csv"

    def finish_calculation(dialog):
        table = dialog.findChild(HistoryTable)
        buttons = {button.text(): button for button in dialog.findChildren(QPushButton)}
        save = buttons["CSV に保存…"]
        assert table.rowCount() == 0 and not save.isEnabled()
        window._analysis_finished(AnalysisFinished(window.analysis_generation, output))
        assert table.rowCount() == 1 and save.isEnabled()
        assert any(label.text() == "全1件" for label in dialog.findChildren(QLabel))
        save.click()

    monkeypatch.setattr(QDialog, "exec", finish_calculation)
    monkeypatch.setattr(QFileDialog, "exec", lambda _: QDialog.DialogCode.Accepted)
    monkeypatch.setattr(QFileDialog, "selectedFiles", lambda _: [str(destination)])
    try:
        window.show_history()
        with destination.open(encoding="utf-8-sig", newline="") as stream:
            assert list(csv.DictReader(stream)) == window.history
    finally:
        window.close()
        window.deleteLater()
