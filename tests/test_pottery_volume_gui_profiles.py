from __future__ import annotations

import numpy as np
import pytest
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from doki.analysis.core import Profiles
from doki.gui.profile_editor import ProfileEditorDialog
from doki.gui.style import LIGHT_STYLESHEET


@pytest.fixture
def editor(qt_app: QApplication):
    image = np.full((200, 180), 255, dtype=np.uint8)
    y = np.arange(20.0, 181.0)
    profiles = Profiles(y, np.full(y.size, 24), np.full(y.size, 40), 20, 180, 20)
    dialog = ProfileEditorDialog(profiles, image, 90, None)
    try:
        yield dialog
    finally:
        dialog.close()
        dialog.deleteLater()
        qt_app.sendPostedEvents(dialog, QEvent.Type.DeferredDelete)


def test_added_point_snaps_to_a_row_used_for_integration(editor):
    # Zoomed clicks can fall between two rows used to compute the volume.
    editor._add_control_point(26.4, 38.0, True)
    assert editor.sample_y[2] == 26
    assert editor.canvas.preview.r_in_px[6] == pytest.approx(38.0)
    editor.accept()
    assert editor.corrected_profiles.r_in_px[6] == pytest.approx(38.0)


def test_can_adjust_existing_point_at_control_limit(editor, monkeypatch):
    from doki.gui import profile_editor

    monkeypatch.setattr(profile_editor, "_MAX_CONTROL_POINTS", len(editor.sample_y))
    monkeypatch.setattr(profile_editor.QMessageBox, "information", lambda *_: None)
    editor._add_control_point(24.1, 32.0, True)
    assert editor.inner_values[1] == pytest.approx(32.0)
    editor._add_control_point(26.0, 31.0, True)
    assert len(editor.sample_y) == profile_editor._MAX_CONTROL_POINTS


@pytest.mark.parametrize("value", ["39.9", "-1", "abc", "nan", "inf"])
def test_invalid_radius_does_not_change_preview_or_allow_confirmation(editor, monkeypatch, value):
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _, title, text: warnings.append(text))
    editor.table.item(0, 1).setText(value)
    assert editor.canvas.preview.r_in_px[0] == 24
    assert editor.canvas.preview.r_out_px[0] == 40
    editor.accept()
    assert editor.result() != QDialog.DialogCode.Accepted
    assert len(warnings) == 1
    assert "1行目" in warnings[0]
    if value == "39.9":
        assert "0.25" in warnings[0]

    editor.table.item(0, 1).setText("39.75")
    editor.accept()
    assert editor.result() == QDialog.DialogCode.Accepted
    assert editor.corrected_profiles.r_in_px[0] == 39.75
    assert editor.corrected_profiles.r_out_px[0] == 40


def test_editor_fits_a_small_display_with_all_controls_visible(editor, qt_app):
    editor.setStyleSheet(LIGHT_STYLESHEET)
    editor.resize(800, 600)
    editor.show()
    qt_app.processEvents()
    editor.add_points_button.click()
    editor.denoise_button.click()
    qt_app.processEvents()

    assert editor.width() <= 800
    assert editor.height() <= 600
    assert editor.rect().contains(editor.table.geometry())
    assert editor.rect().contains(editor.canvas.geometry())
    assert not editor.table.geometry().intersects(editor.canvas.geometry())


def test_axis_has_visible_contrast_on_white_drawings(editor, qt_app):
    editor.show()
    qt_app.processEvents()
    canvas = editor.canvas
    rendered = canvas.grab().toImage()
    center = canvas._screen(0, 100)
    ratio = rendered.devicePixelRatio()
    x = round(round(center.x()) * ratio)
    y = round(center.y() * ratio)
    values = [rendered.pixelColor(x, y + dy).lightness() for dy in range(round(12 * ratio))]
    assert min(values) < 160
    assert max(values) > 230


