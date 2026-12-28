"""Qt stylesheets for the pottery volume desktop interface."""

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

FONT_UI = "'Yu Gothic UI', 'Meiryo UI', 'Noto Sans CJK JP', 'Noto Sans JP', 'Hiragino Kaku Gothic ProN', sans-serif"
FONT_MONO = "'Cascadia Mono', Consolas, Menlo, 'DejaVu Sans Mono', monospace"

def build_stylesheet(colors: dict[str, str]) -> str:
    return f"""
QWidget {{ color: {colors["text"]}; font-family: {FONT_UI}; font-size: 10pt; }}
QMainWindow, QDialog {{ background: {colors["bg"]}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; }}

QLabel#status {{ color: {colors["muted"]}; background: {colors["surface"]}; border: 1px solid {colors["border"]}; border-radius: 6px; padding: 6px 10px; }}
QLabel#caption {{ color: {colors["muted"]}; font-weight: 400; }}
QLabel#bigValue {{ font-size: 20pt; font-weight: 600; font-family: {FONT_MONO}; }}
QLabel#details {{ padding-top: 8px; }}
QLabel#previewTitle {{ font-size: 16pt; font-weight: 600; }}
QLabel#noticesTitle {{ font-size: 15pt; font-weight: 600; }}
QLabel#noticesBadge {{ color: {colors["muted"]}; background: {colors["surface"]}; border: 1px solid {colors["border"]}; border-radius: 9px; padding: 1px 8px; font-size: 9pt; font-weight: 500; }}
QLabel#noticesUrl {{ color: {colors["muted"]}; font-family: {FONT_MONO}; font-size: 9pt; font-weight: 400; }}
QLabel#noticesLink {{ font-weight: 600; padding: 4px 2px; }}
QTextBrowser#licenseText {{ font-size: 9.5pt; }}
QLabel#previewSource, QLabel#previewNote {{ color: {colors["muted"]}; }}
QFrame#previewImageFrame {{ background: {colors["surface"]}; border: 1px solid {colors["border"]}; border-radius: 8px; }}
QLabel#previewImage {{ background: #17191f; border-radius: 4px; }}

QGroupBox {{ background: {colors["surface"]}; border: 1px solid {colors["border"]}; border-radius: 6px; margin-top: 10px; padding: 12px 10px 8px; font-weight: 600; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; color: {colors["muted"]}; }}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextBrowser {{ background: {colors["surface"]}; border: 1px solid {colors["border"]}; border-radius: 5px; padding: 3px 6px; selection-background-color: {colors["selection"]}; selection-color: {colors["text"]}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus, QTextBrowser:focus {{ border: 1px solid {colors["accent"]}; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{ color: {colors["disabled"]}; background: {colors["bg"]}; }}
QPlainTextEdit, QTextBrowser {{ font-family: {FONT_MONO}; }}

QCheckBox {{ spacing: 8px; }}

QPushButton {{ background: {colors["bg"]}; border: 1px solid {colors["border"]}; border-radius: 5px; padding: 5px 12px; }}
QPushButton:hover {{ background: {colors["hover"]}; }}
QPushButton:pressed {{ background: {colors["pressed"]}; }}
QPushButton:disabled {{ color: {colors["disabled"]}; background: {colors["bg"]}; }}
QPushButton#primaryAction {{ background: {colors["accent"]}; border: 1px solid {colors["accent_dark"]}; color: #ffffff; font-weight: 600; padding: 7px 14px; }}
QPushButton#primaryAction:hover {{ background: {colors["accent_dark"]}; }}
QPushButton#primaryAction:disabled {{ background: {colors["accent_disabled"]}; border-color: {colors["accent_disabled"]}; }}

QSplitter::handle {{ background: {colors["border"]}; }}
QSplitter::handle:horizontal {{ width: 1px; margin: 0 6px; }}

QTableWidget {{ background: {colors["surface"]}; border: 1px solid {colors["border"]}; gridline-color: {colors["border"]}; selection-background-color: {colors["selection"]}; selection-color: {colors["text"]}; }}
QHeaderView::section {{ background: {colors["bg"]}; border: 0; border-right: 1px solid {colors["border"]}; border-bottom: 1px solid {colors["border"]}; padding: 4px 8px; font-weight: 600; }}
QTableCornerButton::section {{ background: {colors["bg"]}; border: 0; border-right: 1px solid {colors["border"]}; border-bottom: 1px solid {colors["border"]}; }}

QMenuBar {{ background: {colors["bg"]}; }}
QMenuBar::item:selected {{ background: {colors["hover"]}; }}
QMenu {{ background: {colors["surface"]}; border: 1px solid {colors["border"]}; padding: 4px; }}
QMenu::item {{ padding: 5px 20px; border-radius: 4px; }}
QMenu::item:selected {{ background: {colors["selection"]}; color: {colors["text"]}; }}
QMenu::item:disabled {{ color: {colors["disabled"]}; }}
QMenu::separator {{ height: 1px; background: {colors["border"]}; margin: 4px 6px; }}
QToolTip {{ background: {colors["surface"]}; color: {colors["text"]}; border: 1px solid {colors["border"]}; padding: 3px; }}
"""


