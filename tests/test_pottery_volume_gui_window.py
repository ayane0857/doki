"""Stale-result handling for the desktop window."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QStyle,
    QStyleOptionGroupBox,
    QTableWidgetSelectionRange,
    QWidget,
)

from doki.gui.window.main import HistoryTable, MainWindow
from doki.gui.workers import AnalysisFinished, WorkerFailed


def test_window_starts_with_inputs_and_no_instruction_banner(qt_widget):
    from PySide6.QtWidgets import QSplitter

    window = MainWindow(None)
    qt_widget(window)
    window.show()
    QApplication.processEvents()
    first = window.centralWidget().layout().itemAt(0).widget()
    assert isinstance(first, QSplitter)
    assert not window.image_edit.placeholderText()
    assert not window.log.toPlainText()
    assert window.acceptDrops()


@pytest.mark.parametrize("key", [Qt.Key.Key_Return, Qt.Key.Key_Enter])
def test_enter_from_inputs_triggers_one_calculation_when_enabled(qt_widget, monkeypatch, key):
    clicks = []
    monkeypatch.setattr(MainWindow, "calculate", lambda self: clicks.append(self.image_edit.text()))
    window = MainWindow("sample.png")
    qt_widget(window)
    window.show()
    QApplication.processEvents()
    window.image_edit.setFocus()
    QTest.keyClick(window.image_edit, key)
    assert clicks == ["sample.png"]
    QTest.keyClick(window.image_edit, key, Qt.KeyboardModifier.ControlModifier)
    window.calculate_button.setEnabled(False)
    QTest.keyClick(window.image_edit, key)
    assert clicks == ["sample.png"]
    window.calculate_button.setEnabled(True)
    QTest.keyClick(window.calculate_button, key)
    assert clicks == ["sample.png", "sample.png"]


def test_clicks_while_analysis_and_scale_threads_finish(qt_widget, monkeypatch, tmp_path):
    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtWidgets import QMessageBox

    from doki.gui import workers

    image = Path(__file__).parent / "fixtures/pottery_image.png"
    scale = tmp_path / "目盛り 1.png"
    scale.write_bytes(image.read_bytes())
    monkeypatch.setattr(workers, "analyze_scale_candidates", lambda _image: ([], []))
    monkeypatch.setattr(
        workers, "classify_pottery_and_scale_with_candidates", lambda *_: (image, scale, [], [])
    )
    messages = []
    for name in ("critical", "warning", "information"):
        monkeypatch.setattr(QMessageBox, name, lambda *args: messages.append(args[-1]))
    window = MainWindow(image)
    qt_widget(window)
    window.preview_checkbox.setChecked(False)
    window.show()

    def wait_for_cleanup(attribute):
        loop = QEventLoop()
        clicks = QTimer(loop)
        timeout = QTimer(loop)
        timeout.setSingleShot(True)

        def exercise():
            QTest.mouseClick(window.image_edit, Qt.MouseButton.LeftButton)
            if getattr(window, attribute) is None:
                loop.quit()

        clicks.timeout.connect(exercise)
        timeout.timeout.connect(loop.quit)
        clicks.start(10)
        timeout.start(30000)
        loop.exec()
        clicks.stop()
        timeout.stop()
        assert getattr(window, attribute) is None
        assert not messages

    window._start_pair_worker((image, scale))
    wait_for_cleanup("pair_thread")
    assert window.scale_image_edit.text() == str(scale)
    for _ in range(3):
        window.auto_scale()
        wait_for_cleanup("scale_thread")
        assert window.auto_scale_button.isEnabled()
    window.scale_mode.setCurrentIndex(1)
    window.direct_edit.setText("0.5")
    for expected in (1, 2):
        QTest.mouseClick(window.calculate_button, Qt.MouseButton.LeftButton)
        wait_for_cleanup("worker_thread")
        assert window.calculate_button.isEnabled()
        assert len(window.history) == expected


@pytest.mark.parametrize("accept", [False, True])
def test_unscaled_calculation_requires_explicit_choice(qt_widget, monkeypatch, accept):
    from PySide6.QtWidgets import QMessageBox

    from doki.gui.workers import AnalysisWorker

    window = MainWindow(Path(__file__).parent / "fixtures/pottery_image.png")
    qt_widget(window)
    starts = []
    prompts = []

    def respond(dialog):
        prompts.append(dialog.text())
        assert dialog.defaultButton().text() != "pxのまま計算"
        button = next(b for b in dialog.buttons() if b.text() == "pxのまま計算")
        (button if accept else dialog.defaultButton()).click()

    monkeypatch.setattr(QMessageBox, "exec", respond)
    monkeypatch.setattr(AnalysisWorker, "start", lambda self: starts.append(self.params))
    window.calculate()
    assert len(prompts) == 1 and "スケール" in prompts[0]
    assert len(starts) == int(accept)
    if not accept:
        assert window.calculate_button.isEnabled()
        window.direct_edit.setText("0.5")
        window.scale_mode.setCurrentIndex(1)
        window.calculate()
        assert len(prompts) == len(starts) == 1


def test_packaged_gui_exports_user_files_and_accepts_drops(tmp_path, qt_widget, monkeypatch):
    from types import SimpleNamespace

    from PySide6.QtCore import QMimeData, QUrl
    from PySide6.QtWidgets import QFileDialog

    from doki import windows_package
    from doki.gui.workers import AnalysisWorker

    monkeypatch.setattr(windows_package, "has_package_identity", lambda: True)
    install = tmp_path / "install"
    install.mkdir()
    monkeypatch.chdir(install)
    image = tmp_path / "日本語 資料" / "土器 1.png"
    image.parent.mkdir()
    image.write_bytes((Path(__file__).parent / "fixtures/pottery_image.png").read_bytes())
    window = MainWindow(None)
    qt_widget(window)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(image), ""))
    window.browse_image()
    assert Path(window.debug_edit.text()) == image.parent / "debug_out" / image.name
    assert window._analysis_params().debug_dir is None
    window.debug_enabled.setChecked(True)
    window.image_edit.clear()
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(image))])
    window.dropEvent(SimpleNamespace(mimeData=lambda: mime))
    assert Path(window.image_edit.text()) == image
    destination = image.parent / "計算 結果.json"
    window.json_edit.setText(str(destination))
    worker = AnalysisWorker(window._analysis_params(), window.analysis_generation)
    worker.succeeded.connect(window._analysis_finished)
    worker.run()
    assert destination.is_file()
    assert (image.parent / "debug_out" / image.name / "profiles.png").is_file()
    copied = []
    monkeypatch.setattr(QApplication, "clipboard", lambda: SimpleNamespace(setText=copied.append))
    window._copy_text_summary()
    assert len(copied) == 1
    assert copied[0].splitlines() == [
        f"画像ファイル: {image.name}",
        f"内腔容量: {window.capacity_label.text()}",
        f"器壁体積: {window.wall_label.text()}",
        *window.details_label.text().splitlines(),
    ]
    assert not list(install.iterdir())


@pytest.mark.parametrize("action", ["preview", "measure_scale"])
def test_empty_image_shows_local_read_error(tmp_path, qt_widget, monkeypatch, action):
    from PySide6.QtWidgets import QMessageBox

    path = tmp_path / "empty.png"
    path.touch()
    window = MainWindow(path)
    qt_widget(window)
    messages = []
    for method in ("critical", "warning"):
        monkeypatch.setattr(QMessageBox, method, lambda *args: messages.append(args[-1]))
    if action == "preview":
        window.preview(window.image_edit, "土器画像")
    else:
        window.measure_scale()
    assert messages == [f"画像ファイルが空です: {path}"]


def test_license_dialog_finds_repository_file(qt_widget, monkeypatch):
    from PySide6.QtWidgets import QDialog, QMessageBox, QTextBrowser

    window = MainWindow(None)
    qt_widget(window)
    shown = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: pytest.fail(str(args)))
    monkeypatch.setattr(
        QDialog, "exec", lambda dialog: shown.append(dialog.findChild(QTextBrowser).toPlainText())
    )
    window.show_license()
    license_text = (Path(__file__).parents[1] / "THIRD_PARTY_LICENSES.txt").read_text(
        encoding="utf-8"
    )
    assert shown == [license_text]


@pytest.mark.parametrize("missing_license", [False, True])
def test_notices_open_privacy_policy(qt_widget, monkeypatch, tmp_path, missing_license):
    from PySide6.QtCore import QObject, QUrl, Slot
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import QDialog, QLabel, QPushButton

    from doki.gui.window import history

    if missing_license:
        monkeypatch.setattr(history, "__file__", str(tmp_path / "src/doki/gui/window/history.py"))
    window = MainWindow(None)
    qt_widget(window)
    monkeypatch.setattr(QDialog, "exec", lambda dialog: dialog.show())
    button = next(b for b in window.findChildren(QPushButton) if b.text() == "各種表記")
    button.click()
    dialog = window.findChild(QDialog)
    assert dialog.windowTitle() == "各種表記"
    link = next(label for label in dialog.findChildren(QLabel) if "プライバシーポリシー" in label.text())
    opened = []

    class Browser(QObject):
        @Slot(QUrl)
        def open_url(self, url):
            opened.append(url.toString())

    browser = Browser()
    QDesktopServices.setUrlHandler("https", browser, "open_url")
    try:
        QTest.mouseClick(link, Qt.MouseButton.LeftButton)
    finally:
        QDesktopServices.unsetUrlHandler("https")
    assert opened == ["https://doki.ayane0857.net/privacy/"]


def test_switching_themes_updates_native_and_styled_controls(qt_widget, qt_app):
    from types import SimpleNamespace

    from PySide6.QtGui import QPalette

    from doki.gui.style import DARK_COLORS, LIGHT_COLORS

    previous = qt_app.property("pottery_theme_mode"), qt_app.palette(), qt_app.styleSheet()
    window = MainWindow(None)
    qt_widget(window)
    saved = {}
    window._settings = SimpleNamespace(setValue=saved.__setitem__)
    try:
        for theme, colors in (("dark", DARK_COLORS), ("light", LIGHT_COLORS)):
            window.theme_actions[theme].trigger()
            assert qt_app.property("pottery_theme_mode") == saved["theme_mode"] == theme
            assert qt_app.palette().color(QPalette.ColorRole.Base).name() == colors["surface"]
            assert qt_app.palette().color(QPalette.ColorRole.Link).name() == colors["accent"]
            assert qt_app.palette().color(QPalette.ColorRole.Accent).name() == colors["checkbox"]
            assert colors["bg"] in qt_app.styleSheet()
    finally:
        qt_app.setProperty("pottery_theme_mode", previous[0])
        qt_app.setPalette(previous[1])
        qt_app.setStyleSheet(previous[2])


def test_advanced_settings_group_expands_and_collapses(qt_widget):
    from PySide6.QtWidgets import QGroupBox

    window = MainWindow(None)
    qt_widget(window)
    window.show()
    QApplication.processEvents()
    advanced = next(
        group
        for group in window.findChildren(QGroupBox)
        if group.title() == "詳細設定"
    )
    body = advanced.findChild(QWidget)
    option = QStyleOptionGroupBox()
    option.initFrom(advanced)
    option.text = advanced.title()
    option.subControls = (
        QStyle.SubControl.SC_GroupBoxCheckBox | QStyle.SubControl.SC_GroupBoxLabel
    )
    indicator = advanced.style().subControlRect(
        QStyle.ComplexControl.CC_GroupBox,
        option,
        QStyle.SubControl.SC_GroupBoxCheckBox,
        advanced,
    )

    assert not advanced.isChecked()
    assert body is not None and body.isHidden()
    QTest.mouseClick(
        advanced,
        Qt.MouseButton.LeftButton,
        pos=indicator.center(),
    )
    QApplication.processEvents()
    assert advanced.isChecked()
    assert body is not None and not body.isHidden()

    QTest.mouseClick(
        advanced,
        Qt.MouseButton.LeftButton,
        pos=indicator.center(),
    )
    QApplication.processEvents()
    assert not advanced.isChecked()
    assert body.isHidden()


@pytest.fixture
def qt_widget(qt_app: QApplication) -> Iterator[Callable[[QWidget], None]]:
    widgets: list[QWidget] = []
    yield widgets.append

    for widget in reversed(widgets):
        widget.close()
        widget.deleteLater()
        # processEvents() alone does not deliver DeferredDelete without an event loop.
        QCoreApplication.sendPostedEvents(widget, QEvent.Type.DeferredDelete)
    qt_app.processEvents()


@pytest.mark.parametrize("name", ["drawing.png", "scale.png"])
def test_gui_rejects_json_overwriting_either_image(tmp_path, name, qt_widget):
    window = MainWindow(tmp_path / "drawing.png")
    qt_widget(window)
    window.scale_image_edit.setText(str(tmp_path / "scale.png"))
    window.json_edit.setText(str(tmp_path / name))
    with pytest.raises(ValueError, match="重複"):
        window._analysis_params()


def test_json_save_error_keeps_previous_file_and_current_measurement(
    tmp_path, qt_widget, monkeypatch
):
    from PySide6.QtWidgets import QMessageBox

    from doki.cli import analyze_detailed

    window = MainWindow(Path(__file__).parent / "fixtures/pottery_image.png")
    qt_widget(window)
    destination = tmp_path / "測定.json"
    destination.write_bytes(b"previous")
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Yes)
    window.json_edit.setText(str(destination))
    output = analyze_detailed(window._analysis_params())
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warnings.append(args[-1]))

    def refuse_replace(_source, target):
        assert target == destination
        raise PermissionError("locked")

    monkeypatch.setattr(Path, "replace", refuse_replace)
    window._analysis_finished(AnalysisFinished(window.analysis_generation, output))

    assert destination.read_bytes() == b"previous"
    assert list(tmp_path.iterdir()) == [destination]
    assert window.current_analysis is output and len(window.history) == 1
    assert all(button.isEnabled() for button in window.result_copy_buttons)
    assert "JSON 未保存" in window.log.toPlainText()
    assert len(warnings) == 1 and "locked" in warnings[0]
    assert warnings[0] in window.log.toPlainText()


def test_save_current_json_keeps_corrections_and_analysis_settings(tmp_path, qt_widget, monkeypatch):
    import json

    from PySide6.QtWidgets import QDialog, QFileDialog

    from doki.cli import analyze_detailed

    image = Path(__file__).parent / "fixtures/pottery_image.png"
    window = MainWindow(image)
    qt_widget(window)
    assert not window.save_result_action.isEnabled()
    output = analyze_detailed(window._analysis_params())
    window._analysis_finished(AnalysisFinished(window.analysis_generation, output))
    output.result["warnings"].append("輪郭を手動補正しました。")
    assert window.save_result_action.isEnabled()
    destination = tmp_path / "補正後.json"
    monkeypatch.setattr(QFileDialog, "selectedFiles", lambda _: [str(destination)])
    monkeypatch.setattr(QFileDialog, "exec", lambda _: QDialog.DialogCode.Rejected)
    window.save_result_action.trigger()
    assert not destination.exists()
    monkeypatch.setattr(QFileDialog, "exec", lambda _: QDialog.DialogCode.Accepted)
    window.save_result_action.trigger()
    assert json.loads(destination.read_text(encoding="utf-8")) == output.result
    assert "保存しました" in window.log.toPlainText()
    assert window.current_analysis is output and len(window.history) == 1
    assert not window.json_edit.text() and output.params.json_out is None
    window.image_edit.clear()
    assert not window.save_result_action.isEnabled()


def test_save_dialog_cannot_overwrite_source_or_export_stale_result(tmp_path, qt_widget, monkeypatch):
    from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox

    from doki.cli import analyze_detailed

    image = tmp_path / "土器.png"
    original = (Path(__file__).parent / "fixtures/pottery_image.png").read_bytes()
    image.write_bytes(original)
    window = MainWindow(image)
    qt_widget(window)
    output = analyze_detailed(window._analysis_params())
    window._analysis_finished(AnalysisFinished(window.analysis_generation, output))
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warnings.append(args[-1]))
    monkeypatch.setattr(QFileDialog, "exec", lambda _: QDialog.DialogCode.Accepted)
    monkeypatch.setattr(QFileDialog, "selectedFiles", lambda _: [str(image)])
    window.save_result_action.trigger()
    assert len(warnings) == 1
    assert image.read_bytes() == original

    def change_input(_dialog):
        window.image_edit.clear()
        return QDialog.DialogCode.Accepted

    destination = tmp_path / "古い結果.json"
    monkeypatch.setattr(QFileDialog, "exec", change_input)
    monkeypatch.setattr(QFileDialog, "selectedFiles", lambda _: [str(destination)])
    window.save_result_action.trigger()
    assert not destination.exists()
    assert "保存を中止" in window.log.toPlainText()


def test_old_worker_failures_and_results_are_discarded(tmp_path: Path, qt_widget):
    window = MainWindow(None)
    qt_widget(window)

    window.scale_image_edit.setText(str(tmp_path / "new-scale.png"))
    old_scale_generation = window.scale_generation - 1
    window._scale_failed(
        WorkerFailed(old_scale_generation, tmp_path / "old-scale.png", "old error")
    )
    assert "古い解析エラーを破棄" in window.log.toPlainText()

    window.image_edit.setText(str(tmp_path / "new-pottery.png"))
    old_analysis_generation = window.analysis_generation - 1
    window._analysis_finished(AnalysisFinished(old_analysis_generation, None))
    assert window.current_analysis is None
    assert "古い解析結果を破棄" in window.log.toPlainText()


def test_changed_settings_invalidate_results_and_pending_exports(tmp_path, qt_widget):
    from doki.cli import analyze_detailed

    path = Path(__file__).parent / "fixtures/pottery_image.png"
    window = MainWindow(path)
    qt_widget(window)
    window.scale_mode.setCurrentText("mm/px を直接指定")
    window.direct_edit.setText("0.5")
    destination = tmp_path / "old.json"
    window.json_edit.setText(str(destination))
    pending = AnalysisFinished(window.analysis_generation, analyze_detailed(window._analysis_params()))
    window.direct_edit.setText("1.0")
    window._analysis_finished(pending)
    assert window.current_analysis is None
    assert not window.history
    assert not destination.exists()

    window.json_edit.clear()
    window.preview_checkbox.setChecked(True)
    result = analyze_detailed(window._analysis_params())
    window._analysis_finished(AnalysisFinished(window.analysis_generation, result))
    assert window.preview_dialog is not None
    assert all(button.isEnabled() for button in window.result_copy_buttons)
    window.liquid_edit.setText("50")
    assert window.current_analysis is window.last_info is window.preview_dialog is None
    assert not window.profile_button.isEnabled()
    assert not any(button.isEnabled() for button in window.result_copy_buttons)
    assert len(window.history) == 1


@pytest.mark.parametrize("accept", [False, True])
def test_foreign_outputs_require_confirmation(tmp_path, qt_widget, monkeypatch, accept):
    import json

    from PySide6.QtWidgets import QMessageBox

    from doki.gui.workers import AnalysisWorker

    path = Path(__file__).parent / "fixtures/pottery_image.png"
    window = MainWindow(path)
    qt_widget(window)
    debug = tmp_path / "section_mask.png"
    debug.write_bytes(b"previous")
    destination = tmp_path / "result.json"
    destination.write_text('{"input":"other.png"}', encoding="utf-8")
    window.json_edit.setText(str(destination))
    window.debug_edit.setText(str(tmp_path))
    window.debug_enabled.setChecked(True)
    prompts = []

    def confirm(parent, title, message, *args):
        prompts.append(message)
        return QMessageBox.StandardButton.Yes if accept else QMessageBox.StandardButton.No

    monkeypatch.setattr(QMessageBox, "question", confirm)
    worker = AnalysisWorker(window._analysis_params(), window.analysis_generation)
    worker.succeeded.connect(window._analysis_finished)
    worker.run()
    assert (debug.read_bytes() == b"previous") == (not accept)
    assert json.loads(destination.read_text(encoding="utf-8"))["input"] == (
        str(path) if accept else "other.png"
    )
    assert prompts and str(destination) in "".join(prompts) and str(tmp_path) in "".join(prompts)
    assert window.current_analysis is not None
    assert not list(tmp_path.glob(".doki-*"))


@pytest.mark.parametrize("change_input", [False, True])
def test_debug_images_published_only_for_current_analysis(tmp_path, qt_widget, change_input, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from doki.analysis.visualization import DEBUG_FILENAMES
    from doki.gui.workers import AnalysisWorker

    path = Path(__file__).parent / "fixtures/pottery_image.png"
    window = MainWindow(path)
    qt_widget(window)
    window.debug_edit.setText(str(tmp_path))
    window.debug_enabled.setChecked(True)
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Yes)
    previous = tmp_path / "section_mask.png"
    previous.write_bytes(b"previous")
    worker = AnalysisWorker(window._analysis_params(), window.analysis_generation)
    finished = []
    worker.succeeded.connect(finished.append)
    worker.run()
    assert previous.read_bytes() == b"previous"
    if change_input:
        window.kernel_spin.setValue(5)
    window._analysis_finished(finished[0])
    if change_input:
        assert list(tmp_path.iterdir()) == [previous]
        assert previous.read_bytes() == b"previous"
    else:
        assert {item.name for item in tmp_path.iterdir()} == set(DEBUG_FILENAMES)
        assert previous.read_bytes().startswith(b"\x89PNG")
        assert window.current_analysis.params.debug_dir == tmp_path


def test_analysis_preview_checkbox_shows_annotated_image(
    tmp_path: Path, qt_widget
):
    from types import SimpleNamespace

    import numpy as np
    from PySide6.QtWidgets import QGroupBox, QLabel

    from doki.analysis.core import Profiles

    window = MainWindow(None)
    qt_widget(window)
    window.show()
    QApplication.processEvents()
    parent = window.preview_checkbox.parentWidget()
    while parent is not None and not isinstance(parent, QGroupBox):
        parent = parent.parentWidget()
    assert parent is not None and parent.title() == "詳細設定"
    parent.setChecked(True)
    assert window.preview_checkbox.isEnabled()

    image_path = tmp_path / "vessel.png"
    window.image_edit.setText(str(image_path))
    y_px = np.array([10.0, 20.0, 30.0])
    output = SimpleNamespace(
        params=SimpleNamespace(input_path=image_path, json_out=None),
        result={
            "input": str(image_path),
            "units": {"length": "mm", "volume": "mL"},
            "capacity_ml": 10.0,
            "wall_volume_ml": 2.0,
            "pappus_wall_volume_ml": 2.1,
            "vessel_height": 20.0,
            "mouth_diameter": 12.0,
            "maximum_diameter": 16.0,
            "pappus_difference_percent": 5.0,
            "mm_per_px": 1.0,
            "axis_x_px": 30.0,
        },
        section_mode="lines",
        warnings=[],
        image=np.full((40, 60, 3), 255, dtype=np.uint8),
        section=SimpleNamespace(
            mask=np.zeros((40, 60), dtype=np.uint8),
            contour_mask=np.zeros((40, 60), dtype=np.uint8),
        ),
        profiles=Profiles(
            y_px,
            np.full(3, 5.0),
            np.full(3, 10.0),
            10.0,
            30.0,
            20.0,
        ),
    )
    window._history_row = lambda _result, _path: {}
    window.preview_checkbox.click()
    assert window.preview_dialog is None

    window._analysis_finished(
        AnalysisFinished(window.analysis_generation, output)
    )

    dialog = window.preview_dialog
    assert dialog is not None
    pixmap = dialog.image_label.pixmap()
    assert pixmap is not None and not pixmap.isNull()
    assert dialog.isVisible()
    assert dialog.windowTitle() == "解析プレビュー（輪郭確認）"
    assert "vessel.png" in dialog.image_info.text()
    assert "表示専用" in dialog.findChild(QLabel, "previewNote").text()

    window.preview_checkbox.click()
    assert window.preview_dialog is None
    window.preview_checkbox.click()
    assert window.preview_dialog is None

    next_image_path = tmp_path / "next-vessel.png"
    window.image_edit.setText(str(next_image_path))
    output.params.input_path = next_image_path
    output.result["input"] = str(next_image_path)
    window._analysis_finished(
        AnalysisFinished(window.analysis_generation, output)
    )
    dialog = window.preview_dialog
    assert dialog is not None
    assert "next-vessel.png" in dialog.image_info.text()
    assert window.preview_checkbox.isChecked()
    dialog.close()
    QApplication.processEvents()
    assert window.preview_dialog is None
    assert window.preview_checkbox.isChecked()
    window.preview_checkbox.click()
    assert not window.preview_checkbox.isChecked()


def test_preview_button_reopens_result_without_auto_preview_or_recalculation(qt_widget):
    from doki.cli import analyze_detailed
    from doki.gui.style import LIGHT_STYLESHEET

    window = MainWindow(Path(__file__).parent / "fixtures/pottery_image.png")
    qt_widget(window)
    window.setStyleSheet(LIGHT_STYLESHEET)
    window.resize(800, 600)
    window.show()
    assert not window.preview_button.isEnabled()
    output = analyze_detailed(window._analysis_params())
    window._analysis_finished(AnalysisFinished(window.analysis_generation, output))
    QApplication.processEvents()
    assert window.width() <= 800
    assert window.preview_button.isEnabled()
    assert window.preview_dialog is None
    assert not window.preview_checkbox.isChecked()

    for _ in range(2):
        window.preview_button.click()
        dialog = window.preview_dialog
        assert dialog is not None and dialog.isVisible()
        assert not dialog.image_label.pixmap().isNull()
        dialog.close()
        QApplication.processEvents()
        assert window.preview_dialog is None
    assert not window.preview_checkbox.isChecked()
    assert window.current_analysis is output and len(window.history) == 1

    window.preview_button.click()
    window.image_edit.clear()
    assert window.preview_dialog is None
    assert not window.preview_button.isEnabled()


def test_profile_editor_switches_between_original_and_analysis_denoised_image(
    tmp_path: Path, monkeypatch, qt_widget
):
    from types import SimpleNamespace

    import numpy as np
    from PySide6.QtWidgets import QDialog

    from doki.analysis.core import Profiles
    from doki.cli import AnalysisParams
    from doki.gui.profile_editor import ProfileEditorDialog
    from doki.gui.window import results as results_module

    window = MainWindow(None)
    qt_widget(window)
    image_path = tmp_path / "vessel.png"
    window.image_edit.setText(str(image_path))
    image = np.full((100, 100, 3), 255, dtype=np.uint8)
    image[4:7, 5:8] = 0
    image[12:37, 48:89] = 100
    image[50:70, 65:68] = 0
    y_px = np.arange(20.0, 81.0)
    window.current_analysis = SimpleNamespace(
        params=AnalysisParams(input_path=image_path, min_component_area=20, adaptive_threshold=True),
        result={"axis_x_px": 30.0},
        image=image,
        profiles=Profiles(
            y_px, np.full(y_px.size, 8.0), np.full(y_px.size, 20.0), 20.0, 80.0, 20.0
        ),
    )

    class PreviewDialog(ProfileEditorDialog):
        def exec(self):
            self.show()
            QApplication.processEvents()
            canvas = self.canvas

            def preview_pixels() -> list[int]:
                preview = canvas.grab().toImage()
                return [
                    preview.pixelColor(
                        round(canvas.offset_x + (x - canvas.crop_x) * canvas.scale),
                        round(canvas.offset_y + (y - canvas.crop_y) * canvas.scale),
                    ).red()
                    for x, y in ((6, 5), (70, 24), (66, 60))
                ]

            assert preview_pixels() == [0, 100, 0]
            self.denoise_button.click()
            assert preview_pixels() == [255, 255, 0]
            self.denoise_button.click()
            assert preview_pixels() == [0, 100, 0]
            self.close()
            return QDialog.DialogCode.Rejected

    monkeypatch.setattr(results_module, "ProfileEditorDialog", PreviewDialog)
    window.edit_profiles()


def test_profile_edit_recomputes_height_calibration_after_axis_change(
    tmp_path: Path, monkeypatch, qt_widget
):
    from types import SimpleNamespace

    import numpy as np
    from PySide6.QtWidgets import QDialog

    from doki.analysis.core import Profiles
    from doki.cli import AnalysisParams
    from doki.gui.window import results as results_module

    window = MainWindow(None)
    qt_widget(window)
    image_path = tmp_path / "vessel.png"
    y_px = np.arange(20.0, 81.0)
    original_profiles = Profiles(
        y_px, np.full(len(y_px), 5.0), np.full(len(y_px), 15.0), 20, 80, 20
    )
    corrected_y = np.arange(10.0, 101.0)
    corrected_profiles = Profiles(
        corrected_y,
        np.full(len(corrected_y), 5.0),
        np.full(len(corrected_y), 15.0),
        10,
        100,
        10,
    )
    corrected_profiles.warnings.extend(["既存の注意", "補間警告"])
    output = SimpleNamespace(
        params=AnalysisParams(input_path=image_path, vessel_height_mm=120.0),
        result={"input": str(image_path), "axis_x_px": 30.0, "mm_per_px": 2.0},
        section=SimpleNamespace(mask=np.zeros((120, 100), dtype=np.uint8)),
        section_mode="lines",
        warnings=["既存の注意"],
        image=np.zeros((120, 100), dtype=np.uint8),
        profiles=original_profiles,
        mm_per_px=2.0,
    )
    window.image_edit.setText(str(image_path))
    window.image_edit.editingFinished.emit()
    window.axis_edit.setText("30.00")
    window.current_analysis = output
    window._refresh_result = lambda: None
    captured_scales = []

    class DialogStub:
        def __init__(self, *_args, **_kwargs):
            self.corrected_profiles = corrected_profiles
            self.axis_x = 40.0

        def exec(self):
            return QDialog.DialogCode.Accepted

        def deleteLater(self):
            pass

    def fake_compute_volumes(_profiles, _mask, _axis, mm_per_px, _mode):
        captured_scales.append(mm_per_px)
        return {
            "mm_per_px": mm_per_px,
            "vessel_height": (_profiles.bottom_y_px - _profiles.top_y_px) * mm_per_px,
        }

    monkeypatch.setattr(results_module, "ProfileEditorDialog", DialogStub)
    monkeypatch.setattr(results_module, "compute_volumes", fake_compute_volumes)

    window.edit_profiles()

    assert captured_scales == pytest.approx([120.0 / 90.0])
    assert output.mm_per_px == pytest.approx(120.0 / 90.0)
    assert output.result["mm_per_px"] == pytest.approx(120.0 / 90.0)
    assert output.result["vessel_height"] == pytest.approx(120.0)
    assert window.axis_edit.text() == "40.00"
    assert window.current_analysis is output
    assert output.result["top_y_px"] == 10
    assert output.result["bottom_y_px"] == 100
    assert output.warnings.count("既存の注意") == 1
    assert "補間警告" in output.warnings
    assert len(output.warnings) == 3
    assert output.warnings[-1].endswith("を手動補正しました。")
    assert window.advanced.title() == "詳細設定(変更あり)"
    window.image_edit.setText(str(tmp_path / "next.png"))
    window.image_edit.editingFinished.emit()
    assert window._analysis_params().axis_x is None
    assert window.advanced.title() == "詳細設定"


def test_startup_path_is_confirmed_before_first_edit_and_old_ocr_is_discarded(qt_widget, tmp_path):
    from doki.gui.workers import ScaleFinished
    from doki.scale.models import ScaleBarCandidate, ScaleTextCandidate

    first, second, scale = (tmp_path / name for name in ("a.png", "b.png", "scale.png"))
    window = MainWindow(first)
    qt_widget(window)
    assert window.image_edit.text() == str(first)
    window.debug_enabled.setChecked(True)
    assert window._analysis_params().debug_dir == tmp_path / "debug_out" / first.name
    window.scale_image_edit.setText(str(scale))
    pending = ScaleFinished(
        window.scale_generation, scale,
        [ScaleTextCandidate("10cm", 10, "cm", 100, 0.99, (260, 50, 300, 70))],
        [ScaleBarCandidate(20, 60, 220, 60, 0.95, 1)],
    )
    window.image_edit.setText(str(second))
    window.image_edit.editingFinished.emit()
    window.scale_image_edit.setText(str(scale))
    window._scale_finished(pending)
    assert not window.scale_labels
    assert window.scale_mode.currentIndex() == 0
    assert window._analysis_params().debug_dir == tmp_path / "debug_out" / second.name


@pytest.mark.parametrize("method", ["browse", "drop", "direct", "pair"])
@pytest.mark.parametrize("keep", [False, True])
def test_switch_image_resets_only_at_confirmation(tmp_path, qt_widget, monkeypatch, method, keep):
    from types import SimpleNamespace

    from PySide6.QtCore import QMimeData, QUrl
    from PySide6.QtWidgets import QFileDialog

    from doki.gui.workers import PairFinished

    first, second, scale = (tmp_path / name for name in ("a.png", "b.png", "scale.png"))
    window = MainWindow(first)
    qt_widget(window)
    assert window._analysis_params().debug_dir is None
    assert not window.keep_scale.isChecked()
    window.keep_scale.setChecked(keep)
    window.scale_mode.setCurrentIndex(1)
    window.direct_edit.setText("0.5")
    window.height_edit.setText("100")
    window.scale_image_edit.setText(str(first))
    window.scale_applied_path = first.resolve()
    window.scale_applied_points = ((10, 10), (20, 20))
    window.axis_edit.setText("12")
    window.crop_edit.setText("1,2,30,40")
    window.liquid_edit.setText("6")
    window.json_edit.setText(str(tmp_path / "first.json"))
    window.kernel_spin.setValue(7)
    window.image_edit.setText(f'"{first}"')
    window.image_edit.editingFinished.emit()
    assert window.axis_edit.text() == "12"
    if method == "direct":
        window.image_edit.setText("partial")
        window.image_edit.setText(str(second))
        assert window.axis_edit.text() == "12" and window.direct_edit.text() == "0.5"
        window.image_edit.editingFinished.emit()
    elif method == "browse":
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(second), ""))
        window.browse_image()
    elif method == "drop":
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(second))])
        window.dropEvent(SimpleNamespace(mimeData=lambda: mime))
    else:
        monkeypatch.setattr(window, "_start_background_worker", lambda *_: None)
        window._start_pair_worker((scale, second))
        window._pair_finished(PairFinished(
            window.pair_generation, (scale, second), (second, scale, [], [])
        ))
    params = window._analysis_params()
    assert params.input_path == second
    assert params.axis_x is params.liquid_level_y is params.crop is params.json_out is None
    assert params.closing_kernel == 7
    assert params.scale_mm_per_px == (0.5 if keep else None)
    assert window.height_edit.text() == ("100" if keep else "")
    assert window.scale_applied_points is None and window.scale_applied_path is None
    assert window.scale_image_edit.text() == (str(scale) if method == "pair" else "")
    assert Path(window.debug_edit.text()) == tmp_path / "debug_out" / second.name
    assert params.debug_dir is None


def test_pair_auto_applies_new_scale_after_reset(tmp_path, qt_widget, monkeypatch):
    from doki.gui.workers import PairFinished
    from doki.scale.models import ScaleBarCandidate, ScaleTextCandidate

    image, scale = tmp_path / "second.png", tmp_path / "scale.png"
    window = MainWindow(tmp_path / "first.png")
    qt_widget(window)
    window.direct_edit.setText("1.2")
    window.scale_mode.setCurrentIndex(1)
    monkeypatch.setattr(window, "_start_background_worker", lambda *_: None)
    window._start_pair_worker((scale, image))
    labels = [ScaleTextCandidate("10cm", 10, "cm", 100, 0.99, (260, 50, 300, 70))]
    bars = [ScaleBarCandidate(20, 60, 220, 60, 0.95, 1)]
    window._pair_finished(PairFinished(
        window.pair_generation, (scale, image), (image, scale, labels, bars)
    ))
    assert window.scale_applied_path == scale.resolve()
    assert window._analysis_params().scale_bar_mm == 100
    assert not window.direct_edit.text()


def test_advanced_changes_visible_when_folded_and_resettable(tmp_path, qt_widget):
    from PySide6.QtWidgets import QGroupBox, QPushButton

    window = MainWindow(tmp_path / "first.png")
    qt_widget(window)
    box = next(g for g in window.findChildren(QGroupBox) if g.title() == "詳細設定")
    box.setChecked(True)
    window.axis_edit.setText("5")
    window.kernel_spin.setValue(7)
    window.area_spin.setValue(9)
    window.smooth_spin.setValue(0)
    window.profile_mode.setCurrentIndex(2)
    window.adaptive.setChecked(True)
    window.preview_checkbox.setChecked(True)
    window.json_edit.setText("sample.json")
    assert window._analysis_params().profile_mode == "lines"
    box.setChecked(False)
    assert box.title() == "詳細設定(変更あり)"
    box.setChecked(True)
    assert box.title() == "詳細設定"
    next(b for b in box.findChildren(QPushButton) if b.text() == "既定値に戻す").click()
    box.setChecked(False)
    assert box.title() == "詳細設定"
    from doki.cli import AnalysisParams

    assert window._analysis_params() == AnalysisParams(tmp_path / "first.png")
    assert not window.preview_checkbox.isChecked()


def test_warning_and_scale_feedback_visible_outside_log(qt_widget):
    from doki.cli import analyze_detailed

    image = Path(__file__).parent / "fixtures/pottery_image.png"
    window = MainWindow(image)
    qt_widget(window)
    output = analyze_detailed(window._analysis_params())
    window._analysis_finished(AnalysisFinished(window.analysis_generation, output))
    assert "正常に完了しました" not in window.log.toPlainText()
    assert "スケール未指定" in window.warning_label.text()
    assert not window.warning_label.isHidden()
    window._apply_scale_result([], [], image)
    assert "自動" in window.scale_notice.text() and not window.scale_notice.isHidden()
    window.axis_edit.setText("5")
    assert window.warning_label.isHidden()
    assert not window.scale_notice.isHidden()


def test_automatic_profile_regeneration_uses_original_contour_mask(
    tmp_path: Path, monkeypatch, qt_widget
):
    from types import SimpleNamespace

    import numpy as np
    from PySide6.QtWidgets import QDialog

    from doki.analysis.core import Profiles, SectionResult
    from doki.cli import AnalysisParams
    from doki.gui.window import results as results_module

    window = MainWindow(None)
    qt_widget(window)
    image_path = tmp_path / "vessel.png"
    y_px = np.arange(20.0, 81.0)
    profiles = Profiles(
        y_px, np.full(len(y_px), 5.0), np.full(len(y_px), 15.0), 20, 80, 20
    )
    contour_mask = np.full((100, 100), 255, dtype=np.uint8)
    derived_strip = np.zeros((100, 100), dtype=np.uint8)
    output = SimpleNamespace(
        params=AnalysisParams(input_path=image_path),
        result={"input": str(image_path), "axis_x_px": 30.0},
        section=SectionResult(
            mask=derived_strip,
            mode="lines",
            roi=(0, 0, 100, 100),
            warnings=[],
            contour_mask=contour_mask,
        ),
        section_mode="lines",
        warnings=[],
        image=np.zeros((100, 100), dtype=np.uint8),
        profiles=profiles,
        mm_per_px=None,
    )
    window.image_edit.setText(str(image_path))
    window.current_analysis = output
    captured_masks: list[np.ndarray] = []

    class DialogStub:
        def __init__(self, *_args, auto_profile_generator, **_kwargs):
            auto_profile_generator(35.0)

        def exec(self):
            return QDialog.DialogCode.Rejected

        def deleteLater(self):
            pass

    def fake_extract_profiles(section, *_args):
        captured_masks.append(section.mask.copy())
        return profiles

    monkeypatch.setattr(results_module, "ProfileEditorDialog", DialogStub)
    monkeypatch.setattr(results_module, "extract_profiles", fake_extract_profiles)

    window.edit_profiles()

    assert len(captured_masks) == 1
    np.testing.assert_array_equal(captured_masks[0], contour_mask)
    np.testing.assert_array_equal(output.section.mask, derived_strip)


@pytest.mark.parametrize("stale_change", ["path", "identity", "generation"])
def test_profile_edit_discards_stale_dialog_results(
    tmp_path: Path, monkeypatch, stale_change: str, qt_widget
):
    from types import SimpleNamespace

    import numpy as np
    from PySide6.QtWidgets import QDialog

    from doki.analysis.core import Profiles
    from doki.cli import AnalysisParams
    from doki.gui.window import results as results_module

    window = MainWindow(None)
    qt_widget(window)
    image_path = tmp_path / "vessel.png"
    y_px = np.arange(20.0, 81.0)
    profiles = Profiles(
        y_px, np.full(len(y_px), 5.0), np.full(len(y_px), 15.0), 20, 80, 20
    )
    output = SimpleNamespace(
        params=AnalysisParams(input_path=image_path),
        result={"input": str(image_path), "axis_x_px": 30.0},
        section=SimpleNamespace(mask=np.zeros((100, 100), dtype=np.uint8)),
        section_mode="lines",
        warnings=[],
        image=np.zeros((100, 100), dtype=np.uint8),
        profiles=profiles,
        mm_per_px=None,
    )
    window.image_edit.setText(str(image_path))
    window.axis_edit.setText("30.00")
    window.current_analysis = output
    compute_called = False

    class DialogStub:
        def __init__(self, *_args, **_kwargs):
            self.corrected_profiles = profiles
            self.axis_x = 40.0

        def exec(self):
            if stale_change == "path":
                window.image_edit.setText(str(tmp_path / "other.png"))
            elif stale_change == "identity":
                window.current_analysis = SimpleNamespace()
            else:
                window.analysis_generation += 1
            return QDialog.DialogCode.Accepted

        def deleteLater(self):
            pass

    def fake_compute_volumes(*_args):
        nonlocal compute_called
        compute_called = True
        return {}

    monkeypatch.setattr(results_module, "ProfileEditorDialog", DialogStub)
    monkeypatch.setattr(results_module, "compute_volumes", fake_compute_volumes)

    window.edit_profiles()

    assert not compute_called
    assert output.profiles is profiles
    assert window.axis_edit.text() == "30.00"


@pytest.mark.parametrize("pair", [False, True])
@pytest.mark.parametrize("edit", ["mode", "value", "unrelated"])
def test_pending_ocr_respects_newer_scale_input(pair, edit, qt_widget, monkeypatch):
    from doki.gui.workers import PairFinished, ScaleFinished
    from doki.scale.models import ScaleBarCandidate, ScaleTextCandidate

    image = Path(__file__).parent / "fixtures/pottery_image.png"
    scale = image.with_name("scale_image.png")
    window = MainWindow(None)
    qt_widget(window)
    window.scale_mode.setCurrentText("mm/px を直接指定")
    window.direct_edit.setText("0.4")
    started = []
    monkeypatch.setattr(window, "_start_background_worker", lambda worker, kind: started.append(worker))
    if pair:
        window._start_pair_worker((scale, image))
    else:
        window.scale_image_edit.setText(str(scale))
        window.auto_scale()

    if edit == "mode":
        window.scale_mode.setCurrentIndex(0)
    elif edit == "value":
        window.direct_edit.setText("0.75")
    else:
        window.axis_edit.setText("123")

    labels = [ScaleTextCandidate("10cm", 10, "cm", 100, 0.99, (260, 50, 300, 70))]
    bars = [ScaleBarCandidate(20, 60, 220, 60, 0.95, 1)]
    generation = started[0].generation
    if pair:
        window._pair_finished(PairFinished(generation, (scale, image), (image, scale, labels, bars)))
        assert window.image_edit.text() == str(image)
    else:
        window._scale_finished(ScaleFinished(generation, scale, labels, bars))
    assert window.scale_image_edit.text() == str(scale)
    assert window.scale_labels == labels and window.scale_bars == bars
    if edit == "unrelated":
        assert window.scale_mode.currentText() == "スケール線の px と mm"
        assert window.known_mm_edit.text() == "100"
    else:
        assert "維持" in window.log.toPlainText()
        assert window.scale_mode.currentIndex() == (0 if edit == "mode" else 1)
        assert window.direct_edit.text() == ("0.75" if edit == "value" else "0.4")
        assert not window.known_mm_edit.text()


def test_ambiguous_detection_keeps_confirmed_manual_points(qt_widget):
    path = Path(__file__).parent / "fixtures/scale_image.png"
    window = MainWindow(path)
    qt_widget(window)
    points = ((10.0, 90.0), (210.0, 90.0))
    window.scale_applied_path = path.resolve()
    window.scale_applied_points = points
    window._apply_scale_result([], [], path)
    assert window.scale_applied_points == points
    assert window.scale_applied_path == path.resolve()


def test_scale_auto_apply_uses_the_confident_label_for_the_selected_bar(tmp_path: Path, qt_widget):
    from doki.scale.calibration import (
        ScaleBarCandidate,
        ScaleTextCandidate,
        associate_label_with_bar,
    )

    window = MainWindow(None)
    qt_widget(window)
    label_5cm = ScaleTextCandidate("5cm", 5, "cm", 50, 0.59, (190, 50, 220, 70))
    label_10cm = ScaleTextCandidate("10cm", 10, "cm", 100, 0.95, (260, 50, 300, 70))
    bar = ScaleBarCandidate(20, 60, 220, 60, 0.95, 1)
    labels = associate_label_with_bar([label_10cm, label_5cm], bar)
    window.known_mm_edit.setText("999")

    assert labels[0] == label_5cm
    window._apply_scale_result(labels, [bar], tmp_path / "scale.png")

    assert window.known_mm_edit.text() == "100"
    assert window.bar_px_edit.text() == "200.00"
    assert "10cm" in window.log.toPlainText()
    assert window.scale_applied_label == label_10cm
    assert window.scale_applied_bar == bar


def test_applied_mm_precision_still_matches_ocr_label_in_dialog(qt_widget):
    from doki.gui.scale_dialog import ScaleCalibrationDialog
    from doki.scale.calibration import ScaleBarCandidate, ScaleTextCandidate

    window = MainWindow(None)
    qt_widget(window)
    image_path = Path(__file__).parent / "fixtures" / "scale_image.png"
    label = ScaleTextCandidate(
        "12.3456789cm", 12.3456789, "cm", 123.456789, 0.99, (260, 50, 300, 70)
    )
    bar = ScaleBarCandidate(20, 60, 220, 60, 0.95, 1)

    window._apply_scale_result([label], [bar], image_path)
    default_mm = float(window.known_mm_edit.text())
    dialog = ScaleCalibrationDialog(
        image_path,
        [label],
        [bar],
        default_mm,
        None,
        selected_label=label,
        selected_bar=bar,
    )
    qt_widget(dialog)

    assert window.known_mm_edit.text() == "123.456789"
    assert dialog.label_combo.currentData() == label
    assert dialog.label_combo.count() == 1
    assert dialog.length_spin.value() == pytest.approx(123.456789)
    dialog.accept()
    assert dialog.length_mm == pytest.approx(123.456789)
    assert dialog.mm_per_px == pytest.approx(123.456789 / 200)


def test_scale_dialog_keeps_applied_pair_until_label_is_explicitly_changed(monkeypatch, qt_widget):
    import doki.gui.scale_dialog as scale_dialog_module
    from doki.gui.scale_dialog import ScaleCalibrationDialog
    from doki.scale.calibration import ScaleBarCandidate, ScaleTextCandidate

    image_path = Path(__file__).parent / "fixtures" / "scale_image.png"
    label_5cm = ScaleTextCandidate("5cm", 5, "cm", 50, 0.90, (30, 30, 70, 50))
    label_10cm = ScaleTextCandidate("10cm", 10, "cm", 100, 0.95, (450, 30, 540, 50))
    bar_5cm = ScaleBarCandidate(30, 100, 230, 100, 0.90, 1)
    bar_10cm = ScaleBarCandidate(250, 100, 450, 100, 0.90, 1)

    def rank(_bars, label, _image_shape):
        return [bar_5cm, bar_10cm] if label == label_10cm else [bar_10cm, bar_5cm]

    monkeypatch.setattr(scale_dialog_module, "rank_scale_bars", rank)
    dialog = ScaleCalibrationDialog(
        image_path,
        [label_5cm, label_10cm],
        [bar_5cm, bar_10cm],
        100,
        None,
        selected_label=label_10cm,
        selected_bar=bar_10cm,
    )
    qt_widget(dialog)

    assert dialog.label_combo.currentData() == label_10cm
    assert dialog.length_spin.value() == 100
    assert dialog.unit_combo.currentText() == "mm"
    assert dialog.bars == [bar_5cm, bar_10cm]
    assert dialog.bar_combo.currentIndex() == 1

    dialog.label_combo.setCurrentIndex(0)

    assert dialog.length_spin.value() == 5
    assert dialog.unit_combo.currentText() == "cm"
    assert dialog.bars == [bar_10cm, bar_5cm]
    assert dialog.bar_combo.currentIndex() == 0


def test_restored_automatic_scale_allows_clicking_another_candidate(qt_widget):
    from doki.gui.scale_dialog import ScaleCalibrationDialog
    from doki.scale.models import ScaleBarCandidate

    first = ScaleBarCandidate(30, 40, 230, 40, 0.95, 1)
    second = ScaleBarCandidate(30, 150, 330, 150, 0.90, 1)
    path = Path(__file__).parent / "fixtures/scale_image.png"
    dialog = ScaleCalibrationDialog(
        path, [], [first, second], 100, None,
        selected_bar=first, selected_points=((30, 40), (230, 40)),
    )
    qt_widget(dialog)
    dialog.show()
    QApplication.processEvents()
    canvas = dialog.canvas
    QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=canvas._screen_point((30, 40)).toPoint())
    assert not canvas.manual_points
    QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=canvas._screen_point((160, 150)).toPoint())
    assert not canvas.manual_points
    assert dialog._selected_points() == [(30, 150), (330, 150)]
    start = canvas._screen_point((30, 150)).toPoint()
    end = canvas._screen_point((55, 150)).toPoint()
    QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(canvas, end)
    QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=end)
    assert len(canvas.manual_points) == 2
    assert canvas.manual_points[0][0] == pytest.approx(55, abs=1)
    assert canvas.manual_points[1] == (330, 150)


def test_scale_canvas_fits_wide_scans_and_skips_offscreen_rendering(qt_widget):
    import numpy as np

    from doki.gui.scale_canvas import ScaleCanvas

    canvas = ScaleCanvas(np.zeros((50, 20_000), dtype=np.uint8))
    qt_widget(canvas)
    canvas.resize(500, 320)
    canvas.show()
    QApplication.processEvents()
    assert canvas.offset_x == pytest.approx(12)
    assert canvas._screen_point((20_000, 0)).x() == pytest.approx(488)
    canvas.scale = 8
    canvas.offset_x = canvas.width() + 1
    assert canvas._scaled_image() is None
    canvas.fit_image()
    assert canvas._scaled_image() is not None


def test_single_manual_endpoint_cannot_confirm_a_detected_bar(monkeypatch, qt_widget):
    from PySide6.QtWidgets import QDialog, QMessageBox

    from doki.gui.scale_dialog import ScaleCalibrationDialog
    from doki.scale.models import ScaleBarCandidate

    bar = ScaleBarCandidate(30, 80, 230, 80, 1.0, 2)
    path = Path(__file__).parent / "fixtures/scale_image.png"
    dialog = ScaleCalibrationDialog(path, [], [bar], 100, None)
    qt_widget(dialog)
    messages = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: messages.append(args))
    dialog.canvas.manual_points = [(20, 30)]
    dialog._update_readout()
    assert "未選択" in dialog.readout.text()
    dialog.accept()
    assert messages and dialog.result() != QDialog.DialogCode.Accepted
    assert dialog.mm_per_px is None
    dialog.canvas.manual_points.append((120, 30))
    dialog.accept()
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert dialog.mm_per_px == 1


def test_scale_dialog_offers_keep_current_when_no_ocr_length_matches(qt_widget):
    from doki.gui.scale_dialog import ScaleCalibrationDialog
    from doki.scale.calibration import ScaleBarCandidate, ScaleTextCandidate

    image_path = Path(__file__).parent / "fixtures" / "scale_image.png"
    label_5cm = ScaleTextCandidate("5cm", 5, "cm", 50, 0.90, (30, 30, 70, 50))
    label_10cm = ScaleTextCandidate("10cm", 10, "cm", 100, 0.95, (450, 30, 540, 50))
    bar = ScaleBarCandidate(30, 100, 230, 100, 0.90, 1)
    dialog = ScaleCalibrationDialog(
        image_path, [label_5cm, label_10cm], [bar], 75, None,
        selected_label=label_5cm, selected_bar=bar,
    )
    qt_widget(dialog)

    assert "長さを維持" in dialog.label_combo.currentText()
    assert dialog.label_combo.currentData() is None
    assert dialog.length_spin.value() == 75
    assert dialog.unit_combo.currentText() == "mm"

    dialog.label_combo.setCurrentIndex(2)
    assert dialog.length_spin.value() == 10
    assert dialog.unit_combo.currentText() == "cm"

    dialog.label_combo.setCurrentIndex(0)
    assert dialog.length_spin.value() == 75
    assert dialog.unit_combo.currentText() == "mm"
    dialog.accept()
    assert dialog.length_mm == pytest.approx(75)
    assert dialog.mm_per_px == pytest.approx(0.375)


def test_measure_scale_passes_applied_pair_for_same_image(monkeypatch, qt_widget):
    from PySide6.QtWidgets import QDialog

    from doki.gui.scale_dialog import ScaleCalibrationDialog
    from doki.gui.window import inputs as inputs_module
    from doki.scale.calibration import ScaleBarCandidate, ScaleTextCandidate

    window = MainWindow(None)
    qt_widget(window)
    image_path = Path(__file__).parent / "fixtures" / "scale_image.png"
    label_5cm = ScaleTextCandidate("5cm", 5, "cm", 50, 0.95, (190, 50, 220, 70))
    label_10cm = ScaleTextCandidate("10cm", 10, "cm", 100, 0.95, (260, 50, 300, 70))
    automatic_bar = ScaleBarCandidate(20, 100, 220, 100, 0.95, 1)
    corrected_bar = ScaleBarCandidate(30, 100, 230, 100, 0.92, 1)
    corrected_points = ((30.0, 100.0), (430.0, 100.0))
    captured_selections = []

    class DialogStub:
        def __init__(
            self,
            _path,
            _labels,
            _bars,
            default_mm,
            _parent,
            *,
            selected_label=None,
            selected_bar=None,
            selected_points=None,
        ):
            captured_selections.append(
                (default_mm, selected_label, selected_bar, selected_points)
            )
            self.mm_per_px = 0.125
            self.line_pixels = 400.0
            self.length_mm = 50.0
            self.line_points = corrected_points
            self.bars = [automatic_bar, corrected_bar]

            class LabelCombo:
                def currentData(self):
                    return label_5cm

            class BarCombo:
                def currentIndex(self):
                    return 1

            self.label_combo = LabelCombo()
            self.bar_combo = BarCombo()

        def exec(self):
            return QDialog.DialogCode.Accepted

        def deleteLater(self):
            pass

    monkeypatch.setattr(inputs_module, "ScaleCalibrationDialog", DialogStub)
    window.scale_image_edit.setText(str(image_path))
    window.scale_labels = [label_5cm, label_10cm]
    window.scale_bars = [automatic_bar, corrected_bar]
    window.scale_detection_path = image_path.resolve()
    window.scale_applied_path = image_path.resolve()
    window.scale_applied_label = label_10cm
    window.scale_applied_bar = automatic_bar
    window.scale_applied_points = ((20.0, 100.0), (220.0, 100.0))
    window.known_mm_edit.setText("100")

    window.measure_scale()
    assert window.scale_applied_bar == corrected_bar
    assert window.scale_applied_label == label_5cm
    assert window.scale_applied_points == corrected_points
    assert window.known_mm_edit.text() == "50"
    assert window.bar_px_edit.text() == "400.00"
    assert window.direct_edit.text() == "0.125"
    assert window.scale_mode.currentText() == "mm/px を直接指定"
    window.measure_scale()

    assert captured_selections == [
        (100.0, label_10cm, automatic_bar, ((20.0, 100.0), (220.0, 100.0))),
        (50.0, label_5cm, corrected_bar, corrected_points),
    ]

    dialog = ScaleCalibrationDialog(
        image_path,
        window.scale_labels,
        window.scale_bars,
        float(window.known_mm_edit.text()),
        None,
        selected_label=window.scale_applied_label,
        selected_bar=window.scale_applied_bar,
        selected_points=window.scale_applied_points,
    )
    qt_widget(dialog)
    assert dialog.label_combo.currentData() == label_5cm
    assert dialog.bars[dialog.bar_combo.currentIndex()] == corrected_bar
    assert dialog._selected_points() == list(corrected_points)
    dialog.accept()
    assert dialog.length_mm == pytest.approx(50)
    assert dialog.line_pixels == pytest.approx(400)
    assert dialog.line_points == corrected_points
    assert dialog.mm_per_px == pytest.approx(0.125)


def test_manual_endpoints_persist_on_reopen_without_detected_candidates(monkeypatch, qt_widget):
    from PySide6.QtWidgets import QDialog

    from doki.gui.scale_dialog import ScaleCalibrationDialog
    from doki.gui.window import inputs as inputs_module

    window = MainWindow(None)
    qt_widget(window)
    image_path = Path(__file__).parent / "fixtures" / "scale_image.png"
    manual_points = ((20.0, 100.0), (420.0, 100.0))
    captured_points = []

    class DialogStub:
        def __init__(self, _path, _labels, _bars, _default_mm, _parent, **kwargs):
            captured_points.append(kwargs.get("selected_points"))
            self.mm_per_px = 0.25
            self.line_pixels = 400.0
            self.length_mm = 100.0
            self.line_points = manual_points
            self.bars = []

            class LabelCombo:
                def currentData(self):
                    return None

            class BarCombo:
                def currentIndex(self):
                    return 0

            self.label_combo = LabelCombo()
            self.bar_combo = BarCombo()

        def exec(self):
            return QDialog.DialogCode.Accepted

        def deleteLater(self):
            pass

    monkeypatch.setattr(inputs_module, "ScaleCalibrationDialog", DialogStub)
    window.scale_image_edit.setText(str(image_path))
    window.known_mm_edit.setText("100")

    window.measure_scale()

    assert window.scale_applied_path == image_path.resolve()
    assert window.scale_applied_bar is None
    assert window.scale_applied_points == manual_points
    assert window.bar_px_edit.text() == "400.00"
    assert window.direct_edit.text() == "0.25"

    dialog = ScaleCalibrationDialog(
        image_path,
        [],
        [],
        100,
        None,
        selected_points=window.scale_applied_points,
    )
    qt_widget(dialog)
    assert dialog._selected_points() == list(manual_points)
    dialog.accept()
    assert dialog.length_mm == pytest.approx(100)
    assert dialog.line_pixels == pytest.approx(400)
    assert dialog.mm_per_px == pytest.approx(0.25)
    assert dialog.line_points == manual_points


@pytest.mark.parametrize("change_path", [False, True])
def test_stale_dialog_does_not_overwrite_new_detection_state(
    tmp_path: Path, monkeypatch, change_path: bool, qt_widget
):
    from PySide6.QtWidgets import QDialog

    from doki.gui.window import inputs as inputs_module
    from doki.scale.calibration import ScaleBarCandidate, ScaleTextCandidate

    window = MainWindow(None)
    qt_widget(window)
    image_path = Path(__file__).parent / "fixtures" / "scale_image.png"
    new_path = tmp_path / "new-scale.png" if change_path else image_path
    old_label = ScaleTextCandidate("10cm", 10, "cm", 100, 0.95, (260, 50, 300, 70))
    old_bar = ScaleBarCandidate(20, 60, 220, 60, 0.95, 1)
    stale_bar = ScaleBarCandidate(30, 70, 230, 70, 0.92, 1)
    new_label = ScaleTextCandidate("20cm", 20, "cm", 200, 0.99, (260, 50, 320, 70))
    new_bar = ScaleBarCandidate(20, 60, 320, 60, 0.95, 1)

    class DialogStub:
        def __init__(self, *_args, **_kwargs):
            self.mm_per_px = 0.25
            self.line_pixels = 200.0
            self.length_mm = 50.0
            self.label_combo = type("LabelCombo", (), {"currentData": lambda _self: old_label})()
            self.bars = [old_bar, stale_bar]
            self.bar_combo = type("BarCombo", (), {"currentIndex": lambda _self: 1})()

        def exec(self):
            window._apply_scale_result([new_label], [new_bar], new_path)
            window.direct_edit.setText("0.75")
            return QDialog.DialogCode.Accepted

        def deleteLater(self):
            pass

    monkeypatch.setattr(inputs_module, "ScaleCalibrationDialog", DialogStub)
    window.scale_image_edit.setText(str(image_path))
    window.scale_labels = [old_label]
    window.scale_bars = [old_bar, stale_bar]
    window.scale_detection_path = image_path.resolve()
    window.scale_applied_label = old_label
    window.scale_applied_bar = old_bar
    window.known_mm_edit.setText("100")

    generation = window.scale_generation
    window.measure_scale()

    assert window.scale_detection_path == new_path.resolve()
    assert window.scale_applied_label == new_label
    assert window.scale_applied_bar == new_bar
    assert window.known_mm_edit.text() == "200"
    assert window.bar_px_edit.text() == "300.00"
    assert window.direct_edit.text() == "0.75"
    assert window.scale_mode.currentText() == "スケール線の px と mm"
    assert window.scale_generation == generation


@pytest.mark.parametrize("key", [Qt.Key.Key_Delete, Qt.Key.Key_Backspace])
def test_history_table_clears_selected_cells_with_delete_or_backspace(key, qt_app, qt_widget):
    records = [
        {
            "画像ファイル": "vessel.png",
            "器高": "12.3",
            "最大径": "45.6",
        }
    ]
    table = HistoryTable(records)
    qt_widget(table)
    table.show()
    table.setRangeSelected(QTableWidgetSelectionRange(0, 0, 0, 1), True)
    table.setFocus()
    qt_app.processEvents()

    QTest.keyClick(table, key)

    assert table.item(0, 0).text() == ""
    assert table.item(0, 1).text() == ""
    assert table.item(0, 3).text() == "45.6"
    assert records[0]["画像ファイル"] == ""
    assert records[0]["器高"] == ""
    assert records[0]["最大径"] == "45.6"
