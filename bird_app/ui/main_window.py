from pypinyin import pinyin, Style

import math

from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QLineEdit,
    QLabel, QFrame, QMessageBox, QAbstractItemView, QApplication,
    QStackedWidget, QScrollArea, QMenu, QAction, QSizePolicy, QComboBox
)
from PyQt5.QtCore import Qt, QTimer, QDate, QPointF, QRectF, QSize
from PyQt5.QtGui import (QFont, QColor, QFontMetrics, QPainter, QPainterPath, QPen, QBrush,
                         QPalette)

from ..database import Database
from .styles import MAIN_STYLE
from .record_dialog import RecordDialog
from .view_dialog import ViewRecordDialog

COLUMNS = ["#", "地址", "日期", "鸟种", "器材", "操作"]
COLUMN_KEYS = ["no", "location", "date", "species", "equipment", "actions"]

# 列宽策略：固定列按内容取固定宽度，其余列按权重把“表格可视宽度”分完，
# 这样默认就把窗口填满、不会出现横向滚动条，拉大拉小窗口时自动跟着变。
# fixed = 固定宽度；weight = 伸缩权重；min = 最小宽度（太窄时保底，允许横向滚动）。
# 这几个数字保证在窗口最小尺寸（1000x600，可视宽约 656px）下也能全部放下。
COLUMN_LAYOUT = {
    "no":        {"fixed": 52},    # 够放下两位数编号（单元格还有 padding）
    "location":  {"weight": 2, "min": 90},
    "date":      {"fixed": 108},   # “2025-01-30”在 14px 字号下约 76px，加内边距要 96px 以上
    "species":   {"weight": 4, "min": 138},
    "equipment": {"weight": 3, "min": 100},
    "actions":   {"fixed": 164},   # 实际宽度还会按“查看/编辑/删除”按钮的实际需要取大值
}

STATS_COLUMNS = ["鸟类名称", "记录次数", "加新日期", "加新地点"]
# 与 styles.py 里 QTableWidget::item 的左右 padding（10px）保持一致
ITEM_H_PADDING = 10
STATS_LAYOUT = {
    "name":   {"weight": 3, "min": 160},
    "count":  {"fixed": 96},
    "date":   {"fixed": 116},
    "place":  {"weight": 2, "min": 160},
}
STATS_KEYS = ["name", "count", "date", "place"]


def _pinyin_key(text: str) -> str:
    result = []
    for char in text:
        if '\u4e00' <= char <= '\u9fff':
            py = pinyin(char, style=Style.FIRST_LETTER, errors='default')
            if py and py[0]:
                result.append(py[0][0])
        else:
            c = char.lower()
            if 'a' <= c <= 'z' or '0' <= c <= '9':
                result.append(c)
            else:
                result.append(char)
    return ''.join(result)


class TableItem(QTableWidgetItem):
    def __init__(self, text, sort_value=None):
        super().__init__(text)
        if sort_value is not None:
            self.setData(Qt.UserRole, sort_value)

    def __lt__(self, other):
        if not isinstance(other, QTableWidgetItem):
            return super().__lt__(other)
        sv = self.data(Qt.UserRole)
        ov = other.data(Qt.UserRole)
        if sv is not None and ov is not None:
            try:
                return sv < ov
            except TypeError:
                pass
        return super().__lt__(other)


def setup_table_columns(table, keys, layout):
    """统一的列宽基础设置。

    所有列都是 Interactive：用户拖哪一列就只改那一列（此前把地址/器材设成
    Stretch，导致这两列根本拖不动，拖别的列又会连带改变它们的宽度）；
    真正把宽度分完的是 fit_columns()。
    """
    header = table.horizontalHeader()
    header.setStretchLastSection(False)
    header.setSectionsMovable(False)
    header.setMinimumSectionSize(32)
    table.setTextElideMode(Qt.ElideRight)
    table.setWordWrap(False)
    table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
    table.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)

    for i, key in enumerate(keys):
        header.setSectionResizeMode(i, QHeaderView.Interactive)
        spec = layout[key]
        table.setColumnWidth(i, spec.get("fixed", spec.get("min", 60)))


def min_table_width(keys, layout, overrides=None):
    """不出横向滚动条时这张表最少需要多宽（固定列按实际宽度，伸缩列按最小宽度）。"""
    overrides = overrides or {}
    total = 0
    for key in keys:
        spec = layout[key]
        if "weight" in spec:
            total += spec["min"]
        else:
            total += overrides.get(key, spec.get("fixed", 60))
    return total


