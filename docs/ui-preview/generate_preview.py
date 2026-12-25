"""Disposable visual design preview; does not import or change the application."""
import os
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
# Render the mockup at twice the pixel density; preserve logical layout sizes.
os.environ["QT_SCALE_FACTOR"] = "2"

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont, QFontDatabase
from PyQt5.QtWidgets import (
    QApplication, QWidget, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
    QGridLayout, QFrame, QLineEdit, QTextEdit, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView,
)

OUT = Path(__file__).resolve().parent
STYLE = """
QWidget { background: #f7faf7; color: #24382e; font-family: 'Microsoft YaHei'; font-size: 14px; }
QWidget#sidebar { background: #edf5ed; border-right: 1px solid #dce8dc; }
QLabel { background: transparent; border: none; }
QLabel#title { font-size: 27px; font-weight: 600; }
QLabel#muted { color: #64786b; font-size: 13px; }
QLabel#field { color: #465e50; font-size: 13px; }
QPushButton { border: none; padding: 8px 14px; border-radius: 7px; background: transparent; }
QPushButton#primary { background: #397c52; color: #ffffff; font-weight: 600; padding: 11px 20px; }
QPushButton#secondary { background: #e7f0e7; color: #365e43; padding: 11px 20px; }
QPushButton#nav { color: #64786b; text-align: left; padding: 13px 18px; }
QPushButton#active { background: #d7ead8; color: #295d3c; text-align: left; padding: 13px 18px; font-weight: 600; }
QPushButton#view { color: #2e7347; padding: 5px 9px; font-size: 13px; }
QPushButton#edit { color: #52695c; padding: 5px 9px; font-size: 13px; }
QPushButton#delete { color: #ac5147; padding: 5px 9px; font-size: 13px; }
QLineEdit, QTextEdit { background: #ffffff; color: #24382e; border: 1px solid #cfddcf; border-radius: 7px; padding: 11px 13px; }
QTableWidget { background: #ffffff; border: 1px solid #dce8dc; border-radius: 10px; selection-background-color: #e0efe1; gridline-color: #dce8dc; }
QTableWidget::item { padding: 10px 12px; border-bottom: 1px solid #edf2ed; background: transparent; }
QHeaderView::section { background: #eef5ee; color: #536f5b; padding: 12px; border: none; font-size: 13px; }
QWidget#actions { background: transparent; }
QFrame#species { background: #ffffff; border: 1px solid #dce8dc; border-radius: 8px; }
QFrame#species QLabel { background: transparent; border: none; }
"""


def label(text, name=None):
    widget = QLabel(text)
    if name:
        widget.setObjectName(name)
    return widget


def button(text, name):
    widget = QPushButton(text)
    widget.setObjectName(name)
    return widget


def sidebar():
    panel = QWidget()
    panel.setObjectName("sidebar")
    panel.setFixedWidth(190)
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(18, 28, 18, 24)
    layout.setSpacing(8)
    brand = label("观鸟记录")
    brand.setStyleSheet("font-size: 22px; font-weight: 600; color: #2d603e; padding: 6px 8px;")
    layout.addWidget(brand)
    subtitle = label("记录每次野外相遇", "muted")
    subtitle.setStyleSheet("color: #64786b; font-size: 12px; padding: 0 8px 28px;")
    layout.addWidget(subtitle)
    layout.addWidget(button("观鸟记录", "active"))
    layout.addWidget(button("数据统计", "nav"))
    layout.addStretch()
    layout.addWidget(label("设计预览 · 示例数据", "muted"))
    return panel


ROWS = [
    ("北京 · 奥林匹克森林公园", "2026-09-29", "6种  乌鸫、白鹭、灰喜鹊、黑水鸡…", "Sony A7R V · 200–600mm"),
    ("北京 · 沙河水库", "2026-09-21", "8种  绿头鸭、凤头䴙䴘、苍鹭…", "Sony A7R V · 200–600mm"),
    ("杭州 · 西溪湿地", "2026-08-17", "5种  白鹭、夜鹭、小䴙䴘、普通翠鸟…", "Sony A7R V · 200–600mm"),
    ("南京 · 玄武湖", "2026-08-02", "4种  黑水鸡、白鹭、乌鸫、珠颈斑鸠", "Sony A7R V · 200–600mm"),
    ("北京 · 颐和园", "2026-07-19", "7种  大山雀、灰喜鹊、普通鸬鹚…", "Sony A7R V · 200–600mm"),
    ("苏州 · 太湖湿地", "2026-06-28", "9种  池鹭、白鹭、夜鹭、斑嘴鸭…", "Sony A7R V · 200–600mm"),
    ("北京 · 玉渊潭公园", "2026-06-07", "5种  鸳鸯、绿头鸭、乌鸫、喜鹊…", "Sony A7R V · 200–600mm"),
    ("杭州 · 西湖", "2026-05-24", "3种  白鹭、黑水鸡、珠颈斑鸠", "Sony A7R V · 200–600mm"),
]