LIGHT_COLORS = {
    "bg": "#f6f8fa",
    "surface": "#ffffff",
    "border": "#d0d7de",
    "text": "#1f2328",
    "muted": "#656d76",
    "accent": "#0969da",
    "accent_dark": "#0550ae",
    "hover": "#eaeef2",
    "pressed": "#d8dee4",
    "selection": "#ddf4ff",
    "disabled": "#8c959f",
    "accent_disabled": "#94c1f0",
    "checkbox": "#497b63",
}

DARK_COLORS = {
    "bg": "#1e1f22",
    "surface": "#2b2d31",
    "border": "#4b4f58",
    "text": "#f2f3f5",
    "muted": "#b5bac1",
    "accent": "#4c9aff",
    "accent_dark": "#2f7dd1",
    "hover": "#383b42",
    "pressed": "#454952",
    "selection": "#254f78",
    "disabled": "#7d828b",
    "accent_disabled": "#315d8c",
    "checkbox": "#75a98b",
}

LIGHT_STYLESHEET = build_stylesheet(LIGHT_COLORS)
DARK_STYLESHEET = build_stylesheet(DARK_COLORS)
APP_STYLESHEET = LIGHT_STYLESHEET


def _uses_dark_colors(theme: str, app: Any) -> bool:
    return theme == "dark" or (
        theme == "system" and app.styleHints().colorScheme() == Qt.ColorScheme.Dark
    )


def stylesheet_for_theme(theme: str, app: Any) -> str:
    """Return the stylesheet for a saved theme mode."""
    return DARK_STYLESHEET if _uses_dark_colors(theme, app) else LIGHT_STYLESHEET


def apply_theme(app: QApplication, theme: str) -> None:
    """Keep native controls and styled widgets in sync on startup and theme changes."""
    app.setProperty("pottery_theme_mode", theme)
    colors = DARK_COLORS if _uses_dark_colors(theme, app) else LIGHT_COLORS
    palette = app.palette()
    role = QPalette.ColorRole
    for target, key in (
        (role.Window, "bg"), (role.WindowText, "text"),
        (role.Base, "surface"), (role.AlternateBase, "bg"),
        (role.Button, "bg"), (role.ButtonText, "text"),
        (role.Text, "text"), (role.PlaceholderText, "muted"),
        (role.Highlight, "selection"), (role.HighlightedText, "text"),
        (role.Accent, "checkbox"), (role.Link, "accent"),
    ):
        palette.setColor(target, QColor(colors[key]))
    for target in (role.Text, role.WindowText, role.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, target, QColor(colors["disabled"]))
    app.setPalette(palette)
    app.setStyleSheet(stylesheet_for_theme(theme, app))
