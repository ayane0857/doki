"""Main pottery volume application window."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtGui import QAction, QKeyEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressDialog,
    QPushButton,
    QSpinBox,
)

from doki import windows_package
from doki.cli import AnalysisOutput
from doki.gui.helpers import (
    Info,
)
from doki.gui.window import analysis as _analysis
from doki.gui.window import history as _history
from doki.gui.window import inputs as _inputs
from doki.gui.window import layout as _layout
from doki.gui.window import results as _results
from doki.gui.window import updates as _updates
from doki.gui.window.history import HISTORY_HEADERS as HISTORY_HEADERS
from doki.gui.window.history import HistoryTable as HistoryTable
from doki.gui.window.inputs import IMAGE_FILTERS as IMAGE_FILTERS
from doki.gui.workers import (
    AnalysisWorker,
    PairWorker,
    ScaleWorker,
    SetupDownloadWorker,
    UpdateCheckWorker,
)
from doki.scale.calibration import (
    ScaleBarCandidate,
    ScaleTextCandidate,
)


class MainWindow(QMainWindow):
    history_appended = Signal()
    image_edit: QLineEdit
    scale_image_edit: QLineEdit
    scale_form: QFormLayout
    scale_mode: QComboBox
    keep_scale: QCheckBox
    scale_notice: QLabel
    direct_edit: QLineEdit
    bar_px_edit: QLineEdit
    points_edit: QLineEdit
    known_mm_edit: QLineEdit
    height_edit: QLineEdit
    auto_scale_button: QPushButton
    axis_edit: QLineEdit
    crop_edit: QLineEdit
    liquid_edit: QLineEdit
    kernel_spin: QSpinBox
    area_spin: QSpinBox
    smooth_spin: QSpinBox
    profile_mode: QComboBox
    adaptive: QCheckBox
    advanced: QGroupBox
    debug_enabled: QCheckBox
    debug_edit: QLineEdit
    json_edit: QLineEdit
    capacity_label: QLabel
    wall_label: QLabel
    details_label: QLabel
    warning_label: QLabel
    preview_checkbox: QCheckBox
    preview_dialog: _results.AnalysisPreviewDialog | None
    log: QPlainTextEdit
    calculate_button: QPushButton
    preview_button: QPushButton
    profile_button: QPushButton
    result_copy_buttons: list[QPushButton]
    save_result_action: QAction
    theme_actions: dict[str, QAction]
    dark_mode_action: QAction
    check_updates_action: QAction
    automatic_updates_action: QAction

    def __init__(
        self,
        initial: str | Path | None,
        *,
        build_version: str = "dev",
        build_commit: str = "dev",
    ) -> None:
        super().__init__()
        self.build_version = build_version
        self.build_commit = build_commit
        self.self_updates_enabled = windows_package.self_updates_allowed()
        title_version = f"v{build_version}" if build_version != "dev" else "開発版"
        self.setWindowTitle(f"DOSSOK — 土器体積・容量推定 ({title_version})")
        screen = self.screen().availableGeometry()
        self.resize(min(1100, screen.width() - 32), min(700, screen.height() - 64))
        self.setAcceptDrops(True)
        self.last_info: Info | None = None
        self.history: list[dict[str, str]] = []
        self.worker_thread: AnalysisWorker | None = None
        self.scale_thread: ScaleWorker | None = None
        self.pair_thread: PairWorker | None = None
        self.update_check_thread: UpdateCheckWorker | None = None
        self.update_download_thread: SetupDownloadWorker | None = None
        self.update_progress_dialog: QProgressDialog | None = None
        self._pending_setup_installer_path: Path | None = None
        self._update_check_manual = False
        self._pending_installer_directory: Path | None = None
        self._settings = QSettings()
        self.preview_dialog = None
        self._confirmed_image: Path | None = None
        self.analysis_generation = 0
        self.scale_generation = 0
        self.pair_generation = 0
        self._auto_apply_scale = True
        self._auto_apply_pair_scale = True
        self.scale_labels: list[ScaleTextCandidate] = []
        self.scale_bars: list[ScaleBarCandidate] = []
        self.scale_applied_label: ScaleTextCandidate | None = None
        self.scale_applied_bar: ScaleBarCandidate | None = None
        self.scale_applied_path: Path | None = None
        self.scale_applied_points: (
            tuple[tuple[float, float], tuple[float, float]] | None
        ) = None
        self.scale_detection_path: Path | None = None
        self.current_analysis: AnalysisOutput | None = None
        self._build_file_menu()
        self._build_ui()
        self._build_view_menu()
        self._load_history()
        self.history_appended.connect(self._save_history)
        if initial:
            self.image_edit.setText(str(initial))
            self._confirm_image()

    # Bind the extracted handlers to this QObject for Qt signal delivery.
    _build_ui = _layout._build_ui
    _build_file_menu = _layout._build_file_menu
    _build_view_menu = _layout._build_view_menu
    _set_theme = _layout._set_theme
    _path_row = _layout._path_row
    _update_advanced_title = _layout._update_advanced_title
    _reset_advanced = _layout._reset_advanced

    check_updates_on_startup = _updates.check_updates_on_startup
    check_for_updates_manually = _updates.check_for_updates_manually
    _start_update_check = _updates._start_update_check
    _clear_update_check_worker = _updates._clear_update_check_worker
    _update_check_finished = _updates._update_check_finished
    _update_check_failed = _updates._update_check_failed
    _show_update_available = _updates._show_update_available
    _download_update_setup = _updates._download_update_setup
    _update_download_progress = _updates._update_download_progress
    _finish_update_download_dialog = _updates._finish_update_download_dialog
    _clear_update_download_worker = _updates._clear_update_download_worker
    _update_download_ready = _updates._update_download_ready
    _finish_update_download_thread = _updates._finish_update_download_thread
    _update_download_finished = _updates._update_download_finished
    _update_download_failed = _updates._update_download_failed
    _update_download_cancelled = _updates._update_download_cancelled
    _remove_pending_installer = _updates._remove_pending_installer

    _update_scale_fields = _inputs._update_scale_fields
    _confirm_image = _inputs._confirm_image
    _default_debug_path = _inputs._default_debug_path
    _show_scale_notice = _inputs._show_scale_notice
    browse_image = _inputs.browse_image
    browse_scale = _inputs.browse_scale
    preview = _inputs.preview
    dragEnterEvent = _inputs.dragEnterEvent
    dropEvent = _inputs.dropEvent
    _start_background_worker = _inputs._start_background_worker
    _clear_background_worker = _inputs._clear_background_worker
    _analysis_input_changed = _inputs._analysis_input_changed
    _analysis_settings_changed = _inputs._analysis_settings_changed
    _scale_settings_changed = _inputs._scale_settings_changed
    _scale_input_changed = _inputs._scale_input_changed
    _current_scale_path = _inputs._current_scale_path
    _start_pair_worker = _inputs._start_pair_worker
    _pair_finished = _inputs._pair_finished
    _pair_failed = _inputs._pair_failed
    auto_scale = _inputs.auto_scale
    _scale_finished = _inputs._scale_finished
    _scale_failed = _inputs._scale_failed
    _apply_scale_result = _inputs._apply_scale_result
    measure_scale = _inputs.measure_scale

    _optional_float = _analysis._optional_float
    _analysis_params = _analysis._analysis_params
    calculate = _analysis.calculate
    _clear_analysis_worker = _analysis._clear_analysis_worker
    _analysis_failed = _analysis._analysis_failed
    _analysis_finished = _analysis._analysis_finished

    _refresh_result = _results._refresh_result
    _enable_result_actions = _results._enable_result_actions
    save_result_as = _results.save_result_as
    _show_analysis_preview = _results._show_analysis_preview
    _preview_option_changed = _results._preview_option_changed
    _preview_dialog_closed = _results._preview_dialog_closed
    _copy_last_info = _results._copy_last_info
    _copy_text_summary = _results._copy_text_summary
    edit_profiles = _results.edit_profiles

    _history_row = _history._history_row
    _load_history = _history._load_history
    _save_history = _history._save_history
    show_history = _history.show_history
    show_license = _history.show_license

    @staticmethod
    def _same_path(path_a: Path, path_b: Path) -> bool:
        return path_a.resolve() == path_b.resolve()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        # Let focused editors commit their value before handling an unconsumed Enter.
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and event.modifiers() in (
            Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.KeypadModifier,
        ):
            if not event.isAutoRepeat():
                self.calculate_button.click()
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event: Any) -> None:
        workers = (
            self.worker_thread,
            self.scale_thread,
            self.pair_thread,
            self.update_check_thread,
            self.update_download_thread,
        )
        if any(thread is not None and thread.isRunning() for thread in workers):
            message = "処理が終わってからウィンドウを閉じてください。"
            if self.update_download_thread is not None:
                message += "更新プログラムのダウンロードはキャンセルできます。"
            QMessageBox.information(self, "処理中です", message)
            event.ignore()
            return
        event.accept()
