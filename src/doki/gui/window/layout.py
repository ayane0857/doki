"""Main window layout and theme controls."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from doki.gui.helpers import (
    build_tsv_row,
    build_tsv_table,
)

if TYPE_CHECKING:
    from doki.gui.window.main import MainWindow


DEFAULT_KERNEL = 3
DEFAULT_AREA = 5
DEFAULT_SMOOTH = 5


def _notice_label() -> QLabel:
    label = QLabel()
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setStyleSheet(
        "font-weight: bold; background-color: rgba(225, 145, 0, 36); "
        "border: 1px solid #be821f; border-radius: 4px; padding: 5px;"
    )
    label.hide()
    return label


def _update_advanced_title(self: MainWindow) -> None:
    changed = (
        any(field.text().strip() for field in (
            self.axis_edit, self.crop_edit, self.liquid_edit, self.json_edit,
        ))
        or self.debug_enabled.isChecked()
        or self.debug_edit.text() != self._default_debug_path()
        or self.kernel_spin.value() != DEFAULT_KERNEL
        or self.area_spin.value() != DEFAULT_AREA
        or self.smooth_spin.value() != DEFAULT_SMOOTH
        or self.profile_mode.currentData() != "auto"
        or self.adaptive.isChecked()
        or self.preview_checkbox.isChecked()
    )
    folded_change = changed and not self.advanced.isChecked()
    self.advanced.setTitle("詳細設定(変更あり)" if folded_change else "詳細設定")


def _reset_advanced(self: MainWindow) -> None:
    for field in (self.axis_edit, self.crop_edit, self.liquid_edit, self.json_edit):
        field.clear()
    self.kernel_spin.setValue(DEFAULT_KERNEL)
    self.area_spin.setValue(DEFAULT_AREA)
    self.smooth_spin.setValue(DEFAULT_SMOOTH)
    self.profile_mode.setCurrentIndex(0)
    self.adaptive.setChecked(False)
    self.preview_checkbox.setChecked(False)
    self.debug_enabled.setChecked(False)
    self.debug_edit.setText(self._default_debug_path())


def _build_ui(self: MainWindow) -> None:
    central = QWidget()
    self.setCentralWidget(central)
    outer = QVBoxLayout(central)
    outer.setContentsMargins(12, 12, 12, 12)
    outer.setSpacing(10)
    splitter = QSplitter(Qt.Orientation.Horizontal)
    splitter.setChildrenCollapsible(False)
    outer.addWidget(splitter, 1)

    # Left: inputs
    left = QWidget()
    left_layout = QVBoxLayout(left)
    left_layout.setContentsMargins(0, 0, 6, 0)
    left_layout.setSpacing(6)

    files = QGroupBox("画像")
    file_form = QFormLayout(files)
    self.image_edit = QLineEdit()
    self.image_edit.textChanged.connect(self._analysis_input_changed)
    self.image_edit.editingFinished.connect(self._confirm_image)
    file_form.addRow(
        "土器実測図", self._path_row(self.image_edit, self.browse_image, "土器画像")
    )
    self.scale_image_edit = QLineEdit()
    self.scale_image_edit.setPlaceholderText("別の画像がある場合のみ")
    self.scale_image_edit.textChanged.connect(self._scale_input_changed)
    file_form.addRow(
        "目盛り画像",
        self._path_row(self.scale_image_edit, self.browse_scale, "目盛り画像"),
    )
    left_layout.addWidget(files)

    scale = QGroupBox("スケール")
    form = QFormLayout(scale)
    self.scale_form = form
    self.scale_mode = QComboBox()
    self.scale_mode.addItems(
        [
            "px（スケール未指定）",
            "mm/px を直接指定",
            "スケール線の px と mm",
            "2点座標と既知 mm",
            "器高から換算",
        ]
    )
    self.direct_edit = QLineEdit()
    self.bar_px_edit = QLineEdit()
    self.points_edit = QLineEdit()
    self.points_edit.setPlaceholderText("x0,y0,x1,y1")
    self.known_mm_edit = QLineEdit()
    self.height_edit = QLineEdit()
    self.scale_mode.currentTextChanged.connect(self._update_scale_fields)
    form.addRow("指定方法", self.scale_mode)
    form.addRow("mm/px", self.direct_edit)
    form.addRow("線長 (px)", self.bar_px_edit)
    form.addRow("2点座標", self.points_edit)
    form.addRow("実寸 (mm)", self.known_mm_edit)
    form.addRow("器高 (mm)", self.height_edit)
    self.keep_scale = QCheckBox("スケールを引き継ぐ")
    self.keep_scale.setToolTip("別の土器画像を選んでも、指定方法と入力した数値を残します。")
    form.addRow(self.keep_scale)
    scale_buttons = QHBoxLayout()
    measure = QPushButton("目盛りを確認・手動修正…")
    measure.clicked.connect(self.measure_scale)
    auto = QPushButton("画像から自動設定…")
    self.auto_scale_button = auto
    auto.clicked.connect(self.auto_scale)
    scale_buttons.addWidget(measure)
    scale_buttons.addWidget(auto)
    form.addRow(scale_buttons)
    self.scale_notice = _notice_label()
    form.addRow(self.scale_notice)
    left_layout.addWidget(scale)

    # Advanced settings: a checkable box that stays folded until ticked.
    self.axis_edit = QLineEdit()
    self.crop_edit = QLineEdit()
    self.liquid_edit = QLineEdit()
    self.kernel_spin = QSpinBox()
    self.kernel_spin.setRange(1, 999)
    self.kernel_spin.setValue(DEFAULT_KERNEL)
    self.area_spin = QSpinBox()
    self.area_spin.setRange(1, 999999)
    self.area_spin.setValue(DEFAULT_AREA)
    self.smooth_spin = QSpinBox()
    self.smooth_spin.setRange(0, 999)
    self.smooth_spin.setValue(DEFAULT_SMOOTH)
    self.profile_mode = QComboBox()
    self.profile_mode.addItem("自動判別", "auto")
    self.profile_mode.addItem("塗りつぶし断面", "filled")
    self.profile_mode.addItem("線画の輪郭", "lines")
    self.adaptive = QCheckBox("適応的二値化")
    self.adaptive.setToolTip("明るさにむらがある画像で、場所ごとに白黒の境界を調整します。")
    self.debug_enabled = QCheckBox("デバッグ画像を保存")
    self.debug_enabled.setToolTip("検出領域、輪郭の重ね合わせ画像とグラフを保存します。")
    self.debug_edit = QLineEdit()
    self.debug_edit.setEnabled(False)
    self.debug_enabled.toggled.connect(self.debug_edit.setEnabled)
    self.json_edit = QLineEdit()
    advanced = QGroupBox("詳細設定")
    self.advanced = advanced
    advanced.setCheckable(True)
    advanced.setChecked(False)
    advanced_body = QWidget()
    advanced_form = QFormLayout(advanced_body)
    advanced_form.setContentsMargins(0, 0, 0, 0)
    for label, widget, hint in (
        ("回転軸 x", self.axis_edit, "画像左端からの距離（px）。空欄なら自動検出します。"),
        ("切り出し x0,y0,x1,y1", self.crop_edit, "左上と右下の座標を半角カンマで区切ります。"),
        ("液面 y", self.liquid_edit, "画像上端からの距離（px）。空欄なら口縁まで満たします。"),
        ("閉処理カーネル", self.kernel_spin, "線の途切れをつなぐ範囲（px）です。"),
        ("最小成分面積", self.area_spin, "指定した面積（画素数）より小さい点や汚れを除きます。"),
        ("平滑化窓", self.smooth_spin, "輪郭をならす幅（奇数の px）。0 で無効にします。"),
        ("断面モード", self.profile_mode, "図の描き方に合わせて断面の検出方法を選びます。"),
        ("JSON出力先", self.json_edit, "計算ごとに保存するファイル名です。空欄なら保存しません。"),
    ):
        widget.setToolTip(hint)
        advanced_form.addRow(label, widget)
    advanced_form.addRow("", self.adaptive)
    advanced_form.addRow(self.debug_enabled)
    self.debug_edit.setToolTip("デバッグ画像の保存フォルダーです。土器画像ごとに切り替わります。")
    advanced_form.addRow("デバッグ出力先", self.debug_edit)
    self.preview_checkbox = QCheckBox("計算後に輪郭確認プレビューを表示")
    advanced_form.addRow(self.preview_checkbox)
    reset = QPushButton("既定値に戻す")
    reset.clicked.connect(self._reset_advanced)
    advanced_form.addRow(reset)
    advanced_layout = QVBoxLayout(advanced)
    advanced_layout.addWidget(advanced_body)
    advanced_body.setVisible(False)
    advanced.toggled.connect(advanced_body.setVisible)
    advanced.toggled.connect(self._update_advanced_title)
    left_layout.addWidget(advanced)
    left_layout.addStretch()
    left_scroll = QScrollArea()
    left_scroll.setWidgetResizable(True)
    left_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
    left_scroll.setWidget(left)
    splitter.addWidget(left_scroll)

    # Right: results and log
    right = QWidget()
    right_layout = QVBoxLayout(right)
    right_layout.setContentsMargins(6, 0, 0, 0)
    right_layout.setSpacing(6)
    result_box = QGroupBox("推定結果")
    result_grid = QGridLayout(result_box)
    self.capacity_label = QLabel("—")
    self.wall_label = QLabel("—")
    self.details_label = QLabel(
        "器高: —\n口径: —\n最大径: —\n全外形体積: —\nパップス検算: —\n適用スケール: —"
    )
    self.details_label.setObjectName("details")
    for widget in (self.capacity_label, self.wall_label):
        widget.setObjectName("bigValue")
        widget.setWordWrap(True)
        widget.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    self.details_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    self.details_label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
    for column, text in enumerate(("内腔容量", "器壁体積")):
        caption = QLabel(text)
        caption.setObjectName("caption")
        result_grid.addWidget(caption, 0, column)
    result_grid.addWidget(self.capacity_label, 1, 0)
    result_grid.addWidget(self.wall_label, 1, 1)
    result_grid.addWidget(self.details_label, 2, 0, 1, 2)
    pappus_note = QLabel("パップス検算は同じ輪郭を使うため、輪郭検出の正しさは検証できません。")
    pappus_note.setObjectName("caption")
    pappus_note.setWordWrap(True)
    result_grid.addWidget(pappus_note, 3, 0, 1, 2)
    self.warning_label = _notice_label()
    result_grid.addWidget(self.warning_label, 4, 0, 1, 2)
    self.result_copy_buttons = []
    copy_actions = (
        ("TSV行をコピー", lambda: self._copy_last_info(build_tsv_row)),
        ("見出し付きTSV行", lambda: self._copy_last_info(build_tsv_row, True)),
        ("縦テーブルをコピー", lambda: self._copy_last_info(build_tsv_table)),
        ("テキスト要約をコピー", self._copy_text_summary),
    )
    for index, (text, callback) in enumerate(copy_actions):
        button = QPushButton(text)
        button.clicked.connect(callback)
        result_grid.addWidget(button, 5 + index // 2, index % 2)
        self.result_copy_buttons.append(button)
    result_grid.setColumnStretch(0, 1)
    result_grid.setColumnStretch(1, 1)
    right_layout.addWidget(result_box)
    self.preview_checkbox.toggled.connect(self._preview_option_changed)
    self.preview_checkbox.toggled.connect(self._update_advanced_title)
    log_box = QGroupBox("ログ・注意メッセージ")
    log_layout = QVBoxLayout(log_box)
    self.log = QPlainTextEdit()
    self.log.setReadOnly(True)
    log_layout.addWidget(self.log)
    right_layout.addWidget(log_box, 1)
    splitter.addWidget(right)
    splitter.setSizes([500, 540])

    action = QHBoxLayout()
    self.calculate_button = QPushButton("体積・容量を計算する (Enter)")
    self.calculate_button.setObjectName("primaryAction")
    self.calculate_button.setDefault(True)
    self.calculate_button.clicked.connect(self.calculate)
    action.addWidget(self.calculate_button, 1)
    self.preview_button = QPushButton("輪郭プレビュー")
    self.preview_button.clicked.connect(self._show_analysis_preview)
    action.addWidget(self.preview_button)
    self.profile_button = QPushButton("輪郭を手動補正")
    self.profile_button.clicked.connect(self.edit_profiles)
    action.addWidget(self.profile_button)
    self._enable_result_actions(False)
    for text, callback in (
        ("測定履歴", self.show_history),
        ("各種表記", self.show_license),
    ):
        button = QPushButton(text)
        button.clicked.connect(callback)
        action.addWidget(button)
    outer.addLayout(action)
    self._update_scale_fields(self.scale_mode.currentText())
    for field in (
        self.direct_edit, self.bar_px_edit, self.points_edit, self.known_mm_edit,
        self.height_edit,
    ):
        field.textChanged.connect(self._scale_settings_changed)
    self.scale_mode.currentTextChanged.connect(self._scale_settings_changed)
    for field in (
        self.axis_edit, self.crop_edit, self.liquid_edit, self.debug_edit, self.json_edit,
    ):
        field.textChanged.connect(self._analysis_settings_changed)
    for spin in (self.kernel_spin, self.area_spin, self.smooth_spin):
        spin.valueChanged.connect(self._analysis_settings_changed)
    self.profile_mode.currentTextChanged.connect(self._analysis_settings_changed)
    self.adaptive.toggled.connect(self._analysis_settings_changed)
    self.debug_enabled.toggled.connect(self._analysis_settings_changed)


def _build_file_menu(self: MainWindow) -> None:
    menu = self.menuBar().addMenu("ファイル")
    open_image = menu.addAction("土器実測図を開く…")
    open_image.setShortcut(QKeySequence.StandardKey.Open)
    open_image.triggered.connect(self.browse_image)
    self.save_result_action = menu.addAction("計算結果を JSON で保存…")
    self.save_result_action.setShortcut(QKeySequence.StandardKey.Save)
    self.save_result_action.triggered.connect(self.save_result_as)
    menu.addSeparator()
    history = menu.addAction("測定履歴…")
    history.triggered.connect(self.show_history)


def _build_view_menu(self: MainWindow) -> None:
    menu = self.menuBar().addMenu("表示")
    theme_group = QActionGroup(self)
    app = QApplication.instance()
    current_theme = (
        app.property("pottery_theme_mode")
        if isinstance(app, QApplication)
        else None
    ) or "system"
    self.theme_actions = {}
    for theme, label in (
        ("system", "自動（システム設定）"),
        ("light", "ライト"),
        ("dark", "ダーク"),
    ):
        action = QAction(label, self)
        action.setCheckable(True)
        action.setChecked(current_theme == theme)
        action.triggered.connect(
            lambda _checked, selected=theme: self._set_theme(selected)
        )
        theme_group.addAction(action)
        menu.addAction(action)
        self.theme_actions[theme] = action
    self.dark_mode_action = self.theme_actions["dark"]
    if not self.self_updates_enabled:
        return
    menu.addSeparator()
    self.check_updates_action = QAction("更新を確認…", self)
    self.check_updates_action.triggered.connect(self.check_for_updates_manually)
    menu.addAction(self.check_updates_action)
    self.automatic_updates_action = QAction("起動時に更新を確認する", self)
    self.automatic_updates_action.setCheckable(True)
    self.automatic_updates_action.setChecked(
        bool(self._settings.value("check_updates_on_startup", True, type=bool))
    )
    self.automatic_updates_action.toggled.connect(
        lambda checked: self._settings.setValue("check_updates_on_startup", checked)
    )
    menu.addAction(self.automatic_updates_action)


def _set_theme(self: MainWindow, theme: str) -> None:
    from doki.gui.style import apply_theme

    app = QApplication.instance()
    if not isinstance(app, QApplication):
        return
    apply_theme(app, theme)
    self._settings.setValue("theme_mode", theme)


def _path_row(self: MainWindow, edit: Any, callback: Any, kind: str) -> Any:
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    browse = QPushButton("参照…")
    browse.clicked.connect(callback)
    edit.setAcceptDrops(False)  # Route file drops to the window, including pairs.
    preview = QPushButton("画像を表示")
    preview.clicked.connect(lambda: self.preview(edit, kind))
    layout.addWidget(edit, 1)
    layout.addWidget(browse)
    layout.addWidget(preview)
    return row