def fit_columns(table, keys, layout, overrides=None):
    """按表格可视宽度自动分配列宽。

    - 固定列（#、日期、操作）保持内容所需的宽度（可用 overrides 按实际内容放宽）；
    - 伸缩列先把最小宽度铺满，再把剩余宽度按 weight 分掉，最后一列吃掉取整余数，
      各列之和正好等于可视宽度，因此默认不会出现横向滚动条；
    - 可视宽度不够时退回到各列最小宽度（此时才允许横向滚动）。
    """
    header = table.horizontalHeader()
    viewport = table.viewport().width()
    if viewport <= 0 or table.columnCount() != len(keys):
        return

    overrides = overrides or {}

    def fixed_width(key):
        return overrides.get(key, layout[key].get("fixed", 60))

    fixed_cols = [i for i, k in enumerate(keys) if "weight" not in layout[k]]
    flex_cols = [i for i, k in enumerate(keys) if "weight" in layout[k]]
    if not flex_cols:
        return

    fixed_total = sum(fixed_width(keys[i]) for i in fixed_cols)
    min_total = sum(layout[keys[i]]["min"] for i in flex_cols)
    # 可视宽度不足时退回到“每列最小宽度”，此时必然需要横向滚动
    available = max(viewport - fixed_total, min_total)
    remaining = available - min_total

    total_weight = sum(layout[keys[i]]["weight"] for i in flex_cols)
    widths = {i: fixed_width(keys[i]) for i in fixed_cols}
    assigned = 0
    for pos, i in enumerate(flex_cols):
        spec = layout[keys[i]]
        if pos == len(flex_cols) - 1:
            # 最后一列吃掉取整余数，保证各列宽度之和正好等于可用宽度
            width = available - assigned
        else:
            width = spec["min"] + int(remaining * spec["weight"] / total_weight)
            assigned += width
        widths[i] = max(width, spec["min"])

    # 只在宽度确实变化时改动，避免“改列宽 → 出现滚动条 → 触发 resize → 再改列宽”的抖动
    for i, width in widths.items():
        if header.sectionSize(i) != width:
            header.resizeSection(i, width)


def attach_column_menu(table, keys, layout, on_auto=None):
    """表头右键菜单：按内容自适应 / 恢复自动列宽。"""
    header = table.horizontalHeader()
    header.setContextMenuPolicy(Qt.CustomContextMenu)

    def show_menu(pos):
        menu = QMenu(table)
        fit_action = QAction("按内容自适应", menu)
        auto_action = QAction("恢复自动列宽", menu)
        menu.addAction(fit_action)
        menu.addAction(auto_action)
        chosen = menu.exec_(header.mapToGlobal(pos))
        if chosen is fit_action:
            table.resizeColumnsToContents()
            for i, key in enumerate(keys):
                spec = layout[key]
                table.setColumnWidth(
                    i, max(table.columnWidth(i) + 16, spec.get("min", spec.get("fixed", 60)))
                )
        elif chosen is auto_action and on_auto is not None:
            on_auto()

    header.customContextMenuRequested.connect(show_menu)


def _nice_step(raw: float) -> int:
    """把纵轴刻度间隔凑成 1/2/5×10^k 这样的整数。"""
    if raw <= 1:
        return 1
    magnitude = 10 ** int(math.floor(math.log10(raw)))
    for multiple in (1, 2, 5, 10):
        if raw <= multiple * magnitude:
            return multiple * magnitude
    return 10 * magnitude


# 下拉列表弹出窗口的样式：容器（QComboBoxPrivateContainer）与列表视图都要显式设置，
# 否则弹出列表会用系统浅色调色板（白底 + 浅灰字，几乎看不清）。
COMBO_POPUP_STYLE = """
QFrame {
    background-color: #16213e;
    border: 1px solid rgba(255,255,255,0.14);
    border-radius: 6px;
}
QListView {
    background-color: #16213e;
    color: #e0e0e0;
    border: none;
    outline: none;
    padding: 4px;
}
QListView::item {
    min-height: 24px;
    padding: 5px 10px;
    color: #e0e0e0;
    border-radius: 4px;
}
QListView::item:selected {
    background: rgba(232,213,183,0.18);
    color: #e8d5b7;
}
"""


def style_combo_popup(combo):
    """让 QComboBox 的下拉列表跟随深色主题。

    弹出列表是独立顶层窗口，由 QComboBoxPrivateContainer（QFrame）包着 QListView：
    容器的调色板 Base 默认是白色，光靠父级样式表不生效，所以这里同时设置
    容器与视图的调色板和样式表。
    """
    combo.setMaxVisibleItems(10)
    view = combo.view()
    container = view.parentWidget()
    for widget in (container, view):
        if widget is None:
            continue
        palette = widget.palette()
        palette.setColor(QPalette.Base, QColor("#16213e"))
        palette.setColor(QPalette.Window, QColor("#16213e"))
        palette.setColor(QPalette.Text, QColor("#e0e0e0"))
        palette.setColor(QPalette.WindowText, QColor("#e0e0e0"))
        palette.setColor(QPalette.Highlight, QColor("#e8d5b7"))
        palette.setColor(QPalette.HighlightedText, QColor("#1a1a2e"))
        widget.setPalette(palette)
        widget.setStyleSheet(COMBO_POPUP_STYLE)


