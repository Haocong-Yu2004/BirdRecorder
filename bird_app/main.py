import os
import sys
import traceback

os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "1"

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt5.QtWidgets import QApplication, QMessageBox
from PyQt5.QtGui import QFont
from PyQt5.QtCore import Qt

from bird_app.ui.main_window import MainWindow


def _install_excepthook():
    """任何未捕获的异常都不要静默退出：写入 stderr，同时弹窗告知用户。"""

    def hook(exc_type, exc_value, exc_tb):
        text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        try:
            sys.stderr.write(text)
        except Exception:
            pass
        try:
            if QApplication.instance() is not None:
                QMessageBox.critical(
                    None, "程序出错",
                    f"发生未处理的错误：\n{exc_value}\n\n"
                    "本次操作可能未完成。建议先备份 bird_records.db 再重试。"
                )
        except Exception:
            pass

    sys.excepthook = hook


def main():
    # 这些设置必须在 QApplication 创建之前生效，否则会被 Qt 忽略。
    try:
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
    except AttributeError:
        pass

    app = QApplication(sys.argv)
    _install_excepthook()

    app.setStyle("Fusion")
    font = QFont("Microsoft YaHei", 11)
    app.setFont(font)

    try:
        window = MainWindow()
    except Exception as exc:
        QMessageBox.critical(
            None, "无法启动",
            f"打开数据库失败：{exc}\n\n"
            "请确认程序所在目录可写，或 bird_records.db 未被其他程序占用。"
        )
        return 1

    app.aboutToQuit.connect(window.db.close)

    window.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
