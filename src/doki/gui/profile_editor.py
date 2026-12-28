"""Manual contour editing dialog and public canvas import."""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from doki.analysis.core import Profiles, apply_profile_overrides
from doki.gui.profile_canvas import ProfileCanvas as ProfileCanvas
from doki.gui.profile_editor_history import ProfileEditorHistory

_MAX_CONTROL_POINTS = 240  # Upper bound on manually added control points per canvas.


class ProfileEditorDialog(QDialog):
    def __init__(
        self,
        profiles: Profiles,
        image: np.ndarray,
        axis_x: float,
        parent: Any,
        min_component_area: int = 5,
        adaptive_threshold: bool = False,
        original_image: np.ndarray | None = None,
        auto_profile_generator: Callable[[float], Profiles] | None = None,
    ) -> None:
        """
        ``min_component_area`` と ``adaptive_threshold`` は「ノイズ除去後の画像を表示」
        ボタンで使う（省略時は既定値 5 / 通常の二値化）。
        """
        super().__init__(parent)
        self.setWindowTitle("断面輪郭を画像上で手動補正")
        screen = self.screen().availableGeometry()
        self.resize(min(1180, screen.width() - 32), min(720, screen.height() - 64))
        self.axis_x = float(axis_x)
        self.auto_profile_generator = auto_profile_generator
        self._load_profiles(profiles)
        self._history = ProfileEditorHistory(self)
        layout = QVBoxLayout(self)
        instructions = QLabel(
            "輪郭の点や白い破線の回転軸をドラッグして調整します。「点を追加」をオンにすると、"
            "画像の左右どちらからでもクリック位置に最も近い画像の行に補正点を追加できます。"
            "Ctrl+ホイールで拡大・縮小、ホイールを押しながらドラッグで画像を移動できます。"
        )
        instructions.setWordWrap(True)
        layout.addWidget(instructions)
        point_controls = QHBoxLayout()
        self.surface_combo = QComboBox()
        self.surface_combo.addItem("内面輪郭を追加", True)
        self.surface_combo.addItem("外面輪郭を追加", False)
        self.add_points_button = QPushButton("点を追加")
        self.add_points_button.setCheckable(True)
        self.add_points_button.setToolTip("クリックした位置から軸までの距離を輪郭半径にします。")
        self.undo_button = QPushButton("元に戻す (Ctrl+Z)")
        self.redo_button = QPushButton("やり直す (Ctrl+Y)")
        self._update_history_buttons()
        self.denoise_button = QPushButton("ノイズ除去後の画像を表示")
        self.denoise_button.setCheckable(True)
        self.denoise_button.setToolTip(
            "二値化して小さなノイズを除去した画像を表示します（表示のみで、計算結果には影響しません）。"
        )
        self.auto_profile_button = QPushButton("自動輪郭を生成")
        self.auto_profile_button.setEnabled(auto_profile_generator is not None)
        self.auto_profile_button.setToolTip(
            "現在の回転軸で解析時の断面から輪郭を再抽出し、手動補正を置き換えます。"
        )
        point_controls.addWidget(QLabel("追加する輪郭:"))
        point_controls.addWidget(self.surface_combo)
        point_controls.addWidget(self.add_points_button)
        point_controls.addStretch()
        point_controls.addWidget(self.denoise_button)
        point_controls.addWidget(self.auto_profile_button)
        layout.addLayout(point_controls)
        body = QHBoxLayout()
        self.canvas = ProfileCanvas(
            original_image if original_image is not None else image,
            profiles,
            axis_x,
            self.sample_y,
            self.inner_values,
            self.outer_values,
            min_component_area=min_component_area,
            adaptive_threshold=adaptive_threshold,
        )
        self.canvas.on_drag = self._canvas_changed
        self.canvas.on_drag_end = self._commit
        self.canvas.on_axis_drag = self._axis_changed
        self.canvas.on_axis_drag_end = self._commit
        self.canvas.on_add_point = self._add_control_point
        body.addWidget(self.canvas, 1)
        self.table = QTableWidget(len(self.sample_y), 3)
        self.table.setMinimumWidth(340)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setHorizontalHeaderLabels(["画像 y", "内面半径", "外面半径"])
        self.table.verticalHeader().setDefaultSectionSize(23)
        self._populate_table()
        self.table.cellChanged.connect(self._table_changed)
        body.addWidget(self.table)
        layout.addLayout(body, 1)
        self.add_points_button.toggled.connect(self._toggle_add_points)
        self.undo_button.clicked.connect(self._undo)
        self.redo_button.clicked.connect(self._redo)
        self.denoise_button.toggled.connect(self._toggle_denoised)
        self.auto_profile_button.clicked.connect(self._generate_automatic_profiles)
        self.surface_combo.currentIndexChanged.connect(self._surface_changed)
        # セル編集中は QLineEdit 側の Ctrl+Z（文字入力の取り消し）が優先される
        self._undo_shortcut = QShortcut(QKeySequence.StandardKey.Undo, self)
        self._undo_shortcut.activated.connect(self._undo)
        self._redo_shortcut = QShortcut(self)
        self._redo_shortcut.setKeys([QKeySequence("Ctrl+Y"), QKeySequence("Ctrl+Shift+Z")])
        self._redo_shortcut.activated.connect(self._redo)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("補正して再計算")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("キャンセル")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        actions = QHBoxLayout()
        actions.addWidget(self.undo_button)
        actions.addWidget(self.redo_button)
        actions.addStretch()
        actions.addWidget(buttons)
        layout.addLayout(actions)

    def _commit(self) -> None:
        self._history.commit(self)
        self._update_history_buttons()

    def _update_history_buttons(self) -> None:
        self.undo_button.setEnabled(self._history.can_undo)
        self.redo_button.setEnabled(self._history.can_redo)

    def _undo(self) -> None:
        self._restore_history(self._history.undo)

    def _redo(self) -> None:
        self._restore_history(self._history.redo)

    def _restore_history(self, restore: Callable[[ProfileEditorDialog], bool]) -> None:
        if self.canvas.active_point is not None or self.canvas._dragging_axis:
            return
        if restore(self):
            self.canvas.set_axis_x(self.axis_x)
            self._refresh_profiles()
            self._update_history_buttons()

    # ---- 画像表示 ----

    def _toggle_denoised(self, enabled: bool) -> None:
        self.denoise_button.setText(
            "ノイズ除去前の画像に戻す" if enabled else "ノイズ除去後の画像を表示"
        )
        self.canvas.set_show_denoised(enabled)

    def _generate_automatic_profiles(self) -> None:
        if self.auto_profile_generator is None:
            return
        try:
            profiles = self.auto_profile_generator(self.axis_x)
        except ValueError as exc:
            QMessageBox.warning(self, "自動輪郭を生成できません", str(exc))
            return
        self._load_profiles(profiles)
        self._refresh_profiles()
        self._commit()

    def _load_profiles(self, profiles: Profiles) -> None:
        self.corrected_profiles = profiles
        self.baseline_y = profiles.y_px.copy()
        self.baseline_inner = profiles.r_in_px.copy()
        self.baseline_outer = profiles.r_out_px.copy()
        sample_indices = np.unique(
            np.linspace(0, len(profiles.y_px) - 1, min(40, len(profiles.y_px))).round().astype(int)
        )
        self.sample_y = profiles.y_px[sample_indices]
        self.inner_values = profiles.r_in_px[sample_indices].astype(float, copy=False)
        self.outer_values = profiles.r_out_px[sample_indices].astype(float, copy=False)
        self.original_inner_values = self.inner_values.copy()
        self.original_outer_values = self.outer_values.copy()

    @property
    def edited_inner_indices(self) -> set[int]:
        return set(np.flatnonzero(self.inner_values != self.original_inner_values).tolist())

    @property
    def edited_outer_indices(self) -> set[int]:
        return set(np.flatnonzero(self.outer_values != self.original_outer_values).tolist())

    def _profiles_for_controls(self, inner: np.ndarray, outer: np.ndarray) -> Profiles:
        # Unmoved controls anchor a zero delta on both sides of a local edit.
        corrected_inner = self.baseline_inner + np.interp(
            self.baseline_y, self.sample_y, inner - self.original_inner_values
        )
        corrected_outer = self.baseline_outer + np.interp(
            self.baseline_y, self.sample_y, outer - self.original_outer_values
        )
        return apply_profile_overrides(
            self.corrected_profiles,
            corrected_inner,
            corrected_outer,
            ["断面プロファイルを手動補正しました。"],
        )

    def _update_canvas(self) -> None:
        self.canvas.set_profiles(
            self.sample_y,
            self.inner_values,
            self.outer_values,
            preview=self._profiles_for_controls(self.inner_values, self.outer_values),
        )

    def _refresh_profiles(self) -> None:
        self._update_canvas()
        self._populate_table()

    def _table_values(self) -> tuple[np.ndarray, np.ndarray]:
        # Display rounding must not change untouched controls or dragged subpixels.
        inner, outer = self.inner_values.copy(), self.outer_values.copy()
        for row in range(len(inner)):
            for column, values in ((1, inner), (2, outer)):
                item = self.table.item(row, column)
                if item is None:
                    raise ValueError(f"{row + 1}行目の輪郭の入力欄を確認してください。")
                if item.text() != f"{values[row]:.2f}":
                    try:
                        values[row] = float(item.text())
                    except ValueError as exc:
                        raise ValueError(f"{row + 1}行目の半径は数値で入力してください。") from exc
                if not math.isfinite(values[row]) or values[row] < 0:
                    raise ValueError(f"{row + 1}行目の半径は0以上の有限の数値で入力してください。")
            # Match the minimum thickness enforced by apply_profile_overrides.
            if outer[row] < inner[row] + 0.25:
                raise ValueError(
                    f"{row + 1}行目の外面半径は内面半径より0.25 px以上大きくしてください。"
                )
        return inner, outer

    def _populate_table(self) -> None:
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.sample_y))
        for row, (y, inner, outer) in enumerate(
            zip(self.sample_y, self.inner_values, self.outer_values, strict=False)
        ):
            values = (y, inner, outer)
            for column, value in enumerate(values):
                item = QTableWidgetItem(f"{value:.2f}")
                if column == 0:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(row, column, item)
        self.table.blockSignals(False)

    def _toggle_add_points(self, enabled: bool) -> None:
        self.add_points_button.setText("点の追加を終了" if enabled else "点を追加")
        self._surface_changed()

    def _surface_changed(self, *_args: Any) -> None:
        self.canvas.set_add_mode(
            self.add_points_button.isChecked(),
            bool(self.surface_combo.currentData()),
        )

    def _add_control_point(self, y: float, radius: float, is_inner: bool) -> None:
        # The preview and volume calculation only sample the original image rows.
        # A control between rows would miss its requested radius in both.
        y = float(self.baseline_y[np.argmin(np.abs(self.baseline_y - y))])
        index = int(np.searchsorted(self.sample_y, y))
        if index == len(self.sample_y) or self.sample_y[index] != y:
            if len(self.sample_y) >= _MAX_CONTROL_POINTS:
                QMessageBox.information(
                    self,
                    "点数の上限",
                    f"手動補正点は{_MAX_CONTROL_POINTS}点まで追加できます。",
                )
                return
            new_y = np.insert(self.sample_y, index, y)
            baseline_inner_at_y = float(np.interp(y, self.baseline_y, self.baseline_inner))
            baseline_outer_at_y = float(np.interp(y, self.baseline_y, self.baseline_outer))
            # Preserve the other surface's interpolated correction when splitting a span.
            self.inner_values = np.insert(
                self.inner_values,
                index,
                baseline_inner_at_y
                + np.interp(y, self.sample_y, self.inner_values - self.original_inner_values),
            )
            self.outer_values = np.insert(
                self.outer_values,
                index,
                baseline_outer_at_y
                + np.interp(y, self.sample_y, self.outer_values - self.original_outer_values),
            )
            self.original_inner_values = np.insert(
                self.original_inner_values, index, baseline_inner_at_y
            )
            self.original_outer_values = np.insert(
                self.original_outer_values, index, baseline_outer_at_y
            )
            self.sample_y = new_y
        if is_inner:
            self.inner_values[index] = min(radius, self.outer_values[index] - 0.25)
        else:
            self.outer_values[index] = max(radius, self.inner_values[index] + 0.25)
        self._refresh_profiles()
        self._commit()

    def _table_changed(self, _row: int, _column: int) -> None:
        try:
            inner, outer = self._table_values()
        except (ValueError, AttributeError):
            return
        self.inner_values, self.outer_values = inner, outer
        self._update_canvas()
        self._commit()

    def _canvas_changed(self, inner: np.ndarray, outer: np.ndarray) -> None:
        self.table.blockSignals(True)
        for row, (inner_value, outer_value) in enumerate(zip(inner, outer, strict=False)):
            inner_item = self.table.item(row, 1)
            outer_item = self.table.item(row, 2)
            if inner_item is not None:
                inner_item.setText(f"{inner_value:.2f}")
            if outer_item is not None:
                outer_item.setText(f"{outer_value:.2f}")
        self.table.blockSignals(False)
        self.inner_values, self.outer_values = inner, outer
        self._update_canvas()

    def _axis_changed(self, axis_x: float) -> None:
        self.axis_x = axis_x

    def accept(self) -> None:
        try:
            inner, outer = self._table_values()
            self.corrected_profiles = self._profiles_for_controls(inner, outer)
        except (ValueError, TypeError) as exc:
            QMessageBox.warning(self, "入力を確認してください", str(exc))
            return
        super().accept()