def test_redo_restores_added_point_and_new_edits_discard_redo(editor, qt_app):
    editor.show()
    qt_app.processEvents()
    assert not editor.redo_button.isEnabled()
    editor._add_control_point(26.0, 30.0, True)
    editor.table.item(2, 2).setText("45")

    editor.undo_button.click()
    assert editor.canvas.preview.r_out_px[6] == 40
    assert editor.redo_button.isEnabled()
    editor.undo_button.click()
    assert not editor.undo_button.isEnabled()
    assert editor.table.rowCount() == 40

    QTest.keyClick(editor, Qt.Key.Key_Y, Qt.KeyboardModifier.ControlModifier)
    assert editor.table.rowCount() == 41
    assert editor.table.item(2, 1).text() == "30.00"
    editor.redo_button.click()
    assert editor.canvas.preview.r_out_px[6] == 45
    assert not editor.redo_button.isEnabled()

    editor.undo_button.click()
    editor.table.item(2, 2).setText("43")
    assert not editor.redo_button.isEnabled()
    editor.accept()
    assert editor.corrected_profiles.r_in_px[6] == 30
    assert editor.corrected_profiles.r_out_px[6] == 43


def test_rotation_axis_can_be_dragged_and_undone(qt_app: QApplication) -> None:
    image = np.full((100, 100), 255, dtype=np.uint8)
    y_px = np.arange(20.0, 81.0)
    profiles = Profiles(
        y_px=y_px,
        r_in_px=np.full(len(y_px), 8.0),
        r_out_px=np.full(len(y_px), 20.0),
        top_y_px=20.0,
        bottom_y_px=80.0,
        liquid_y_px=20.0,
    )
    dialog = ProfileEditorDialog(profiles, image, 30.0, None)
    dialog.show()
    qt_app.processEvents()

    canvas = dialog.canvas
    axis_screen_x = canvas.offset_x + (canvas.axis_x - canvas.crop_x) * canvas.scale
    start = QPoint(round(axis_screen_x), 0)
    end = QPoint(start.x() + 10, start.y())
    QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(canvas, end)
    QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=end)

    assert dialog.axis_x == pytest.approx(40.0)
    assert dialog.undo_button.isEnabled()
    dialog._undo()
    assert dialog.axis_x == pytest.approx(30.0)
    assert canvas.axis_x == pytest.approx(30.0)
    dialog.redo_button.click()
    assert dialog.axis_x == pytest.approx(40.0)
    assert canvas.axis_x == pytest.approx(40.0)
    assert not dialog.redo_button.isEnabled()
    dialog.close()


def test_control_point_hit_takes_priority_over_rotation_axis(qt_app: QApplication) -> None:
    image = np.full((100, 100), 255, dtype=np.uint8)
    y_px = np.arange(20.0, 81.0)
    profiles = Profiles(
        y_px=y_px,
        r_in_px=np.full(len(y_px), 8.0),
        r_out_px=np.full(len(y_px), 20.0),
        top_y_px=20.0,
        bottom_y_px=80.0,
        liquid_y_px=20.0,
    )
    dialog = ProfileEditorDialog(profiles, image, 30.0, None)
    dialog.show()
    qt_app.processEvents()

    canvas = dialog.canvas
    canvas.scale = 1.0
    point = canvas._screen(8.0, 50.0, 1.0)
    axis_screen_x = canvas.offset_x + (canvas.axis_x - canvas.crop_x) * canvas.scale
    assert abs(point.x() - axis_screen_x) <= 10

    QTest.mousePress(
        canvas, Qt.MouseButton.LeftButton, pos=QPoint(round(point.x()), round(point.y()))
    )

    assert canvas.active_point is not None
    assert not canvas._dragging_axis
    QTest.mouseRelease(
        canvas, Qt.MouseButton.LeftButton, pos=QPoint(round(point.x()), round(point.y()))
    )
    dialog.close()


def test_add_mode_accepts_points_near_rotation_axis(qt_app: QApplication) -> None:
    image = np.full((100, 100), 255, dtype=np.uint8)
    y_px = np.arange(20.0, 81.0)
    profiles = Profiles(
        y_px=y_px,
        r_in_px=np.full(len(y_px), 8.0),
        r_out_px=np.full(len(y_px), 20.0),
        top_y_px=20.0,
        bottom_y_px=80.0,
        liquid_y_px=20.0,
    )
    dialog = ProfileEditorDialog(profiles, image, 30.0, None)
    dialog.show()
    qt_app.processEvents()

    canvas = dialog.canvas
    canvas.scale = 1.0
    canvas.set_add_mode(True, True)
    added: list[tuple[float, float, bool]] = []
    canvas.on_add_point = lambda y, radius, inner: added.append((y, radius, inner))
    point = canvas._screen(5.0, 50.0, 1.0)

    QTest.mouseClick(
        canvas, Qt.MouseButton.LeftButton, pos=QPoint(round(point.x()), round(point.y()))
    )

    assert added == [(50.0, 5.0, True)]
    assert not canvas._dragging_axis
    dialog.close()