class SpeciesCurveWidget(QWidget):
    """鸟种数目-时间曲线。

    横轴：从“最早一次观鸟记录”起的时间（按天定位，刻度按所选粒度显示）；
    纵轴：鸟种数。
    - 金色实线 + 淡金填充：累计鸟种数
    - 浅蓝小柱：该时间段的鸟种数（按天＝当次记录，按月/季度/年＝该时段去重后的鸟种数）
    鼠标悬停显示“某天/某月 · 当次 N 种 · 累计 M 种”。
    用 QPainter 自绘，不引入 matplotlib 之类的新依赖。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._points = []          # [{"day": QDate, "label", "count", "cumulative", "records"}]
        self._granularity = "day"
        self._domain_start = None
        self._domain_end = None
        self._span_days = 0
        self._hover_index = None
        self.setMinimumHeight(250)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.setMouseTracking(True)

    def sizeHint(self):
        return QSize(680, 280)

    def set_timeline(self, timeline: dict):
        timeline = timeline or {}
        self._granularity = timeline.get("granularity", "day")
        raw_points = timeline.get("points", []) or []
        points = []
        for item in raw_points:
            day = QDate.fromString(str(item.get("end", "")), "yyyy-MM-dd")
            if not day.isValid():
                continue
            points.append({
                "day": day,
                "label": str(item.get("label", "")),
                "count": int(item.get("count", 0)),
                "cumulative": int(item.get("cumulative", 0)),
                "records": int(item.get("records", 0)),
            })
        self._points = points
        self._hover_index = None
        if points:
            start = QDate.fromString(str(raw_points[0].get("start", "")), "yyyy-MM-dd")
            self._domain_start = start if start.isValid() else points[0]["day"]
            self._domain_end = points[-1]["day"]
            self._span_days = max(0, self._domain_start.daysTo(self._domain_end))
        else:
            self._domain_start = self._domain_end = None
            self._span_days = 0
        self.update()

    @property
    def point_count(self):
        return len(self._points)

    @property
    def granularity(self):
        return self._granularity

    # ------------------------------------------------------------ 悬停交互

    def _count_word(self, point):
        if self._granularity == "day":
            return "当次" if point["records"] <= 1 else "当天"
        return {"month": "当月", "quarter": "当季", "year": "当年"}.get(self._granularity, "当期")

    def tooltip_text(self, index):
        """鼠标悬停在某个数据点上时显示的文字。"""
        point = self._points[index]
        text = (f"{point['label']} · {self._count_word(point)} {point['count']} 种 · "
                f"累计 {point['cumulative']} 种")
        if point["records"] > 1:
            text += f" · {point['records']} 次记录"
        return text

    def nearest_index(self, x, tolerance=None):
        """离横坐标 x 最近的数据点下标；超出容差返回 None。"""
        positions = self._x_positions()
        if not positions:
            return None
        if tolerance is None:
            tolerance = 30.0 if self._granularity == "day" else max(16.0, self._slot_width() / 2)
        best_index, best_distance = None, None
        for i, px in enumerate(positions):
            distance = abs(px - x)
            if best_distance is None or distance < best_distance:
                best_index, best_distance = i, distance
        return best_index if best_distance is not None and best_distance <= tolerance else None

    def mouseMoveEvent(self, event):
        index = self.nearest_index(event.pos().x())
        if index != self._hover_index:
            self._hover_index = index
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        if self._hover_index is not None:
            self._hover_index = None
            self.update()
        super().leaveEvent(event)

    # ------------------------------------------------------------ 坐标换算

    def _layout_metrics(self):
        outer = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        left, top, bottom = 52, 46, 40
        plot = QRectF(outer.left() + left, outer.top() + top,
                      max(10.0, outer.width() - left - 16),
                      max(10.0, outer.height() - top - bottom))
        return outer, plot

    def _x_positions(self):
        """每个数据点的横坐标。

        - 按天：按真实日期比例（从最早记录起的天数）
        - 按月/季度/年：每个时间段等距一格（避免“年累计”的点被画到下一年的刻度下）
        """
        _, plot = self._layout_metrics()
        count = len(self._points)
        if count == 0:
            return []
        if self._granularity == "day":
            span = max(1, self._domain_start.daysTo(self._domain_end))
            return [plot.left() + plot.width() * (self._domain_start.daysTo(p["day"]) / span)
                    for p in self._points]
        return [plot.left() + plot.width() * (i + 0.5) / count for i in range(count)]

    def _slot_width(self):
        _, plot = self._layout_metrics()
        count = max(1, len(self._points))
        return plot.width() / count

    def _y_scale(self):
        max_curve = max((p["cumulative"] for p in self._points), default=0)
        max_bar = max((p["count"] for p in self._points), default=0)
        top = max(max_curve, max_bar)
        step = _nice_step(top / 4.0)
        return step, max(step, step * int(math.ceil(top / step)))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        outer = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(QColor(255, 255, 255, 20), 1))
        painter.setBrush(QColor(255, 255, 255, 6))
        painter.drawRoundedRect(outer, 10, 10)

        if not self._points:
            painter.setPen(QColor("#888"))
            painter.drawText(self.rect(), Qt.AlignCenter, "暂无观鸟记录")
            return

        font = QFont(self.font())
        font.setPixelSize(11)
        painter.setFont(font)

        outer, plot = self._layout_metrics()
        if plot.width() < 40 or plot.height() < 40:
            return

        step, y_max = self._y_scale()
        span = max(1, self._domain_start.daysTo(self._domain_end))
        positions = self._x_positions()

        def y_for(value):
            return plot.bottom() - plot.height() * (value / y_max)

        # 横向网格 + 纵轴刻度
        for i in range(int(y_max // step) + 1):
            value = i * step
            y = y_for(value)
            painter.setPen(QPen(QColor(255, 255, 255, 16), 1))
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            painter.setPen(QColor("#888"))
            painter.drawText(QRectF(outer.left() + 6, y - 9, 52 - 14, 18),
                             Qt.AlignRight | Qt.AlignVCenter, str(int(value)))

        # 纵向网格 + 横轴刻度
        if self._granularity == "day":
            if len(self._points) == 1:
                tick_items = [(positions[0], self._points[0]["day"].toString("yyyy-MM-dd"))]
            else:
                tick_count = 6 if span >= 6 else span + 1
                tick_items = []
                for i in range(tick_count):
                    day = self._domain_start.addDays(round(span * i / (tick_count - 1)))
                    label = day.toString("yyyy-MM-dd") if span <= 150 else day.toString("yyyy-MM")
                    _, p = self._layout_metrics()
                    x = p.left() + p.width() * (self._domain_start.daysTo(day) / max(1, span))
                    tick_items.append((x, label))
        else:
            every = max(1, int(math.ceil(len(positions) / 8.0)))
            tick_items = [(positions[i], self._points[i]["label"])
                          for i in range(0, len(positions), every)]
        for x, label in tick_items:
            painter.setPen(QPen(QColor(255, 255, 255, 16), 1))
            painter.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))
            painter.setPen(QColor("#888"))
            label_width = 80.0
            label_left = min(max(x - label_width / 2, outer.left() + 2),
                             outer.right() - label_width - 2)   # 贴边时不要把日期画到框外
            painter.drawText(QRectF(label_left, plot.bottom() + 6, label_width, 16),
                             Qt.AlignHCenter | Qt.AlignTop, label)

        # 各时间段的鸟种数（浅蓝柱，点太多时省略）
        if 0 < len(self._points) <= 400:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(120, 170, 255, 52))
            bar_width = 2.0 if self._granularity == "day" else max(3.0, self._slot_width() * 0.28)
            for i, point in enumerate(self._points):
                height = plot.height() * (point["count"] / y_max)
                painter.drawRect(QRectF(positions[i] - bar_width / 2, plot.bottom() - height,
                                        bar_width, height))

        # 累计鸟种曲线 + 填充
        anchors = [QPointF(positions[i], y_for(p["cumulative"]))
                   for i, p in enumerate(self._points)]
        area = QPainterPath()
        area.moveTo(anchors[0].x(), plot.bottom())
        for anchor in anchors:
            area.lineTo(anchor)
        area.lineTo(anchors[-1].x(), plot.bottom())
        area.closeSubpath()
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(232, 213, 183, 40))
        painter.drawPath(area)

        line = QPainterPath()
        line.moveTo(anchors[0])
        for anchor in anchors[1:]:
            line.lineTo(anchor)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor("#e8d5b7"), 2))
        painter.drawPath(line)

        if len(anchors) <= 200:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#e8d5b7"))
            for anchor in anchors:
                painter.drawEllipse(anchor, 2.6, 2.6)

        # 标题 / 摘要 / 图例
        unit = {"day": "按天", "month": "按月", "quarter": "按季度", "year": "按年"}.get(
            self._granularity, "按天")
        title = f"从 {self._points[0]['label']} 起{unit}累计"
        painter.setPen(QColor("#ccc"))
        painter.drawText(QRectF(outer.left() + 14, outer.top() + 8, outer.width() - 28, 16),
                         Qt.AlignLeft | Qt.AlignVCenter, title)
        summary = (f"{self._points[-1]['label']}  共 {self._points[-1]['cumulative']} 种 · "
                   f"{span} 天 · {sum(p['records'] for p in self._points)} 次记录")
        painter.setPen(QColor("#e8d5b7"))
        painter.drawText(QRectF(outer.left() + 14, outer.top() + 8, outer.width() - 28, 16),
                         Qt.AlignRight | Qt.AlignVCenter, summary)

        bar_word = {"day": "每次记录鸟种数", "month": "每月鸟种数",
                    "quarter": "每季鸟种数", "year": "每年鸟种数"}.get(self._granularity, "每次记录鸟种数")
        legend_y = outer.top() + 26
        painter.setPen(QColor("#888"))
        painter.drawText(QRectF(outer.left() + 14, legend_y, 200, 16),
                         Qt.AlignLeft | Qt.AlignVCenter, f"■ {bar_word}")
        painter.drawText(QRectF(outer.left() + 170, legend_y, 200, 16),
                         Qt.AlignLeft | Qt.AlignVCenter, "—— 累计鸟种数")
        painter.drawText(QRectF(plot.left(), plot.bottom() + 22, plot.width(), 16),
                         Qt.AlignHCenter | Qt.AlignTop,
                         f"时间（{unit}，共 {len(self._points)} 个时间段 · {span} 天）"
                         if self._granularity != "day" else
                         f"时间（按天，共 {span} 天）")

        # 鼠标悬停：竖线 + 高亮圆点 + 数值提示
        if self._hover_index is not None and 0 <= self._hover_index < len(self._points):
            point = self._points[self._hover_index]
            x = positions[self._hover_index]
            y = y_for(point["cumulative"])
            painter.setPen(QPen(QColor(232, 213, 183, 120), 1, Qt.DashLine))
            painter.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))
            painter.setPen(QPen(QColor("#1a1a2e"), 2))
            painter.setBrush(QColor("#e8d5b7"))
            painter.drawEllipse(QPointF(x, y), 4.6, 4.6)

            text = self.tooltip_text(self._hover_index)
            metrics = QFontMetrics(font)
            box_w = metrics.horizontalAdvance(text) + 20
            box_h = metrics.height() + 12
            box_x = min(max(x - box_w / 2, outer.left() + 4), outer.right() - box_w - 4)
            box_y = y - box_h - 12
            if box_y < outer.top() + 44:      # 别盖住标题/图例，放不下就画在点下方
                box_y = y + 12
            box_y = min(box_y, outer.bottom() - box_h - 4)
            box = QRectF(box_x, box_y, box_w, box_h)
            painter.setPen(QPen(QColor(232, 213, 183, 120), 1))
            painter.setBrush(QColor(22, 33, 62, 240))
            painter.drawRoundedRect(box, 6, 6)
            painter.setPen(QColor("#f0e3cc"))
            painter.drawText(box, Qt.AlignCenter, text)


class StatsPage(QWidget):
    def __init__(self, db: Database):
        super().__init__()
        self.db = db
        self._setup_ui()

    def _setup_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        form = QWidget()
        form.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(form)
        layout.setContentsMargins(0, 0, 0, 24)
        layout.setSpacing(24)

        title = QLabel("数据统计")
        title.setStyleSheet("font-size: 20px; font-weight: 400; color: #e0e0e0;")
        layout.addWidget(title)

        card_row = QHBoxLayout()
        card_row.setSpacing(16)

        self._add_card(card_row, "历史鸟种总数", "total_species", "#e8d5b7")
        self._add_card(card_row, "观鸟记录数", "total_records", "#e8d5b7")
        self._add_card(card_row, "国家一级保护动物", "level1", "#d04030")
        self._add_card(card_row, "国家二级保护动物", "level2", "#e8a020")
        layout.addLayout(card_row)

        layout.addSpacing(8)

        curve_row = QHBoxLayout()
        curve_section = QLabel("鸟种数目-时间曲线")
        curve_section.setStyleSheet("font-size: 15px; font-weight: 400; color: #ccc;")
        curve_row.addWidget(curve_section)
        curve_row.addStretch()

        curve_row.addWidget(QLabel("时间粒度"))
        self.granularity_combo = QComboBox()
        for text, value in (("按天", "day"), ("按月", "month"), ("按季度", "quarter"), ("按年", "year")):
            self.granularity_combo.addItem(text, value)
        self.granularity_combo.setCursor(Qt.PointingHandCursor)
        self.granularity_combo.setFixedWidth(110)
        style_combo_popup(self.granularity_combo)
        self.granularity_combo.currentIndexChanged.connect(self._on_granularity_changed)
        curve_row.addWidget(self.granularity_combo)
        layout.addLayout(curve_row)

        self.curve_widget = SpeciesCurveWidget()
        layout.addWidget(self.curve_widget)
        self.curve_warning = QLabel()
        self.curve_warning.setWordWrap(True)
        self.curve_warning.setStyleSheet("font-size: 12px; color: #e0a040;")
        self.curve_warning.hide()
        layout.addWidget(self.curve_warning)

        layout.addSpacing(8)

        section = QLabel("各鸟种记录详情")
        section.setStyleSheet("font-size: 15px; font-weight: 400; color: #ccc;")
        layout.addWidget(section)

        self.stats_table = QTableWidget()
        self.stats_table.setColumnCount(len(STATS_COLUMNS))
        self.stats_table.setHorizontalHeaderLabels(STATS_COLUMNS)
        self.stats_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.stats_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.stats_table.verticalHeader().setVisible(False)
        self.stats_table.setShowGrid(False)
        self.stats_table.setSortingEnabled(False)
        self.stats_table.setMinimumHeight(300)
        setup_table_columns(self.stats_table, STATS_KEYS, STATS_LAYOUT)
        layout.addWidget(self.stats_table, 1)

        scroll.setWidget(form)
        outer.addWidget(scroll, 1)
        attach_column_menu(self.stats_table, STATS_KEYS, STATS_LAYOUT, on_auto=self.fit_columns)

    def fit_columns(self):
        if getattr(self, "_fitting_columns", False):
            return
        self._fitting_columns = True
        try:
            metrics = QFontMetrics(self.stats_table.font())
            overrides = {
                "date": max(STATS_LAYOUT["date"]["fixed"],
                            metrics.horizontalAdvance("2026-09-30") + 2 * ITEM_H_PADDING + 4),
                "count": max(STATS_LAYOUT["count"]["fixed"],
                             metrics.horizontalAdvance("记录次数") + 2 * ITEM_H_PADDING + 4),
            }
            fit_columns(self.stats_table, STATS_KEYS, STATS_LAYOUT, overrides=overrides)
        finally:
            self._fitting_columns = False

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_columns()

    def _add_card(self, parent_layout, label_text, attr_name, number_color):
        card = QFrame()
        card.setObjectName("statCard")
        card.setStyleSheet(
            "QFrame#statCard { background: rgba(255,255,255,0.03); border-radius: 10px; "
            "border: 1px solid rgba(255,255,255,0.06); }"
        )

        cl = QVBoxLayout(card)
        cl.setContentsMargins(12, 14, 12, 14)
        cl.setSpacing(4)

        num = QLabel("—")
        num.setAlignment(Qt.AlignCenter)
        num.setStyleSheet(f"font-size: 26px; font-weight: 700; color: {number_color};")
        setattr(self, attr_name, num)
        cl.addWidget(num)

        lbl = QLabel(label_text)
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setStyleSheet("font-size: 12px; color: #999;")
        cl.addWidget(lbl)

        parent_layout.addWidget(card)

    def current_granularity(self) -> str:
        if hasattr(self, "granularity_combo"):
            return self.granularity_combo.currentData() or "day"
        return "day"

    def _on_granularity_changed(self, *_):
        self._refresh_curve()

    def _refresh_curve(self):
        timeline = self.db.species_timeline(self.current_granularity())
        self.curve_widget.set_timeline(timeline)
        invalid_count = len(timeline.get("invalid_records", []))
        self.curve_warning.setText(
            f"有 {invalid_count} 条记录的日期无法识别，未计入时间曲线；"
            "历史鸟种总数与记录数仍包含这些记录。请编辑这些记录修正日期。"
            if invalid_count else ""
        )
        self.curve_warning.setVisible(bool(invalid_count))

    def refresh(self):
        self.total_species.setText(str(self.db.total_species_count()))
        self.total_records.setText(str(self.db.total_records_count()))
        self.level1.setText(str(self.db.count_protection_level("一级")))
        self.level2.setText(str(self.db.count_protection_level("二级")))
        self._refresh_curve()

        species_stats = self.db.get_species_stats()
        self.stats_table.setSortingEnabled(False)
        self.stats_table.setRowCount(len(species_stats))
        for i, s in enumerate(species_stats):
            name_item = TableItem(s["species_name"], sort_value=_pinyin_key(s["species_name"]))
            self.stats_table.setItem(i, 0, name_item)

            count_item = TableItem(str(s["record_count"]), sort_value=s["record_count"])
            count_item.setTextAlignment(Qt.AlignCenter)
            self.stats_table.setItem(i, 1, count_item)

            date_item = TableItem(s["first_date"], sort_value=s["first_date"])
            self.stats_table.setItem(i, 2, date_item)

            loc_item = TableItem(s["first_location"] or "", sort_value=_pinyin_key(s["first_location"] or ""))
            self.stats_table.setItem(i, 3, loc_item)

            for col in range(self.stats_table.columnCount()):
                item = self.stats_table.item(i, col)
                if item is not None:
                    item.setToolTip(item.text())
            self.stats_table.setRowHeight(i, 40)

        self.stats_table.setSortingEnabled(True)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.db = Database()
        self.setWindowTitle("Bird Recorder — 鸟类观察记录系统")
        self.setMinimumSize(1000, 600)
        self.resize(1180, 720)
        self.setStyleSheet(MAIN_STYLE)

        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(250)
        self._search_timer.timeout.connect(lambda: self.load_records(self.search_input.text()))

        central = QWidget()
        self.setCentralWidget(central)
        layout = QHBoxLayout(central)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(24)

        self.sidebar = self._create_sidebar()
        layout.addWidget(self.sidebar)

        self.stack = QStackedWidget()
        self.records_page = self._create_records_page()
        self.stats_page = StatsPage(self.db)
        self.stack.addWidget(self.records_page)
        self.stack.addWidget(self.stats_page)
        layout.addWidget(self.stack, 1)

        self.load_records()

    def closeEvent(self, event):
        self.db.close()
        QApplication.quit()
        event.accept()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_columns()
        if hasattr(self, "stats_page"):
            self.stats_page.fit_columns()

    def showEvent(self, event):
        super().showEvent(event)
        # 首次显示后表格可视宽度才确定，这时再分配一次列宽
        self._fit_columns()

    def _column_overrides(self):
        """按实际字体/按钮尺寸算出的列宽下限。

        - “操作”列按“查看/编辑/删除”按钮的实际需要放宽，避免不同字体/缩放下按钮被压扁；
        - “#”和“日期”列按真实字体测量：单元格左右还有 padding，宽度不足时两位数编号
          和完整日期会被省略成“…”甚至空白（旧版本踩过这个坑）。
        """
        overrides = {}
        cell = self.table.cellWidget(0, self.table.columnCount() - 1)
        if cell is not None:
            overrides["actions"] = max(COLUMN_LAYOUT["actions"]["fixed"],
                                       cell.sizeHint().width() + 8)
        metrics = QFontMetrics(self.table.font())
        cell_padding = 2 * ITEM_H_PADDING + 4
        overrides["no"] = max(COLUMN_LAYOUT["no"]["fixed"],
                              metrics.horizontalAdvance("000") + cell_padding)
        overrides["date"] = max(COLUMN_LAYOUT["date"]["fixed"],
                                metrics.horizontalAdvance("2026-09-30") + cell_padding)
        return overrides

    def _fit_columns(self):
        if not hasattr(self, "table") or getattr(self, "_fitting_columns", False):
            return
        self._fitting_columns = True
        try:
            fit_columns(self.table, COLUMN_KEYS, COLUMN_LAYOUT, overrides=self._column_overrides())
        finally:
            self._fitting_columns = False

    def _create_sidebar(self):
        widget = QWidget()
        widget.setObjectName("sidebar")
        widget.setMinimumWidth(160)
        widget.setMaximumWidth(300)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        title = QLabel("BIRD\nRECORDER")
        title.setStyleSheet(
            "font-size: 22px; font-weight: 300; color: #e8d5b7; "
            "letter-spacing: 4px; padding: 24px 16px 12px;"
        )
        layout.addWidget(title)

        self.nav_records = QPushButton("  观鸟记录")
        self.nav_records.setCheckable(True)
        self.nav_records.setChecked(True)
        self.nav_records.setCursor(Qt.PointingHandCursor)
        self.nav_records.setObjectName("navBtn")
        self.nav_records.setStyleSheet("""
            QPushButton { text-align: left; padding: 12px 18px; border: none;
                border-left: 3px solid transparent; background: transparent;
                color: #aaa; font-size: 15px; }
            QPushButton:hover { background: rgba(255,255,255,0.04); color: #ccc; }
            QPushButton:checked { background: rgba(255,255,255,0.06);
                border-left: 3px solid #e8d5b7; color: #e8d5b7; }
        """)
        self.nav_records.clicked.connect(lambda: self._switch_page(0))
        layout.addWidget(self.nav_records)

        self.nav_stats = QPushButton("  数据统计")
        self.nav_stats.setCheckable(True)
        self.nav_stats.setChecked(False)
        self.nav_stats.setCursor(Qt.PointingHandCursor)
        self.nav_stats.setObjectName("navBtn")
        self.nav_stats.setStyleSheet(self.nav_records.styleSheet())
        self.nav_stats.clicked.connect(lambda: self._switch_page(1))
        layout.addWidget(self.nav_stats)

        layout.addStretch()
        return widget

    def _switch_page(self, index: int):
        self.nav_records.setChecked(index == 0)
        self.nav_stats.setChecked(index == 1)
        if index == 1:
            self.stats_page.refresh()
        else:
            self._fit_columns()
        self.stack.setCurrentIndex(index)

    def _create_records_page(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(18)

        toolbar = QHBoxLayout()
        title = QLabel("观鸟记录")
        title.setStyleSheet("font-size: 20px; font-weight: 400; color: #e0e0e0;")
        toolbar.addWidget(title)
        toolbar.addStretch()

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("搜索地址、鸟种...")
        self.search_input.setMinimumWidth(200)
        self.search_input.setMaximumWidth(400)
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(lambda _: self._search_timer.start())
        toolbar.addWidget(self.search_input)

        add_btn = QPushButton("+ 新建记录")
        add_btn.setObjectName("btnPrimary")
        add_btn.setCursor(Qt.PointingHandCursor)
        add_btn.clicked.connect(self._on_add_record)
        toolbar.addWidget(add_btn)

        layout.addLayout(toolbar)

        self.table = QTableWidget()
        self.table.setColumnCount(len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setSortingEnabled(True)
        setup_table_columns(self.table, COLUMN_KEYS, COLUMN_LAYOUT)
        self._renumber_pending = False
        # 默认排序：日期降序（与数据库取数顺序一致），“#”列只是行号，点它就回到这个顺序
        self._default_sort = [2, Qt.DescendingOrder]
        self.table.sortItems(self._default_sort[0], self._default_sort[1])
        self.table.horizontalHeader().sortIndicatorChanged.connect(self._on_sort_indicator_changed)
        attach_column_menu(self.table, COLUMN_KEYS, COLUMN_LAYOUT, on_auto=self._fit_columns)
        layout.addWidget(self.table)

        return widget

    def load_records(self, search_text=""):
        records = self.db.get_all_records()
        species_map = self.db.species_names_by_record()
        needle = (search_text or "").strip().casefold()
        if needle:
            filtered = []
            for r in records:
                names = species_map.get(r.id, [])
                if (needle in (r.location or "").casefold() or
                        any(needle in n.casefold() for n in names)):
                    filtered.append(r)
            records = filtered

        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(records))
        for i, rec in enumerate(records):
            names = species_map.get(rec.id, [])
            species_count = len(names)
            preview = "、".join(names[:4])
            if species_count > 4:
                preview += "…"
            species_display = f"{species_count}种  {preview}" if names else "0种"
            species_tooltip = (
                f"共 {species_count} 种：\n" + "\n".join(f"{n + 1}. {name}" for n, name in enumerate(names))
                if names else "本次记录没有鸟种"
            )

            self._set_cell(i, 0, str(i + 1), sort_value=i, color="#666")
            self._set_cell(i, 1, rec.location, sort_value=_pinyin_key(rec.location), tooltip=rec.location)
            self._set_cell(i, 2, rec.date, sort_value=rec.date)
            self._set_cell(i, 3, species_display, sort_value=species_count, tooltip=species_tooltip)
            self._set_cell(i, 4, rec.equipment, sort_value=_pinyin_key(rec.equipment),
                           color="#888", tooltip=rec.equipment)

            btn_widget = self._make_action_widget(rec.id)
            self.table.setCellWidget(i, 5, btn_widget)
            self.table.setRowHeight(i, 56)

        self.table.setSortingEnabled(True)
        self._fit_columns()
        self._renumber_rows()

    def _make_action_widget(self, record_id):
        btn_widget = QWidget()
        btn_layout = QHBoxLayout(btn_widget)
        btn_layout.setContentsMargins(4, 4, 4, 4)
        btn_layout.setSpacing(6)

        view_btn = QPushButton("查看")
        view_btn.setStyleSheet(
            "QPushButton { background: rgba(100,180,255,0.1); border: 1px solid rgba(100,180,255,0.2); "
            "border-radius: 4px; padding: 5px 8px; font-size: 12px; color: #88c8ff; }"
            "QPushButton:hover { background: rgba(100,180,255,0.2); }"
        )
        view_btn.setCursor(Qt.PointingHandCursor)
        view_btn.clicked.connect(lambda ch, rid=record_id: self._on_view_record(rid))
        btn_layout.addWidget(view_btn)

        edit_btn = QPushButton("编辑")
        edit_btn.setStyleSheet(
            "QPushButton { background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.1); "
            "border-radius: 4px; padding: 5px 8px; font-size: 12px; color: #aaa; }"
            "QPushButton:hover { background: rgba(255,255,255,0.12); }"
        )
        edit_btn.setCursor(Qt.PointingHandCursor)
        edit_btn.clicked.connect(lambda ch, rid=record_id: self._on_edit_record(rid))
        btn_layout.addWidget(edit_btn)

        del_btn = QPushButton("删除")
        del_btn.setStyleSheet(
            "QPushButton { background: rgba(220,80,80,0.12); border: 1px solid rgba(220,80,80,0.25); "
            "border-radius: 4px; padding: 5px 8px; font-size: 12px; color: #e07070; }"
            "QPushButton:hover { background: rgba(220,80,80,0.25); }"
        )
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.clicked.connect(lambda ch, rid=record_id: self._on_delete_record(rid))
        btn_layout.addWidget(del_btn)

        # 固定住按钮尺寸：布局不得把它们压到小于这个值，否则文字会被裁掉
        for btn in (view_btn, edit_btn, del_btn):
            btn.setMinimumSize(46, 30)
            btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            btn.setToolTip(btn.text())

        btn_layout.addStretch()
        return btn_widget

    def _set_cell(self, row, col, text, sort_value=None, color=None, tooltip=None):
        item = TableItem(text, sort_value=sort_value)
        if color:
            item.setForeground(QColor(color))
        item.setToolTip(tooltip if tooltip is not None else text)
        self.table.setItem(row, col, item)

    def _on_sort_indicator_changed(self, column, order):
        """“#”只是行号，不参与排序：点到它就把排序恢复成默认的“日期降序”。"""
        if column == 0:
            default_column, default_order = self._default_sort
            QTimer.singleShot(0, lambda: self.table.sortItems(default_column, default_order))
        self._schedule_renumber()

    def _schedule_renumber(self, *_):
        """排序完成后重排序号。

        不能在 Qt 正在排序的过程中改单元格数据（实测会直接触发访问冲突/崩溃），
        所以延后到事件循环的下一轮执行。
        """
        if self._renumber_pending:
            return
        self._renumber_pending = True
        QTimer.singleShot(0, self._renumber_rows)

    def _renumber_rows(self):
        """重排序号，避免排序后“#”列与行内容对不上。"""
        self._renumber_pending = False
        was_sorting = self.table.isSortingEnabled()
        self.table.setSortingEnabled(False)  # 改单元格时不要再触发一次排序
        try:
            for row in range(self.table.rowCount()):
                item = self.table.item(row, 0)
                if item is None:
                    continue
                text = str(row + 1)
                if item.text() != text:
                    item.setText(text)
                item.setData(Qt.UserRole, row)
        finally:
            if was_sorting:
                self.table.setSortingEnabled(True)

    def _get_species_names(self, record_id, limit=999):
        names = [s.species_name for s in self.db.get_species_by_record(record_id)]
        return names[:limit] if limit else names

    def _on_search(self, text):
        self._search_timer.start()

    def _on_view_record(self, record_id):
        record = self.db.get_record_by_id(record_id)
        species = self.db.get_species_by_record(record_id)
        if record:
            dialog = ViewRecordDialog(self.db, record, species)
            dialog.exec_()

    def _on_add_record(self):
        dialog = RecordDialog(self.db)
        if dialog.exec_():
            self.load_records(self.search_input.text())

    def _on_edit_record(self, record_id):
        dialog = RecordDialog(self.db, record_id)
        if dialog.exec_():
            self.load_records(self.search_input.text())

    def _on_delete_record(self, record_id):
        record = self.db.get_record_by_id(record_id)
        if record is None:
            self.load_records(self.search_input.text())
            return
        reply = QMessageBox.question(
            self, "确认删除",
            f"确定要删除这条观鸟记录吗？\n\n{record.date}  {record.location}\n"
            f"（该记录的 {self.db.record_species_count(record_id)} 种鸟种也会一并删除）",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            try:
                self.db.delete_record(record_id)
            except Exception as exc:
                QMessageBox.critical(self, "删除失败", f"删除记录时出错：{exc}")
            self.load_records(self.search_input.text())