def main_preview():
    window = QWidget()
    window.resize(1360, 860)
    window.setStyleSheet(STYLE)
    outer = QHBoxLayout(window)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(0)
    outer.addWidget(sidebar())
    content = QVBoxLayout()
    content.setContentsMargins(32, 34, 32, 24)
    content.setSpacing(22)
    header = QHBoxLayout()
    titles = QVBoxLayout()
    titles.setSpacing(8)
    titles.addWidget(label("观鸟记录", "title"))
    titles.addWidget(label("58 次出行     75 种鸟类", "muted"))
    header.addLayout(titles)
    header.addStretch()
    header.addWidget(button("＋ 新建记录", "primary"))
    content.addLayout(header)
    search_row = QHBoxLayout()
    search = QLineEdit()
    search.setPlaceholderText("搜索地点或鸟种")
    search.setFixedWidth(330)
    search_row.addWidget(search)
    search_row.addStretch()
    search_row.addWidget(label("最近的记录在前", "muted"))
    content.addLayout(search_row)
    table = QTableWidget(len(ROWS), 6)
    table.setHorizontalHeaderLabels(["#", "地点", "日期", "鸟种", "器材", "操作"])
    table.verticalHeader().hide()
    table.setShowGrid(False)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setFocusPolicy(Qt.NoFocus)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Fixed)
    table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    for col, width in enumerate((48, 210, 120, 305, 240, 175)):
        table.setColumnWidth(col, width)
    table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
    for i, row in enumerate(ROWS):
        for col, value in enumerate((str(i + 1), *row)):
            item = QTableWidgetItem(value)
            if col == 0:
                item.setTextAlignment(Qt.AlignCenter)
            table.setItem(i, col, item)
        actions = QWidget()
        actions.setObjectName("actions")
        layout = QHBoxLayout(actions)
        layout.setContentsMargins(4, 0, 4, 0)
        layout.setSpacing(0)
        for text, role in (("查看", "view"), ("编辑", "edit"), ("删除", "delete")):
            layout.addWidget(button(text, role))
        table.setCellWidget(i, 5, actions)
        table.setRowHeight(i, 63)
    content.addWidget(table, 1)
    content.addWidget(label("显示 8 条示例记录", "muted"))
    outer.addLayout(content, 1)
    return window


def edit_preview():
    window = QWidget()
    window.resize(760, 830)
    window.setStyleSheet(STYLE)
    layout = QVBoxLayout(window)
    layout.setContentsMargins(30, 28, 30, 24)
    layout.setSpacing(18)
    layout.addWidget(label("编辑观鸟记录", "title"))
    photo = QHBoxLayout()
    photo.addWidget(button("从照片读取日期与器材", "secondary"))
    photo.addStretch()
    layout.addLayout(photo)
    fields = QGridLayout()
    fields.setHorizontalSpacing(16)
    fields.setVerticalSpacing(8)
    fields.addWidget(label("地点", "field"), 0, 0)
    fields.addWidget(label("日期", "field"), 0, 1)
    fields.addWidget(QLineEdit("北京 · 奥林匹克森林公园"), 1, 0)
    fields.addWidget(QLineEdit("2026-09-29"), 1, 1)
    fields.setColumnStretch(0, 2)
    fields.setColumnStretch(1, 1)
    layout.addLayout(fields)
    layout.addWidget(label("器材", "field"))
    layout.addWidget(QLineEdit("Sony A7R V · FE 200–600mm"))
    layout.addWidget(label("备注", "field"))
    notes = QTextEdit("晴，微风。沿湖步道观察。")
    notes.setFixedHeight(75)
    layout.addWidget(notes)
    birds_header = QHBoxLayout()
    birds_header.addWidget(label("鸟种记录", "field"))
    birds_header.addStretch()
    birds_header.addWidget(label("已添加 3 种", "muted"))
    layout.addLayout(birds_header)
    add_row = QHBoxLayout()
    bird_input = QLineEdit()
    bird_input.setPlaceholderText("输入鸟名，从候选中选择或回车添加")
    add_row.addWidget(bird_input)
    add_row.addWidget(button("＋ 添加", "secondary"))
    layout.addLayout(add_row)
    for name, english, tag in (("乌鸫", "Chinese Blackbird", ""),
                               ("白鹭", "Little Egret", ""),
                               ("普通翠鸟", "Common Kingfisher", "加新")):
        frame = QFrame()
        frame.setObjectName("species")
        row = QHBoxLayout(frame)
        row.setContentsMargins(15, 12, 12, 12)
        detail = QVBoxLayout()
        detail.setSpacing(4)
        name_row = QHBoxLayout()
        name_row.addWidget(label(name))
        if tag:
            badge = label(tag)
            badge.setStyleSheet("background: #e0efe1; color: #2e7347; border-radius: 4px; padding: 2px 7px; font-size: 11px;")
            name_row.addWidget(badge)
        name_row.addStretch()
        detail.addLayout(name_row)
        detail.addWidget(label(english + "    LC", "muted"))
        row.addLayout(detail, 1)
        row.addWidget(button("删除", "delete"))
        layout.addWidget(frame)
    layout.addStretch()
    footer = QHBoxLayout()
    footer.addWidget(label("设计预览 · 示例数据", "muted"))
    footer.addStretch()
    footer.addWidget(button("取消", "secondary"))
    footer.addWidget(button("保存记录", "primary"))
    layout.addLayout(footer)
    return window


if __name__ == "__main__":
    app = QApplication([])
    for filename in ("msyh.ttc", "msyhbd.ttc"):
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/" + filename)
    app.setStyle("Fusion")
    font = QFont("Microsoft YaHei", 10)
    font.setStyleStrategy(QFont.PreferAntialias)
    app.setFont(font)
    for name, factory in (("main-light-preview.png", main_preview), ("edit-light-preview.png", edit_preview)):
        window = factory()
        window.show()
        app.processEvents()
        window.grab().save(str(OUT / name))
        window.close()
        print(OUT / name)