def test_auto_profile_button_replaces_edits_and_can_be_undone(
    qt_app: QApplication,
) -> None:
    image = np.full((100, 100), 255, dtype=np.uint8)
    y_px = np.arange(20.0, 81.0)
    profiles = Profiles(
        y_px=y_px,
        r_in_px=np.full(len(y_px), 8.0),
        r_out_px=np.full(len(y_px), 20.0),
        top_y_px=20.0,
        bottom_y_px=80.0,
        liquid_y_px=20.0,
    )
    generated_axes: list[float] = []

    def generate(axis_x: float) -> Profiles:
        generated_axes.append(axis_x)
        return Profiles(
            y_px=y_px,
            r_in_px=np.full(len(y_px), 6.0),
            r_out_px=np.full(len(y_px), 18.0),
            top_y_px=20.0,
            bottom_y_px=80.0,
            liquid_y_px=20.0,
        )

    dialog = ProfileEditorDialog(
        profiles,
        image,
        30.0,
        None,
        auto_profile_generator=generate,
    )
    dialog.table.item(0, 1).setText("10.00")
    assert dialog.edited_inner_indices

    dialog.auto_profile_button.click()

    assert generated_axes == [30.0]
    assert dialog.baseline_inner[0] == pytest.approx(6.0)
    assert dialog.inner_values[0] == pytest.approx(6.0)
    assert dialog.canvas.preview.r_in_px[0] == pytest.approx(6.0)
    assert not dialog.edited_inner_indices
    dialog._undo()
    assert dialog.baseline_inner[0] == pytest.approx(8.0)
    assert dialog.inner_values[0] == pytest.approx(10.0)
    assert dialog.canvas.preview.r_in_px[0] == pytest.approx(10.0)
    dialog.redo_button.click()
    assert dialog.baseline_inner[0] == pytest.approx(6.0)
    assert dialog.canvas.preview.r_in_px[0] == pytest.approx(6.0)
    assert generated_axes == [30.0]
    dialog.close()


@pytest.mark.parametrize("edit", ["table", "drag", "insert"])
def test_editing_one_radius_preserves_other_controls_and_precision(qt_app, edit):
    image = np.full((200, 180), 255, dtype=np.uint8)
    y = np.arange(20.0, 181.0)
    inner = np.full(y.size, 24.0)
    outer = 33.12345 + np.sin(y)
    profiles = Profiles(y, inner, outer, 20, 180, 20)
    dialog = ProfileEditorDialog(profiles, image, 90, None)
    try:
        if edit == "table":
            dialog.table.item(20, 1).setText("26.00")
        elif edit == "drag":
            dialog.show()
            qt_app.processEvents()
            canvas = dialog.canvas
            start = canvas._screen(24, dialog.sample_y[20]).toPoint()
            end = start + QPoint(2, 0)
            QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=start)
            QTest.mouseMove(canvas, end)
            QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=end)
        else:
            dialog._add_control_point(100, 26, True)
        assert dialog.edited_inner_indices == {20}
        assert not dialog.edited_outer_indices
        preview = dialog.canvas.preview
        assert preview is not None
        np.testing.assert_array_equal(preview.y_px, y)
        dialog.accept()
        corrected = dialog.corrected_profiles
        np.testing.assert_array_equal(preview.r_in_px, corrected.r_in_px)
        np.testing.assert_array_equal(preview.r_out_px, corrected.r_out_px)
        assert corrected.r_in_px[int(dialog.sample_y[20] - 20)] == pytest.approx(26)
        np.testing.assert_allclose(
            np.interp(dialog.sample_y, y, corrected.r_in_px), dialog.canvas.inner
        )
        np.testing.assert_array_equal(corrected.r_out_px, outer)
    finally:
        dialog.close()
        dialog.deleteLater()
