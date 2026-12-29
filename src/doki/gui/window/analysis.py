"""Main window analysis parameters and background worker lifecycle."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QMessageBox,
)

from doki.analysis.core import parse_crop, parse_points
from doki.analysis.pipeline import validate_output_paths
from doki.analysis.visualization import DEBUG_FILENAMES
from doki.cli import AnalysisParams
from doki.gui.window.export import confirm_overwrite
from doki.gui.workers import (
    AnalysisFinished,
    AnalysisWorker,
    WorkerFailed,
)

if TYPE_CHECKING:
    from doki.gui.window.main import MainWindow


def _optional_float(self: MainWindow, text: str, label: str) -> float | None:
    value = text.strip()
    if not value:
        return None
    try:
        return float(value)
    except ValueError as exc:
        raise ValueError(f"{label}は数値で指定してください。") from exc


def _analysis_params(self: MainWindow) -> AnalysisParams:
    image = self.image_edit.text().strip().strip('"')
    if not image:
        raise ValueError("土器実測図を選択してください。")
    smooth_window = self.smooth_spin.value()
    if smooth_window != 0 and smooth_window % 2 == 0:
        raise ValueError(
            "\u5e73\u6ed1\u5316\u7a93\u306f0\u307e\u305f\u306f\u5947\u6570\u3067\u6307\u5b9a\u3057\u3066\u304f\u3060\u3055\u3044\u3002"
        )
    mode = self.scale_mode.currentText()
    scale_mm_per_px = None
    scale_bar_px = None
    scale_bar_mm = None
    scale_points = None
    vessel_height_mm = None
    if mode == "mm/px を直接指定":
        scale_mm_per_px = self._optional_float(self.direct_edit.text(), "mm/px")
        if scale_mm_per_px is None:
            raise ValueError("mm/px を入力してください。")
    elif mode == "スケール線の px と mm":
        scale_bar_px = self._optional_float(self.bar_px_edit.text(), "線長")
        scale_bar_mm = self._optional_float(self.known_mm_edit.text(), "実寸")
        if scale_bar_px is None or scale_bar_mm is None:
            raise ValueError("線長 (px) と実寸 (mm) を入力してください。")
    elif mode == "2点座標と既知 mm":
        points_text = self.points_edit.text().strip()
        if not points_text:
            raise ValueError("2点座標を入力してください。")
        scale_points = parse_points(points_text)
        scale_bar_mm = self._optional_float(self.known_mm_edit.text(), "実寸")
        if scale_bar_mm is None:
            raise ValueError("実寸 (mm) を入力してください。")
    elif mode == "器高から換算":
        vessel_height_mm = self._optional_float(self.height_edit.text(), "器高")
        if vessel_height_mm is None:
            raise ValueError("器高 (mm) を入力してください。")

    crop_text = self.crop_edit.text().strip()
    crop = parse_crop(crop_text) if crop_text else None
    debug_text = self.debug_edit.text().strip() if self.debug_enabled.isChecked() else ""
    if self.debug_enabled.isChecked() and not debug_text:
        raise ValueError("デバッグ出力先を入力してください。")
    json_text = self.json_edit.text().strip()
    params = AnalysisParams(
        input_path=Path(image),
        scale_mm_per_px=scale_mm_per_px,
        scale_bar_px=scale_bar_px,
        scale_bar_mm=scale_bar_mm,
        scale_points=scale_points,
        vessel_height_mm=vessel_height_mm,
        axis_x=self._optional_float(self.axis_edit.text(), "回転軸 x"),
        crop=crop,
        liquid_level_y=self._optional_float(self.liquid_edit.text(), "液面 y"),
        closing_kernel=self.kernel_spin.value(),
        profile_mode=self.profile_mode.currentData(),
        min_component_area=self.area_spin.value(),
        smooth_window=smooth_window,
        adaptive_threshold=self.adaptive.isChecked(),
        debug_dir=Path(debug_text) if debug_text else None,
        json_out=Path(json_text) if json_text else None,
    )
    scale_image = self.scale_image_edit.text().strip().strip('"')
    validate_output_paths(params, Path(scale_image) if scale_image else None)
    return params


def _confirm_pixels(self: MainWindow) -> bool:
    dialog = QMessageBox(self)
    dialog.setWindowTitle("スケール未指定")
    dialog.setIcon(QMessageBox.Icon.Question)
    dialog.setText("スケールが未指定です。長さは px、体積は px³ で計算します。")
    proceed = dialog.addButton("pxのまま計算", QMessageBox.ButtonRole.AcceptRole)
    cancel = dialog.addButton("スケールを設定する", QMessageBox.ButtonRole.RejectRole)
    dialog.setDefaultButton(cancel)
    dialog.exec()
    accepted = dialog.clickedButton() is proceed
    dialog.deleteLater()
    if not accepted:
        self.scale_mode.setFocus()
    return accepted


def calculate(self: MainWindow) -> None:
    if self.worker_thread is not None:
        self.log.appendPlainText("現在の画像解析が終わるまでお待ちください。")
        return
    try:
        self._confirm_image()
        params = self._analysis_params()
    except ValueError as exc:
        QMessageBox.warning(self, "入力を確認してください", str(exc))
        return
    generation = self.analysis_generation
    if self.scale_mode.currentIndex() == 0 and not _confirm_pixels(self):
        return
    if generation != self.analysis_generation:
        self.log.appendPlainText("入力が変更されたため、もう一度計算してください。")
        return
    self.analysis_generation += 1
    generation = self.analysis_generation
    self.calculate_button.setEnabled(False)
    self._enable_result_actions(False)
    self.log.setPlainText("計算中…")
    thread = AnalysisWorker(params, generation)
    thread.setParent(self)
    thread.succeeded.connect(self._analysis_finished, Qt.ConnectionType.QueuedConnection)
    thread.failed.connect(self._analysis_failed, Qt.ConnectionType.QueuedConnection)
    thread.finished.connect(self._clear_analysis_worker, Qt.ConnectionType.QueuedConnection)
    thread.finished.connect(thread.deleteLater)
    self.worker_thread = thread
    thread.start()


def _clear_analysis_worker(self: MainWindow) -> None:
    self.worker_thread = None
    self.calculate_button.setEnabled(True)


def _analysis_failed(self: MainWindow, payload: WorkerFailed) -> None:
    input_path = payload.source
    generation = payload.generation
    message = payload.summary
    current_text = self.image_edit.text().strip().strip('"')
    if self.current_analysis is not None:
        retained_path = self.current_analysis.params.input_path
        same_retained_image = bool(current_text) and self._same_path(
            retained_path, Path(current_text)
        )
    else:
        same_retained_image = False
    self._enable_result_actions(same_retained_image)
    if (
        generation != self.analysis_generation
        or not current_text
        or not isinstance(input_path, Path)
        or not self._same_path(input_path, Path(current_text))
    ):
        self.log.appendPlainText("入力が変更されたため、古い解析エラーを破棄しました。")
        return
    self.log.setPlainText(f"計算エラー: {message}")
    QMessageBox.critical(self, "計算エラー", message)


def _analysis_finished(self: MainWindow, payload: AnalysisFinished) -> None:
    generation, output = payload.generation, payload.output
    current_text = self.image_edit.text().strip().strip('"')
    if (
        generation != self.analysis_generation
        or not current_text
        or not self._same_path(output.params.input_path, Path(current_text))
    ):
        if payload.staged_debug is not None:
            payload.staged_debug.cleanup()
        same_retained_image = False
        if self.current_analysis is not None and current_text:
            same_retained_image = self._same_path(
                self.current_analysis.params.input_path, Path(current_text)
            )
        self._enable_result_actions(same_retained_image)
        self.log.appendPlainText("入力が変更されたため、古い解析結果を破棄しました。再計算してください。")
        return
    debug_skipped = False
    if payload.staged_debug is not None:
        try:
            with payload.staged_debug as directory:
                target = output.params.debug_dir
                if target is not None:
                    debug_skipped = not confirm_overwrite(
                        self, target, output.params.input_path, debug=True
                    )
                    if generation != self.analysis_generation:
                        self.log.appendPlainText("入力が変更されたため、古い解析結果を破棄しました。")
                        return
                if target is not None and not debug_skipped:
                    validate_output_paths(output.params, self._current_scale_path())
                    for name in DEBUG_FILENAMES:
                        staged = Path(directory) / name
                        if staged.is_file():
                            staged.replace(target / name)
        except (ValueError, OSError) as exc:
            self._analysis_failed(WorkerFailed(generation, output.params.input_path, str(exc)))
            return
    self.current_analysis = output
    self._refresh_result()
    if self.current_analysis is not output:
        return
    if debug_skipped:
        self.log.appendPlainText("デバッグ画像の上書きを中止しました。")
    if self.preview_checkbox.isChecked() and self.preview_dialog is None:
        self._show_analysis_preview()
    result = self.current_analysis.result
    path = Path(str(result["input"]))
    self.history.append(self._history_row(result, path))
    self.history_appended.emit()
