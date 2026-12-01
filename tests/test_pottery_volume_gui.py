"""GUI startup logging and exception-hook tests."""

from __future__ import annotations

import logging
import re
import sys
from pathlib import Path

from doki.gui.app import _configure_logging, _install_gui_exception_hook


def test_unhandled_exception_is_logged_and_shown(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    root_logger = logging.getLogger()
    original_level = root_logger.level
    log_path = _configure_logging()
    assert log_path == tmp_path / "PotteryVolume" / "logs" / "pottery_volume.log"

    file_handler = next(
        handler
        for handler in root_logger.handlers
        if getattr(handler, "_pottery_volume_log", False)
    )
    original_hook = sys.excepthook

    class MessageBoxStub:
        messages: list[tuple[str, str]] = []

        @classmethod
        def critical(
            cls,
            _parent: object,
            title: str,
            message: str,
        ) -> None:
            cls.messages.append((title, message))

    exit_codes: list[int] = []
    try:
        _install_gui_exception_hook(MessageBoxStub, log_path, exit_codes.append)
        try:
            raise RuntimeError("unexpected failure")
        except RuntimeError as exception:
            sys.excepthook(type(exception), exception, exception.__traceback__)

        assert len(MessageBoxStub.messages) == 1
        title, message = MessageBoxStub.messages[0]
        assert title == "予期しないエラー"
        match = re.search(r"エラーコード: (PV-[A-F0-9]{8})", message)
        assert match is not None
        assert message.startswith(
            f"予期しないエラーが発生しました。\nエラーコード: {match.group(1)}\n"
        )
        assert "unexpected failure" in message
        assert f"ログ: {log_path}" in message
        assert exit_codes == [1]
        file_handler.flush()
        contents = log_path.read_text(encoding="utf-8")
        assert f"Unhandled GUI exception [{match.group(1)}]" in contents
        assert "RuntimeError: unexpected failure" in contents
    finally:
        sys.excepthook = original_hook
        root_logger.removeHandler(file_handler)
        file_handler.close()
        root_logger.setLevel(original_level)
