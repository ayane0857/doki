"""Application entry point and pure helper re-exports for the GUI."""

from __future__ import annotations

import ctypes
import faulthandler
import json
import logging
import os
import sys
import tempfile
from importlib import import_module
from pathlib import Path
from threading import Thread, current_thread, main_thread
from types import TracebackType
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from doki import windows_package
from doki.analysis.geometry import pixel_distance

if TYPE_CHECKING:
    from doki.gui.helpers import (
        GUIArgumentParser,
        Info,
        Result,
        build_tsv_row,
        build_tsv_table,
    )


def __getattr__(name: str) -> Any:
    if name in {"GUIArgumentParser", "Info", "Result", "build_tsv_row", "build_tsv_table"}:
        from doki.gui import helpers

        value = getattr(helpers, name)
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


_APPLICATION_MUTEX_HANDLE: Any = None
_APPLICATION_MUTEX_NAME = r"Local\PotteryVolumeAppMutex"


def _retain_application_mutex() -> None:
    """Keep the named mutex that Inno Setup checks during install/uninstall."""
    global _APPLICATION_MUTEX_HANDLE
    if (
        os.name != "nt"
        or _APPLICATION_MUTEX_HANDLE is not None
        or windows_package.has_package_identity()
    ):
        return
    try:
        loader_name = "WinDLL"
        kernel32 = getattr(ctypes, loader_name)("kernel32", use_last_error=True)
        create_mutex = kernel32.CreateMutexW
        create_mutex.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        create_mutex.restype = ctypes.c_void_p
        handle = create_mutex(None, 0, _APPLICATION_MUTEX_NAME)
        if not handle:
            raise OSError("CreateMutexW failed")
        _APPLICATION_MUTEX_HANDLE = handle
    except Exception:
        logging.getLogger(__name__).exception(
            "アプリケーション mutex を作成できません"
        )


def _release_application_mutex() -> None:
    """Release the mutex just before this process starts its own Setup update."""
    global _APPLICATION_MUTEX_HANDLE
    if os.name != "nt" or _APPLICATION_MUTEX_HANDLE is None:
        return
    handle = _APPLICATION_MUTEX_HANDLE
    _APPLICATION_MUTEX_HANDLE = None
    try:
        loader_name = "WinDLL"
        kernel32 = getattr(ctypes, loader_name)("kernel32", use_last_error=True)
        close_handle = kernel32.CloseHandle
        close_handle.argtypes = [ctypes.c_void_p]
        close_handle.restype = ctypes.c_int
        if not close_handle(handle):
            raise OSError("CloseHandle failed")
    except Exception:
        logging.getLogger(__name__).exception(
            "アプリケーション mutex を解放できません"
        )


def _application_name() -> str:
    return "PotteryVolumeMSIX" if windows_package.has_package_identity() else "PotteryVolume"


def _configure_logging(*, capture_faults: bool = False) -> Path | None:
    """Write GUI logs to a user-writable state directory, with a temp fallback."""
    root_logger = logging.getLogger()
    for handler in root_logger.handlers:
        if isinstance(handler, logging.FileHandler) and getattr(
            handler, "_pottery_volume_log", False
        ):
            return Path(handler.baseFilename)

    local_app_data = os.environ.get("LOCALAPPDATA")
    state_home = os.environ.get("XDG_STATE_HOME")
    if local_app_data:
        primary_directory = Path(local_app_data) / _application_name() / "logs"
    else:
        state_directory = (
            Path(state_home) if state_home else Path.home() / ".local" / "state"
        )
        primary_directory = state_directory / _application_name() / "logs"

    directories = (
        primary_directory,
        Path(tempfile.gettempdir()) / _application_name() / "logs",
    )
    for directory in directories:
        try:
            directory.mkdir(parents=True, exist_ok=True)
            handler = logging.FileHandler(
                directory / "pottery_volume.log", encoding="utf-8"
            )
        except OSError:
            continue
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
        )
        handler._pottery_volume_log = True  # pyright: ignore[reportAttributeAccessIssue]
        root_logger.addHandler(handler)
        root_logger.setLevel(logging.INFO)
        if capture_faults and handler.stream is not None and not faulthandler.is_enabled():
            try:
                faulthandler.enable(file=handler.stream)
            except (OSError, RuntimeError):
                logging.getLogger(__name__).warning("Cannot enable crash logging")
        return directory / "pottery_volume.log"

    logging.basicConfig(level=logging.ERROR)
    return None


def _logging_excepthook(
    exception_type: type[BaseException],
    exception: BaseException,
    traceback: TracebackType | None,
) -> None:
    if issubclass(exception_type, KeyboardInterrupt):
        sys.__excepthook__(exception_type, exception, traceback)
        return
    error_code = f"PV-{uuid4().hex[:8].upper()}"
    logging.getLogger(__name__).critical(
        "Unhandled GUI exception [%s]",
        error_code,
        exc_info=(exception_type, exception, traceback),
    )
    if sys.stderr is not None:
        print(f"DOSSOK error code: {error_code}", file=sys.stderr)


def _install_gui_exception_hook(
    message_box: Any,
    log_path: Path | None,
) -> None:
    showing_error = False

    def handle_exception(
        exception_type: type[BaseException],
        exception: BaseException,
        traceback: TracebackType | None,
    ) -> None:
        nonlocal showing_error
        if not issubclass(exception_type, Exception):
            sys.__excepthook__(exception_type, exception, traceback)
            return
        error_code = f"PV-{uuid4().hex[:8].upper()}"
        logging.getLogger(__name__).critical(
            "Unhandled GUI exception [%s]",
            error_code,
            exc_info=(exception_type, exception, traceback),
        )
        # A failed Qt callback must not end the event loop. A modal dialog can
        # itself dispatch further events, so never open another one recursively.
        if showing_error or current_thread() is not main_thread():
            return
        showing_error = True
        summary = str(exception).strip() or exception_type.__name__
        log_note = f"\n\nログ: {log_path}" if log_path else ""
        try:
            message_box.critical(
                None,
                "予期しないエラー",
                f"予期しないエラーが発生しました。\n"
                f"エラーコード: {error_code}\n{summary}{log_note}",
            )
        except Exception:
            sys.__excepthook__(exception_type, exception, traceback)
        finally:
            showing_error = False

    sys.excepthook = handle_exception


