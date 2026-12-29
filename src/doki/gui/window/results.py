"""Main window result presentation and manual profile correction."""

from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import cv2
import numpy as np
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from doki.analysis.core import Profiles, compute_volumes, extract_profiles, visualize
from doki.analysis.pipeline import validate_output_paths, write_result_json
from doki.analysis.visualization import detection_overlay
from doki.cli import AnalysisOutput
from doki.gui.helpers import outer_volume
from doki.gui.profile_editor import ProfileEditorDialog
from doki.gui.window.export import choose_export_path, confirm_overwrite

if TYPE_CHECKING:
    from doki.gui.window.main import MainWindow


class AnalysisPreviewDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("解析プレビュー（輪郭確認）")
        self.setMinimumSize(640, 480)
        screen = self.screen().availableGeometry()
        self.resize(min(1000, screen.width() - 32), min(720, screen.height() - 64))
        self._source_pixmap: QPixmap | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 14)
        layout.setSpacing(10)

        title = QLabel("輪郭・回転軸の検出結果")
        title.setObjectName("previewTitle")
        layout.addWidget(title)
        self.image_info = QLabel()
        self.image_info.setObjectName("previewSource")
        self.image_info.setTextFormat(Qt.TextFormat.PlainText)
        self.image_info.setWordWrap(True)
        layout.addWidget(self.image_info)

        frame = QFrame()
        frame.setObjectName("previewImageFrame")
        frame_layout = QVBoxLayout(frame)
        frame_layout.setContentsMargins(8, 8, 8, 8)
        self.image_label = QLabel()
        self.image_label.setObjectName("previewImage")
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.image_label.setMinimumSize(480, 320)
        frame_layout.addWidget(self.image_label, 1)
        layout.addWidget(frame, 1)

        legend = QHBoxLayout()
        legend.setSpacing(14)
        for color, text in (
            ("#50b428", "検出領域"),
            ("#ff0000", "内側輪郭"),
            ("#0000ff", "外側輪郭"),
            ("#0050ff", "回転軸"),
            ("#ffb400", "液面"),
        ):
            item = QWidget()
            item_layout = QHBoxLayout(item)
            item_layout.setContentsMargins(0, 0, 0, 0)
            item_layout.setSpacing(5)
            swatch = QLabel()
            swatch.setFixedSize(12, 12)
            swatch.setStyleSheet(
                f"background-color: {color}; border-radius: 3px;"
            )
            item_layout.addWidget(swatch)
            item_layout.addWidget(QLabel(text))
            legend.addWidget(item)
        legend.addStretch(1)
        layout.addLayout(legend)

        note = QLabel("表示専用のプレビューです。輪郭の調整は「輪郭を手動補正」から行えます。")
        note.setObjectName("previewNote")
        layout.addWidget(note)

    def set_image(self, pixmap: QPixmap, image_name: str) -> None:
        self._source_pixmap = pixmap
        self.image_info.setText(
            f"{image_name}  ・  {pixmap.width()} × {pixmap.height()} px"
        )
        self._fit_image()

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        self._fit_image()

    def _fit_image(self) -> None:
        if self._source_pixmap is None:
            return
        self.image_label.setPixmap(
            self._source_pixmap.scaled(
                self.image_label.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )


def _preview_pixmap(output: AnalysisOutput) -> QPixmap:
    result = output.result
    overlay = detection_overlay(
        output.image,
        float(result["axis_x_px"]),
        output.section,
        output.profiles,
    )
    rgb = np.ascontiguousarray(cv2.cvtColor(overlay, cv2.COLOR_BGR2RGB))
    height, width = rgb.shape[:2]
    image = QImage(
        rgb.data,
        width,
        height,
        rgb.strides[0],
        QImage.Format.Format_RGB888,
    ).copy()
    return QPixmap.fromImage(image)


def _show_analysis_preview(self: MainWindow) -> None:
    output = self.current_analysis
    if output is None:
        return

    dialog = self.preview_dialog
    if dialog is None:
        dialog = AnalysisPreviewDialog(self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.finished.connect(
            lambda _result, closed_dialog=dialog: self._preview_dialog_closed(
                closed_dialog
            )
        )
        self.preview_dialog = dialog
    dialog.set_image(_preview_pixmap(output), output.params.input_path.name)
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()


def _preview_option_changed(self: MainWindow, checked: bool) -> None:
    if not checked:
        dialog = self.preview_dialog
        self.preview_dialog = None
        if dialog is not None:
            dialog.close()


def _preview_dialog_closed(self: MainWindow, dialog: QDialog) -> None:
    if self.preview_dialog is not dialog:
        return
    self.preview_dialog = None


def _enable_result_actions(self: MainWindow, enabled: bool) -> None:
    self.save_result_action.setEnabled(enabled)
    for button in (self.preview_button, self.profile_button, *self.result_copy_buttons):
        button.setEnabled(enabled)


def save_result_as(self: MainWindow) -> None:
    """Export the displayed measurement, including edits, without rerunning analysis."""
    output = self.current_analysis
    if output is None:
        return
    suggested = output.params.json_out
    if suggested is None or suggested.suffix.lower() != ".json":
        suggested = output.params.input_path.with_name(output.params.input_path.name + ".json")
    path = choose_export_path(self, "計算結果を JSON で保存", suggested)
    if path is None:
        return
    if self.current_analysis is not output:
        self.log.appendPlainText("解析結果が変更されたため、保存を中止しました。")
        return
    try:
        if path.suffix.lower() != ".json":
            raise ValueError("保存先のファイル名は .json で終わるようにしてください。")
        validate_output_paths(replace(output.params, json_out=path), self._current_scale_path())
        write_result_json(path, output.result)
    except (OSError, ValueError) as exc:
        QMessageBox.warning(self, "JSON の保存エラー", f"計算結果を保存できませんでした。\n{path}\n{exc}")
        return
    self.log.appendPlainText(f"計算結果を保存しました: {path}")


def _refresh_result(self: MainWindow) -> None:
    output = self.current_analysis
    if output is None:
        return
    result = output.result
    path = Path(str(result["input"]))
    save_error = None
    json_skipped = False
    if output.params.json_out is not None:
        json_skipped = not confirm_overwrite(self, output.params.json_out, path)
        if self.current_analysis is not output:
            return
    if output.params.json_out and not json_skipped:
        try:
            validate_output_paths(output.params, self._current_scale_path())
            write_result_json(output.params.json_out, result)
        except (OSError, ValueError) as exc:
            save_error = f"JSON を保存できませんでした。\n{output.params.json_out}\n{exc}"
    self.last_info = {
        "title": path.stem,
        "image_name": path.name,
        "image_path": str(path),
        "result": result,
    }
    length = str(result["units"]["length"])
    if "capacity_ml" in result:
        capacity = result["capacity_ml"]
        wall = cast(float, result.get("wall_volume_ml"))
        pappus = cast(float, result.get("pappus_wall_volume_ml"))
        unit = "mL"
    else:
        capacity = result["capacity"]
        wall = result["wall_volume"]
        pappus = result["pappus_wall_volume"]
        unit = str(result["units"]["volume"])
    scale = result.get("mm_per_px")
    scale_text = (
        f"{scale:.4f} mm/px" if scale is not None else "\u672a\u6307\u5b9a (px)"
    )
    self.capacity_label.setText(f"{capacity:.2f} {unit}")
    self.wall_label.setText(f"{wall:.2f} {unit}")
    # Pixel volumes typically need several more digits than millilitres.
    values = (self.capacity_label, self.wall_label)
    compact = any(len(label.text()) > 12 for label in values)
    for label in values:
        label.setStyleSheet("font-size: 15pt;" if compact else "")
    self.details_label.setText(
        f"\u5668\u9ad8: {result['vessel_height']:.2f} {length}\n"
        f"\u53e3\u5f84: {result['mouth_diameter']:.2f} {length}\n"
        f"\u6700\u5927\u5f84: {result['maximum_diameter']:.2f} {length}\n"
        f"全外形体積: {outer_volume(result, scaled=scale is not None):.2f} {unit}\n"
        f"\u30d1\u30c3\u30d7\u30b9\u691c\u7b97: {pappus:.2f} {unit} "
        f"({result['pappus_difference_percent']:.2f}%)\n"
        f"\u9069\u7528\u30b9\u30b1\u30fc\u30eb: {scale_text}"
    )
    if self.preview_dialog is not None:
        self.preview_dialog.set_image(
            _preview_pixmap(output),
            output.params.input_path.name,
        )
    mode = self.profile_mode.itemText(self.profile_mode.findData(output.section_mode))
    log = [
        f"\u5bfe\u8c61\u30d5\u30a1\u30a4\u30eb: {path.name}",
        f"断面モード: {mode or output.section_mode}",
    ]
    self.warning_label.setVisible(bool(output.warnings))
    self.warning_label.clear()
    if output.warnings:
        self.warning_label.setText("【警告】" + "\n".join(output.warnings))
        log += ["", "\u3010\u6ce8\u610f\u30fb\u8b66\u544a\u3011"] + [
            f"\u30fb{item}" for item in output.warnings
        ]
    else:
        log.append("輪郭・回転軸の検出は正常に完了しました。")
    if json_skipped:
        log.append("JSON の上書きを中止しました。")
    if save_error:
        log.extend(["", "【JSON 未保存】", save_error])
    self.log.setPlainText("\n".join(log))
    self._enable_result_actions(True)
    if save_error:
        QMessageBox.warning(self, "JSON の保存エラー", save_error)


def _copy_last_info(
    self: MainWindow,
    formatter: Any,
    include_header: bool = False,
) -> None:
    if self.last_info is None:
        return
    try:
        text = (
            formatter(self.last_info, include_header)
            if include_header
            else formatter(self.last_info)
        )
    except (KeyError, TypeError, ValueError) as exc:
        QMessageBox.warning(self, "コピーできません", str(exc))
        return
    QApplication.clipboard().setText(text)


def _copy_text_summary(self: MainWindow) -> None:
    if self.last_info is None:
        return
    lines = [
        f"画像ファイル: {self.last_info['image_name']}",
        f"内腔容量: {self.capacity_label.text()}",
        f"器壁体積: {self.wall_label.text()}",
        self.details_label.text(),
    ]
    QApplication.clipboard().setText("\n".join(lines))


def edit_profiles(self: MainWindow) -> None:
    output = self.current_analysis
    if output is None:
        return
    current_text = self.image_edit.text().strip().strip('"')
    if not current_text or not self._same_path(
        output.params.input_path, Path(current_text)
    ):
        QMessageBox.warning(
            self,
            "画像が一致しません",
            "表示中の画像と解析結果の画像が一致しないため輪郭を編集できません。",
        )
        return
    analysis_generation = self.analysis_generation

    def generate_automatic_profiles(axis_x: float) -> Profiles:
        contour_mask = output.section.contour_mask
        if contour_mask is None:
            contour_mask = output.section.mask
        section = replace(
            output.section,
            mask=contour_mask.copy(),
            warnings=list(output.section.warnings),
        )
        return extract_profiles(
            section,
            axis_x,
            output.params.liquid_level_y,
            output.params.smooth_window,
        )

    dialog = ProfileEditorDialog(
        output.profiles,
        output.image,
        float(output.result["axis_x_px"]),
        self,
        min_component_area=output.params.min_component_area,
        adaptive_threshold=output.params.adaptive_threshold,
        original_image=output.image,
        auto_profile_generator=generate_automatic_profiles,
    )
    if dialog.exec() != QDialog.DialogCode.Accepted:
        dialog.deleteLater()
        return
    current_text = self.image_edit.text().strip().strip('"')
    if (
        self.current_analysis is not output
        or self.analysis_generation != analysis_generation
        or not current_text
        or not self._same_path(output.params.input_path, Path(current_text))
    ):
        dialog.deleteLater()
        self.log.appendPlainText("画像または解析結果が変更されたため、輪郭補正を破棄しました。")
        return
    try:
        corrected_profiles = dialog.corrected_profiles
        corrected_axis_x = dialog.axis_x
        dialog.deleteLater()
        mm_per_px = output.mm_per_px
        if output.params.vessel_height_mm is not None:
            measured_height_px = (
                corrected_profiles.bottom_y_px - corrected_profiles.top_y_px
            )
            if not math.isfinite(measured_height_px) or measured_height_px <= 0:
                raise ValueError("補正後の器高を計算できません。")
            mm_per_px = output.params.vessel_height_mm / measured_height_px
        recomputed = compute_volumes(
            corrected_profiles,
            output.section.mask,
            corrected_axis_x,
            mm_per_px,
            output.section_mode,
        )
    except (OSError, ValueError) as exc:
        QMessageBox.critical(
            self, "\u518d\u8a08\u7b97\u3067\u304d\u307e\u305b\u3093", str(exc)
        )
        return
    output.profiles = corrected_profiles
    output.params = replace(output.params, axis_x=corrected_axis_x)
    output.mm_per_px = mm_per_px
    # Reflect the accepted edit without discarding the result we just recomputed.
    with QSignalBlocker(self.axis_edit):
        self.axis_edit.setText(f"{corrected_axis_x:.2f}")
    self._update_advanced_title()
    cast(dict[str, Any], output.result).update(
        cast(dict[str, Any], recomputed),
        axis_x_px=corrected_axis_x,
        top_y_px=corrected_profiles.top_y_px,
        bottom_y_px=corrected_profiles.bottom_y_px,
    )
    correction_warning = (
        "\u65ad\u9762\u30d7\u30ed\u30d5\u30a1\u30a4\u30eb\u307e\u305f\u306f"
        "\u56de\u8ee2\u8ef8\u3092\u624b\u52d5\u88dc\u6b63\u3057\u307e\u3057\u305f\u3002"
    )
    for warning in [*corrected_profiles.warnings, correction_warning]:
        if warning not in output.warnings:
            output.warnings.append(warning)
    debug_skipped = False
    if output.params.debug_dir:
        debug_skipped = not confirm_overwrite(
            self, output.params.debug_dir, output.params.input_path, debug=True
        )
        if self.current_analysis is not output:
            return
    if output.params.debug_dir and not debug_skipped:
        try:
            validate_output_paths(output.params, self._current_scale_path())
            visualize(
                output.image,
                corrected_axis_x,
                output.section,
                output.profiles,
                mm_per_px,
                output.params.debug_dir,
            )
        except (OSError, ValueError) as exc:
            QMessageBox.warning(
                self,
                "\u30c7\u30d0\u30c3\u30b0\u51fa\u529b\u3067\u304d\u307e\u305b\u3093",
                str(exc),
            )
    self._refresh_result()
    if self.current_analysis is not output:
        return
    if debug_skipped:
        self.log.appendPlainText("デバッグ画像の上書きを中止しました。")
    if self.history:
        self.history[-1] = self._history_row(
            output.result, Path(str(output.result["input"]))
        )
        self._save_history()
