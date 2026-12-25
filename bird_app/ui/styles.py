MAIN_STYLE = """
QWidget {
    background-color: #1a1a2e;
    color: #e0e0e0;
    font-family: "Microsoft YaHei", "Segoe UI", sans-serif;
    font-size: 14px;
}

QMainWindow {
    background-color: #1a1a2e;
}

/* 注意：这里不要给通用 QPushButton 设 padding/font-size，否则会“渗透”到
   表格里的“查看/编辑/删除”小按钮上，把它们撑大后被布局压缩、文字显示不全。
   需要大按钮的地方用 btnPrimary / btnSecondary 两个具名样式。 */
QPushButton {
    border-radius: 8px;
}

QPushButton#btnPrimary,
QPushButton#btnSecondary {
    padding: 10px 20px;
    font-size: 14px;
}

QPushButton#btnPrimary {
    background: #e8d5b7;
    color: #1a1a2e;
    border: none;
    font-weight: 500;
}

QPushButton#btnPrimary:hover {
    background: #f0e3cc;
}

QPushButton#btnSecondary {
    background: rgba(255,255,255,0.06);
    color: #ccc;
    border: none;
}

QPushButton#btnSecondary:hover {
    background: rgba(255,255,255,0.1);
}

QPushButton#btnDanger {
    background: rgba(220,80,80,0.2);
    color: #e07070;
    border: none;
}

QPushButton#btnDanger:hover {
    background: rgba(220,80,80,0.3);
}

QLineEdit, QTextEdit, QComboBox {
    padding: 12px 16px;
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 8px;
    background: rgba(0,0,0,0.2);
    color: #e0e0e0;
    font-size: 14px;
}

QLineEdit:focus, QTextEdit:focus {
    border-color: #e8d5b7;
}

QTableWidget {
    background: rgba(255,255,255,0.02);
    border: none;
    border-radius: 10px;
    gridline-color: rgba(255,255,255,0.04);
    selection-background-color: rgba(232,213,183,0.15);
}

/* 单元格内边距要留小一点：它是从列宽里扣掉的，padding 太大时两位数编号
   会被省略成空白，地址/鸟种也白白少显示一截文字。 */
QTableWidget::item {
    padding: 6px 10px;
    border-bottom: 1px solid rgba(255,255,255,0.03);
}

QHeaderView::section {
    background: rgba(0,0,0,0.2);
    color: #888;
    padding: 8px 10px;
    border: none;
    border-bottom: 1px solid rgba(255,255,255,0.06);
    font-size: 13px;
    font-weight: 500;
}

QScrollBar:vertical {
    background: rgba(255,255,255,0.02);
    width: 10px;
    border-radius: 5px;
}

QScrollBar::handle:vertical {
    background: rgba(255,255,255,0.1);
    border-radius: 5px;
    min-height: 30px;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

/* 下拉框本体：与输入框保持一致的深色风格，并自绘一个可见的小三角箭头 */
QComboBox {
    padding: 8px 12px;
    background: rgba(0,0,0,0.2);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 6px;
    color: #e0e0e0;
}

QComboBox:hover {
    border-color: rgba(255,255,255,0.18);
}

QComboBox:focus {
    border-color: #e8d5b7;
}

QComboBox::drop-down {
    border: none;
    width: 20px;
}

QComboBox::down-arrow {
    image: none;
    width: 0px;
    height: 0px;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 5px solid #999;
    margin-right: 6px;
}

/* 下拉列表（弹出窗口）：弹出列表是独立的顶层窗口，外面还包着一个
   QComboBoxPrivateContainer（QFrame），默认取系统浅色调色板 → 白底浅字看不清。
   这里把列表项与选中态都显式写成深色；代码里还会对容器和视图设置调色板兜底
   （见 main_window.style_combo_popup）。 */
QComboBox QAbstractItemView,
QComboBox QListView {
    background-color: #16213e;
    color: #e0e0e0;
    border: 1px solid rgba(255,255,255,0.14);
    border-radius: 6px;
    padding: 4px;
    outline: none;
    selection-background-color: rgba(232,213,183,0.18);
    selection-color: #e8d5b7;
}

QComboBox QAbstractItemView::item {
    min-height: 24px;
    padding: 5px 10px;
    color: #e0e0e0;
}

QComboBox QAbstractItemView::item:selected {
    background: rgba(232,213,183,0.18);
    color: #e8d5b7;
}
"""