def _read_build_info() -> tuple[str, str]:
    """Read embedded release metadata; source runs intentionally identify as dev."""
    if not getattr(sys, "frozen", False):
        return "dev", "dev"
    bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    try:
        info = json.loads((bundle_root / "BUILD_INFO.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        logging.getLogger(__name__).exception("Could not read BUILD_INFO.json")
        return "dev", "dev"
    version = info.get("version")
    commit = info.get("commit")
    if not isinstance(version, str) or not version:
        version = "dev"
    if not isinstance(commit, str) or not commit:
        commit = "dev"
    return version, commit


def _preload_analysis_modules() -> None:
    for name in ("scipy.signal", "shapely.geometry", "shapely.validation", "skimage.measure"):
        try:
            import_module(name)
        except Exception:
            logging.getLogger(__name__).exception("Could not preload %s", name)


def _start_analysis_preload() -> None:
    Thread(target=_preload_analysis_modules, name="analysis-preload", daemon=True).start()


def launch_gui(initial_image: str | Path | None = None) -> int:
    """Import Qt and open the desktop interface on demand."""
    _retain_application_mutex()
    log_path = _configure_logging(capture_faults=True)
    sys.excepthook = _logging_excepthook
    build_version, build_commit = _read_build_info()
    logging.getLogger(__name__).info("Starting DOSSOK %s (%s)", build_version, build_commit[:12])

    from PySide6.QtCore import QSettings, Qt, QTimer
    from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPalette, QPixmap
    from PySide6.QtWidgets import QApplication, QMessageBox, QSplashScreen

    instance = QApplication.instance()
    app = instance if isinstance(instance, QApplication) else QApplication(sys.argv)
    # Retain the settings keys used by previous releases.
    app.setApplicationName(_application_name())
    app.setOrganizationName("PotteryVolume")
    app.setApplicationDisplayName("DOSSOK")
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("doki.ico"))))
    _install_gui_exception_hook(QMessageBox, log_path)
    splash_pixmap = QPixmap(520, 260)
    splash_pixmap.fill(QColor("#1f2937"))
    painter = QPainter(splash_pixmap)
    painter.setPen(QColor("#f9fafb"))
    title_font = QFont()
    title_font.setPointSize(22)
    title_font.setBold(True)
    painter.setFont(title_font)
    painter.drawText(32, 92, "DOSSOK")
    subtitle_font = QFont()
    subtitle_font.setPointSize(11)
    painter.setFont(subtitle_font)
    painter.setPen(QColor("#d1d5db"))
    painter.drawText(34, 128, "土器体積・容量推定")
    painter.drawText(34, 204, "起動しています…")
    painter.end()
    splash = QSplashScreen(splash_pixmap)
    splash.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    splash.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
    splash.show()
    splash.showMessage(
        "表示設定を読み込んでいます…",
        Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignHCenter,
        QColor("#d1d5db"),
    )
    app.processEvents()

    from doki.gui.style import DARK_COLORS, LIGHT_COLORS, stylesheet_for_theme

    app.setStyle("Fusion")
    settings = QSettings()
    theme = settings.value("theme_mode", None, type=str)
    if theme not in {"system", "light", "dark"}:
        legacy_dark_mode = settings.value("dark_mode", None, type=bool)
        theme = (
            "dark"
            if legacy_dark_mode is True
            else "light"
            if settings.contains("dark_mode")
            else "system"
        )
    app.setProperty("pottery_theme_mode", theme)

    def apply_theme() -> None:
        current_theme = app.property("pottery_theme_mode") or "system"
        uses_dark_palette = current_theme == "dark" or (
            current_theme == "system"
            and app.styleHints().colorScheme() == Qt.ColorScheme.Dark
        )
        colors = DARK_COLORS if uses_dark_palette else LIGHT_COLORS
        palette = app.palette()
        palette.setColor(QPalette.ColorRole.Accent, QColor(colors["checkbox"]))
        palette.setColor(QPalette.ColorRole.Link, QColor(colors["accent"]))
        app.setPalette(palette)
        app.setStyleSheet(stylesheet_for_theme(current_theme, app))

    apply_theme()
    app.styleHints().colorSchemeChanged.connect(apply_theme)

    splash.showMessage(
        "メインウィンドウを準備しています…",
        Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignHCenter,
        QColor("#d1d5db"),
    )
    app.processEvents()

    from doki.gui.window.main import MainWindow

    window = MainWindow(
        initial_image,
        build_version=build_version,
        build_commit=build_commit,
    )
    window.show()
    splash.finish(window)
    logging.getLogger(__name__).info("DOSSOK %s main window ready", build_version)
    if window.self_updates_enabled:
        QTimer.singleShot(0, window.check_updates_on_startup)
    QTimer.singleShot(300, _start_analysis_preload)
    result = app.exec()
    logging.getLogger(__name__).info("DOSSOK event loop exited (%d)", result)
    return result


__all__ = [
    "GUIArgumentParser",
    "Info",
    "Result",
    "build_tsv_row",
    "build_tsv_table",
    "launch_gui",
    "pixel_distance",
]
