import os
import subprocess
import sys
from pathlib import Path
from textwrap import dedent

import pytest


@pytest.mark.parametrize(
    "module, forbidden",
    [
        (
            "doki.gui.app",
            (
                "numpy", "cv2", "scipy", "skimage", "shapely", "matplotlib",
                "doki.analysis.core", "doki.cli", "doki.gui.helpers",
            ),
        ),
        ("doki.analysis.core", ("scipy", "shapely", "skimage")),
    ],
)
def test_startup_imports(module: str, forbidden: tuple[str, ...]) -> None:
    _run_python(f"""
        import sys
        import {module}

        forbidden = {forbidden!r}
        prefixes = tuple(name + '.' for name in forbidden)
        loaded = {{name for name in sys.modules if name in forbidden or name.startswith(prefixes)}}
        assert not loaded, sorted(loaded)
    """)


def test_batch_analysis_and_debug_images_work_without_pillow_imagemath(tmp_path):
    """Exercise the PNG metadata and plot paths with the packaged module exclusions."""
    image = Path(__file__).parent / "fixtures/pottery_image.png"
    _run_python(f"""
        import sys
        from pathlib import Path

        sys.modules["PIL.ImageMath"] = None
        sys.modules["PIL._imagingmath"] = None
        from PIL import Image
        from doki.cli import main

        directory = Path({str(tmp_path)!r})
        png = directory / "transparent.png"
        with Image.open({str(image)!r}) as original:
            rgba = original.convert("RGBA")
            rgba.putpixel((0, 0), (0, 0, 0, 0))
            rgba.save(png)
        assert main([str(png), "--debug-dir", str(directory)]) == 0
        assert (directory / "profiles.png").is_file()
    """)


def test_lazy_gui_reexports() -> None:
    _run_python("""
        from doki.gui.app import GUIArgumentParser
        import doki.gui.app as gui
        import doki.gui.helpers as helpers

        assert GUIArgumentParser is helpers.GUIArgumentParser
        for name in ('Info', 'Result', 'build_tsv_row', 'build_tsv_table'):
            assert getattr(gui, name) is getattr(helpers, name)
        assert not hasattr(gui, 'missing_export')
    """)


def test_startup_clicks_and_repeated_worker_teardown(tmp_path: Path, monkeypatch) -> None:
    """Run the real event loop in isolation so a native abort fails only this test."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    _run_python("""
        import os
        import threading
        from types import SimpleNamespace
        from PySide6.QtCore import QSettings, Qt, QTimer
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton, QSplashScreen
        from doki.gui import app, workers
        from doki.gui.window import updates
        from doki.gui.window.main import MainWindow

        qt = QApplication([])
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                          os.environ["LOCALAPPDATA"])
        updates.sys = SimpleNamespace(platform="win32")
        app._read_build_info = lambda: ("0.1.14", "a" * 40)
        app._start_analysis_preload = lambda: None
        checks, notices, errors, clicks = [], [], [], []
        def resolve():
            checks.append(threading.current_thread() is not threading.main_thread())
            return "b" * 40
        workers.resolve_latest_release = resolve
        def notify(self, latest):
            notices.append(threading.current_thread() is threading.main_thread())
        MainWindow._show_update_available = notify
        QMessageBox.critical = lambda *args: errors.append(args[-1])
        def failed_callback():
            raise RuntimeError("simulated callback failure")

        def click_splash():
            splash = next(w for w in qt.topLevelWidgets() if isinstance(w, QSplashScreen))
            QTest.mouseClick(splash, Qt.MouseButton.LeftButton)
            clicks.append("splash")
        QTimer.singleShot(0, click_splash)
        def exercise():
            window = next((w for w in qt.topLevelWidgets() if isinstance(w, MainWindow)), None)
            if not window or not window.isVisible() or not notices:
                return
            assert window.windowTitle().startswith("DOSSOK")
            QTest.mouseClick(window.image_edit, Qt.MouseButton.LeftButton)
            clicks.append("input")
            if window.update_check_thread is not None:
                return
            assert window.check_updates_action.isEnabled()
            if len(notices) < 100:
                window.check_updates_on_startup()
            elif not errors:
                button = QPushButton(window)
                button.clicked.connect(failed_callback)
                QTest.mouseClick(button, Qt.MouseButton.LeftButton)
            else:
                timer.stop()
                window.close()
        timer = QTimer()
        timer.timeout.connect(exercise)
        timer.start(1)
        QTimer.singleShot(15000, lambda: qt.exit(2))
        result = app.launch_gui()
        import sys
        sys.excepthook = sys.__excepthook__
        assert result == 0, (result, errors[:2])
        assert checks == notices == [True] * 100
        assert clicks[0] == "splash" and clicks.count("input") >= 100
        assert len(errors) == 1 and "simulated callback failure" in errors[0], errors[:2]
    """)
    log = tmp_path / "PotteryVolume" / "logs" / "pottery_volume.log"
    assert "RuntimeError: simulated callback failure" in log.read_text(encoding="utf-8")


def _run_python(code: str) -> None:
    src = Path(__file__).resolve().parents[1] / "src"
    result = subprocess.run(
        [sys.executable, "-c", dedent(code)],
        env={**os.environ, "PYTHONPATH": str(src)},
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
