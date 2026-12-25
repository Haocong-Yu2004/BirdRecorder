"""Windows desktop entry point for the local HTML interface."""
from __future__ import annotations

import ctypes
import logging
import mimetypes
import os
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bird_app.database import DB_PATH
from bird_app.web_service import BirdService, _make_logger


def resource_path(relative: str) -> str:
    """Resolve packaged data from PyInstaller and source files from project root."""
    if getattr(sys, "frozen", False):
        base = Path(sys._MEIPASS)
    else:
        base = Path(__file__).resolve().parent.parent
    return str(base / relative)


def _set_dpi_awareness(logger: logging.Logger) -> None:
    """Request per-monitor v2 before the WinForms WebView host is initialized."""
    if os.name != "nt":
        return
    try:
        setter = ctypes.windll.user32.SetProcessDpiAwarenessContext
        setter.argtypes = [ctypes.c_void_p]
        setter.restype = ctypes.c_bool
        if not setter(ctypes.c_void_p(-4)):
            error = ctypes.get_last_error()
            # Windows may have read DPI awareness from the executable manifest first.
            logger.info("Per-monitor DPI context was already selected or unavailable (%s).", error)
    except (AttributeError, OSError) as exc:
        logger.info("Could not explicitly select per-monitor DPI awareness: %s", type(exc).__name__)


def _show_message(title: str, message: str, error: bool = True) -> None:
    if os.name == "nt":
        try:
            style = 0x10 if error else 0x40
            ctypes.windll.user32.MessageBoxW(None, message, title, style | 0x1000)
            return
        except (AttributeError, OSError):
            pass
    sys.stderr.write(f"{title}: {message}\n")


def _runtime_found() -> bool:
    local = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    candidates = [
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        / "Microsoft" / "EdgeWebView" / "Application",
        Path(os.environ.get("ProgramW6432", r"C:\Program Files"))
        / "Microsoft" / "EdgeWebView" / "Application",
        local / "Microsoft" / "EdgeWebView" / "Application",
    ]
    for path in candidates:
        try:
            if path.is_dir() and any(child.is_dir() for child in path.iterdir()):
                return True
        except OSError:
            continue
    return False


def main() -> int:
    logger = _make_logger()
    if os.name == "nt":
        _set_dpi_awareness(logger)
    # Windows MIME registries do not always map .js, which makes WebView2 reject ES modules.
    mimetypes.add_type("text/javascript", ".js")
    try:
        import webview
    except ImportError as exc:
        logger.exception("pywebview is not installed")
        _show_message(
            "无法启动观鸟记录",
            "桌面界面依赖尚未安装。请在项目目录执行：\n"
            "python -m pip install -r requirements-web.txt\n\n"
            f"详细信息：{exc}",
        )
        return 1

    if os.name == "nt" and not _runtime_found():
        logger.error("Microsoft Edge WebView2 Runtime was not found.")
        _show_message(
            "缺少 WebView2 Runtime",
            "观鸟记录需要 Microsoft Edge WebView2 Runtime。\n"
            "请安装 Evergreen Runtime 后重新启动：\n"
            "https://developer.microsoft.com/microsoft-edge/webview2/",
        )
        return 1

    index = Path(resource_path("bird_app/frontend/index.html"))
    if not index.is_file():
        logger.error("Frontend entry is missing: %s", index)
        _show_message("无法启动观鸟记录", f"界面文件不存在：\n{index}")
        return 1

    service = BirdService(DB_PATH)
    try:
        window = webview.create_window(
            "观鸟记录",
            url=str(index),
            js_api=service,
            width=1360,
            height=860,
            min_size=(900, 650),
            resizable=True,
            confirm_close=False,
            background_color="#f7faf7",
            text_select=True,
            zoomable=True,
        )
        service._window = window

        def handle_closing(*_args):
            with service._state_lock:
                writing = service._write_active
                editing = service._editor_open
            if writing:
                window.create_confirmation_dialog(
                    "正在保存", "记录仍在保存，请稍后再关闭窗口。"
                )
                return False
            if editing:
                return bool(window.create_confirmation_dialog(
                    "关闭编辑窗口？", "关闭后，本次编辑的内容不会保留。"
                ))
            return True

        window.events.closing += handle_closing
        logger.info("Starting BirdRecorderWeb; database path: %s", DB_PATH)
        webview.start(gui="edgechromium", debug=False, private_mode=True,
                      icon=resource_path("resources/fairy-pitta.ico"))
        return 0
    except Exception as exc:
        logger.exception("BirdRecorderWeb startup failed")
        detail = str(exc).strip()
        if "edge" in detail.casefold() or "webview" in detail.casefold():
            message = (
                "WebView2 启动失败。请确认 Microsoft Edge WebView2 Runtime 已安装，"
                "然后重新启动。\n\n"
            )
        else:
            message = "程序无法启动，请查看本机日志文件。\n\n"
        _show_message("无法启动观鸟记录", message + detail)
        return 1


if __name__ == "__main__":
    sys.exit(main())
