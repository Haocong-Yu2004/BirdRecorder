# 鸟类观察记录系统 实现计划

> **For agentic workers:** 使用 inline execution 模式执行本计划。

**目标：** 构建一个 PyQt5 桌面应用，用于记录观鸟活动、读取 RAW 照片 EXIF、匹配中国鸟类名录、自动判定"加新"、统计种类总数。

**架构：** 数据层（SQLite + XLS 名录解析）→ 服务层（EXIF 读取、名录匹配、加新判定）→ UI 层（PyQt5 深色主题）

**技术栈：** Python 3.10, PyQt5, sqlite3, exifread, xlrd, PyInstaller

## 全局约束

- 所有代码文件无中文注释（AGENTS.md 规则），但 UI 界面文本为中文
- Python 3.10 位于 `C:\Program Files\Python310\python.exe`
- 鸟类名录 XLS 位于 `F:\YHC\opencode\projects\bird\中国观鸟年报-中国鸟类名录_v12.0.xls`
- ffmpeg 位于 `D:\ffmpeg\bin\ffmpeg.exe`（备用）
- exiftool 位于 `D:\Timelapse Toolbox\TimelapseToolbox\resources\extraResources\exiftool.exe`（备用）
- 包管理：使用 `pip` 安装依赖

---

### Task 1: 数据模型与鸟类名录解析

**文件:**
- 创建: `bird_app/models.py`
- 创建: `bird_app/checklist.py`

**接口:**
- Produces: `models.py` 中的 dataclass 定义，供所有后续任务引用
- Produces: `checklist.py` 中的 `BirdChecklist` 类，供 Task 3(database) 和 Task 6(record_dialog) 使用

- [ ] **Step 0: 创建包初始化文件**

```bash
New-Item -ItemType File -Path "F:\YHC\opencode\projects\bird\bird_app\__init__.py" -Force | Out-Null
New-Item -ItemType File -Path "F:\YHC\opencode\projects\bird\bird_app\ui\__init__.py" -Force | Out-Null
```

- [ ] **Step 1: 创建 models.py**

```python
from dataclasses import dataclass
from typing import Optional

@dataclass
class Record:
    id: Optional[int] = None
    location: str = ""
    date: str = ""
    equipment: str = ""
    notes: str = ""
    created_at: str = ""

@dataclass
class Species:
    id: Optional[int] = None
    record_id: Optional[int] = None
    species_name: str = ""
    matched_name: Optional[str] = None
    english_name: Optional[str] = None
    iucn_status: Optional[str] = None
    protection_level: Optional[str] = None
    is_lifer: bool = False

@dataclass
class BirdInfo:
    chinese_name: str
    english_name: str
    scientific_name: str
    iucn_status: str
    protection_level: str
```

- [ ] **Step 2: 创建 checklist.py**

```python
import xlrd
import difflib
from typing import Dict, List, Optional
from .models import BirdInfo

XL_PATH = r"F:\YHC\opencode\projects\bird\中国观鸟年报-中国鸟类名录_v12.0.xls"

class BirdChecklist:
    def __init__(self):
        self._index: Dict[str, BirdInfo] = {}
        self._load()

    def _load(self):
        wb = xlrd.open_workbook(XL_PATH)
        sheet = wb.sheet_by_name("Checklist_12.0")
        for r in range(9, sheet.nrows):
            ch = str(sheet.cell_value(r, 2)).strip()
            if not ch or ch in ("", "None"):
                continue
            info = BirdInfo(
                chinese_name=ch,
                english_name=str(sheet.cell_value(r, 3)).strip(),
                scientific_name=str(sheet.cell_value(r, 1)).strip(),
                iucn_status=str(sheet.cell_value(r, 4)).strip(),
                protection_level=str(sheet.cell_value(r, 5)).strip(),
            )
            self._index[ch] = info

    def exact_match(self, name: str) -> Optional[BirdInfo]:
        return self._index.get(name)

    def fuzzy_match(self, name: str) -> Optional[BirdInfo]:
        candidates = difflib.get_close_matches(name, self._index.keys(), n=1, cutoff=0.6)
        if candidates:
            return self._index[candidates[0]]
        return None

    def search(self, name: str) -> Optional[BirdInfo]:
        result = self.exact_match(name)
        if result:
            return result
        return self.fuzzy_match(name)

    def all_names(self) -> List[str]:
        return list(self._index.keys())
```

- [ ] **Step 3: 验证 checklist 加载**

```bash
& "C:\Program Files\Python310\python.exe" -c "import sys; sys.path.insert(0,'F:\YHC\opencode\projects\bird'); from bird_app.checklist import BirdChecklist; c=BirdChecklist(); print(len(c.all_names()), 'species loaded'); print(c.search('绿头鸭'))"
```

---

### Task 2: EXIF 读取模块

**文件:**
- 创建: `bird_app/exif_reader.py`

**接口:**
- Produces: `read_date_from_exif(path) -> str` 和 `read_equipment_from_exif(path) -> str`
- Consumes: 外部 RAW 照片文件路径

- [ ] **Step 1: 创建 exif_reader.py**

```python
import os
import subprocess
from typing import Optional

EXIFTOOL_PATH = r"D:\Timelapse Toolbox\TimelapseToolbox\resources\extraResources\exiftool.exe"

def _read_with_exifread(filepath: str, tag: str) -> Optional[str]:
    try:
        import exifread
        with open(filepath, "rb") as f:
            tags = exifread.process_file(f, details=False)
        if tag in tags:
            return str(tags[tag])
    except Exception:
        pass
    return None

def _read_with_exiftool(filepath: str, tag: str) -> Optional[str]:
    try:
        if not os.path.isfile(EXIFTOOL_PATH):
            return None
        result = subprocess.run(
            [EXIFTOOL_PATH, f"-{tag}", "-s3", filepath],
            capture_output=True, text=True, timeout=10
        )
        val = result.stdout.strip()
        return val if val else None
    except Exception:
        return None

def read_date_from_exif(filepath: str) -> Optional[str]:
    val = _read_with_exifread(filepath, "EXIF DateTimeOriginal")
    if val:
        parts = val.split()
        if parts:
            return parts[0].replace(":", "-")
    val = _read_with_exiftool(filepath, "DateTimeOriginal")
    if val:
        return val[:10].replace(":", "-")
    return None

def read_equipment_from_exif(filepath: str) -> Optional[str]:
    make = _read_with_exifread(filepath, "Image Make") or _read_with_exiftool(filepath, "Make") or ""
    model = _read_with_exifread(filepath, "Image Model") or _read_with_exiftool(filepath, "Model") or ""
    lens = _read_with_exifread(filepath, "EXIF LensModel") or _read_with_exiftool(filepath, "Lens") or ""
    parts = [p for p in [make.strip(), model.strip(), lens.strip()] if p]
    return " · ".join(parts) if parts else None
```

- [ ] **Step 2: 验证 EXIF 读取**

```bash
# 挑一张 RAW 照片测试（用户需要提供路径）
& "C:\Program Files\Python310\python.exe" -c "import sys; sys.path.insert(0,'F:\YHC\opencode\projects\bird'); from bird_app.exif_reader import read_date_from_exif, read_equipment_from_exif; print('Module loaded OK')"
```

---

### Task 3: 数据库层

**文件:**
- 创建: `bird_app/database.py`

**接口:**
- Produces: `Database` 类（CRUD + 统计 + 加新判定）
- Consumes: `models.py` 的 Record/Species，`checklist.py` 的 BirdChecklist（进行名录匹配）

- [ ] **Step 1: 创建 database.py**

```python
import sqlite3
import os
from typing import List, Optional, Tuple
from .models import Record, Species, BirdInfo

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "bird_records.db")

class Database:
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._create_tables()

    def _create_tables(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                location TEXT NOT NULL,
                date TEXT NOT NULL,
                equipment TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                created_at TEXT DEFAULT (datetime('now','localtime'))
            );
            CREATE TABLE IF NOT EXISTS record_species (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                record_id INTEGER NOT NULL,
                species_name TEXT NOT NULL,
                matched_name TEXT,
                english_name TEXT,
                iucn_status TEXT,
                protection_level TEXT,
                is_lifer INTEGER DEFAULT 0,
                FOREIGN KEY (record_id) REFERENCES records(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_species_record ON record_species(record_id);
            CREATE INDEX IF NOT EXISTS idx_species_name ON record_species(species_name);
        """)
        self.conn.commit()

    def add_record(self, record: Record, species_list: List[Species]) -> int:
        cur = self.conn.execute(
            "INSERT INTO records (location, date, equipment, notes) VALUES (?, ?, ?, ?)",
            (record.location, record.date, record.equipment, record.notes)
        )
        record_id = cur.lastrowid
        for sp in species_list:
            sp.record_id = record_id
            sp.is_lifer = self._is_lifer(sp.species_name, record_id)
            self.conn.execute(
                "INSERT INTO record_species (record_id, species_name, matched_name, english_name, iucn_status, protection_level, is_lifer) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (sp.record_id, sp.species_name, sp.matched_name, sp.english_name, sp.iucn_status, sp.protection_level, int(sp.is_lifer))
            )
        self.conn.commit()
        return record_id

    def update_record(self, record: Record, species_list: List[Species]):
        self.conn.execute(
            "UPDATE records SET location=?, date=?, equipment=?, notes=? WHERE id=?",
            (record.location, record.date, record.equipment, record.notes, record.id)
        )
        self.conn.execute("DELETE FROM record_species WHERE record_id=?", (record.id,))
        for sp in species_list:
            sp.record_id = record.id
            sp.is_lifer = self._is_lifer(sp.species_name, record.id)
            self.conn.execute(
                "INSERT INTO record_species (record_id, species_name, matched_name, english_name, iucn_status, protection_level, is_lifer) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (sp.record_id, sp.species_name, sp.matched_name, sp.english_name, sp.iucn_status, sp.protection_level, int(sp.is_lifer))
            )
        self.conn.commit()

    def delete_record(self, record_id: int):
        self.conn.execute("DELETE FROM record_species WHERE record_id=?", (record_id,))
        self.conn.execute("DELETE FROM records WHERE id=?", (record_id,))
        self.conn.commit()

    def get_all_records(self) -> List[Record]:
        rows = self.conn.execute("SELECT * FROM records ORDER BY date DESC, created_at DESC").fetchall()
        return [Record(**dict(r)) for r in rows]

    def get_record_by_id(self, record_id: int) -> Optional[Record]:
        row = self.conn.execute("SELECT * FROM records WHERE id=?", (record_id,)).fetchone()
        if row:
            return Record(**dict(row))
        return None

    def get_species_by_record(self, record_id: int) -> List[Species]:
        rows = self.conn.execute("SELECT * FROM record_species WHERE record_id=?", (record_id,)).fetchall()
        return [Species(**dict(r)) for r in rows]

    def total_species_count(self) -> int:
        row = self.conn.execute("SELECT COUNT(DISTINCT species_name) AS cnt FROM record_species").fetchone()
        return row["cnt"] if row else 0

    def record_species_count(self, record_id: int) -> int:
        row = self.conn.execute("SELECT COUNT(DISTINCT species_name) AS cnt FROM record_species WHERE record_id=?", (record_id,)).fetchone()
        return row["cnt"] if row else 0

    def _is_lifer(self, species_name: str, current_record_id: int) -> bool:
        row = self.conn.execute(
            "SELECT COUNT(*) AS cnt FROM record_species WHERE species_name=? AND record_id<?",
            (species_name, current_record_id)
        ).fetchone()
        return row["cnt"] == 0

    def check_is_lifer(self, species_name: str, exclude_record_id: Optional[int] = None) -> bool:
        if exclude_record_id:
            row = self.conn.execute(
                "SELECT COUNT(*) AS cnt FROM record_species WHERE species_name=? AND record_id<?",
                (species_name, exclude_record_id)
            ).fetchone()
        else:
            row = self.conn.execute(
                "SELECT COUNT(*) AS cnt FROM record_species WHERE species_name=?", (species_name,)
            ).fetchone()
        return row["cnt"] == 0

    def close(self):
        self.conn.close()
```

---

### Task 4: UI 样式表

**文件:**
- 创建: `bird_app/ui/styles.py`

- [ ] **Step 1: 创建 styles.py**

```python
MAIN_STYLE = """
/* Global */
QWidget {
    background-color: #1a1a2e;
    color: #e0e0e0;
    font-family: "Microsoft YaHei", "Segoe UI", sans-serif;
    font-size: 13px;
}

/* Main window */
QMainWindow {
    background-color: #1a1a2e;
}

/* Sidebar */
#sidebar {
    background-color: rgba(255,255,255,0.03);
    border-radius: 12px;
    padding: 0px;
}

#sidebar QPushButton {
    text-align: left;
    padding: 10px 16px;
    border: none;
    border-left: 3px solid transparent;
    background: transparent;
    color: #aaa;
    font-size: 14px;
}

#sidebar QPushButton:hover {
    background: rgba(255,255,255,0.04);
    color: #ccc;
}

#sidebar QPushButton:checked {
    background: rgba(255,255,255,0.06);
    border-left: 3px solid #e8d5b7;
    color: #e8d5b7;
}

/* Stat cards */
#statCard {
    background: rgba(255,255,255,0.04);
    border-radius: 10px;
    padding: 14px;
}
#statNumber {
    font-size: 28px;
    font-weight: 700;
    color: #e8d5b7;
}
#statLabel {
    font-size: 11px;
    color: #888;
    text-transform: uppercase;
    letter-spacing: 1px;
}

/* Table */
QTableWidget {
    background: rgba(255,255,255,0.02);
    border: none;
    border-radius: 10px;
    gridline-color: rgba(255,255,255,0.04);
    selection-background-color: rgba(232,213,183,0.15);
}
QTableWidget::item {
    padding: 10px 14px;
    border-bottom: 1px solid rgba(255,255,255,0.03);
}
QHeaderView::section {
    background: rgba(0,0,0,0.2);
    color: #888;
    padding: 10px 14px;
    border: none;
    border-bottom: 1px solid rgba(255,255,255,0.06);
    font-size: 12px;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    font-weight: 500;
}

/* Buttons */
QPushButton {
    border-radius: 8px;
    padding: 8px 18px;
    font-size: 13px;
}
QPushButton#btnPrimary {
    background: #e8d5b7;
    color: #1a1a2e;
    border: none;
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

/* Input fields */
QLineEdit, QTextEdit, QComboBox {
    padding: 10px 14px;
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 8px;
    background: rgba(0,0,0,0.2);
    color: #e0e0e0;
    font-size: 14px;
}
QLineEdit:focus, QTextEdit:focus {
    border-color: #e8d5b7;
}

/* Dialog */
QDialog {
    background: #1a2744;
    border-radius: 16px;
}

/* Scroll bar */
QScrollBar:vertical {
    background: rgba(255,255,255,0.02);
    width: 8px;
    border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: rgba(255,255,255,0.1);
    border-radius: 4px;
    min-height: 30px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

/* Tags */
#tagLifer {
    background: rgba(232,213,183,0.15);
    color: #e8d5b7;
    border-radius: 3px;
    padding: 1px 6px;
    font-size: 10px;
    font-weight: 700;
}
#tagSpecies {
    background: rgba(100,200,100,0.15);
    color: #8cd48c;
    border-radius: 3px;
    padding: 1px 6px;
    font-size: 11px;
}
"""
```

---

### Task 5: 主窗口

**文件:**
- 创建: `bird_app/ui/main_window.py`

**依赖:** Task 3 (Database), Task 4 (styles)

- [ ] **Step 1: 创建 main_window.py**

MainWindow 包含：侧栏（导航 + 统计卡）、工具栏（搜索 + 新建）、记录列表表格

```python
import os
import sys
from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QLineEdit,
    QLabel, QFrame, QMessageBox, QAbstractItemView
)
from PyQt5.QtCore import Qt, QSize
from PyQt5.QtGui import QFont, QIcon

from ..database import Database
from ..models import Record
from .styles import MAIN_STYLE
from .record_dialog import RecordDialog


COLUMNS = ["#", "地址", "日期", "鸟种", "器材", "操作"]


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.db = Database()
        self.setWindowTitle("Bird Recorder — 鸟类观察记录系统")
        self.setMinimumSize(1100, 680)
        self.setStyleSheet(MAIN_STYLE)

        central = QWidget()
        self.setCentralWidget(central)
        layout = QHBoxLayout(central)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(20)

        # Sidebar
        sidebar = self._create_sidebar()
        layout.addWidget(sidebar)

        # Main area
        main_area = self._create_main_area()
        layout.addWidget(main_area, 1)

        self.load_records()

    def _create_sidebar(self):
        widget = QWidget()
        widget.setObjectName("sidebar")
        widget.setFixedWidth(200)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        title = QLabel("🦅 BIRD\nRECORDER")
        title.setStyleSheet("font-size: 18px; font-weight: 300; color: #e8d5b7; letter-spacing: 4px; padding: 20px 16px 8px;")
        layout.addWidget(title)

        nav_btns = [
            ("📋  观鸟记录", True),
            ("📊  数据统计", False),
            ("📖  鸟类名录", False),
            ("⚙️  设置", False),
        ]
        for text, checked in nav_btns:
            btn = QPushButton(text)
            btn.setCheckable(True)
            btn.setChecked(checked)
            btn.setObjectName("navBtn")
            btn.setCursor(Qt.PointingHandCursor)
            layout.addWidget(btn)

        layout.addWidget(self._make_h_line())

        self.stat_total_label = QLabel("0")
        self.stat_total_label.setObjectName("statNumber")
        self.stat_total_label.setAlignment(Qt.AlignCenter)

        stat_total_card = QFrame()
        stat_total_card.setObjectName("statCard")
        sc = QVBoxLayout(stat_total_card)
        sc.setContentsMargins(14, 14, 14, 14)
        sc.addWidget(self.stat_total_label)
        lbl = QLabel("历史鸟种总数")
        lbl.setObjectName("statLabel")
        lbl.setAlignment(Qt.AlignCenter)
        sc.addWidget(lbl)
        layout.addWidget(stat_total_card)

        self.stat_records_label = QLabel("0")
        self.stat_records_label.setObjectName("statNumber")
        self.stat_records_label.setAlignment(Qt.AlignCenter)

        stat_rec_card = QFrame()
        stat_rec_card.setObjectName("statCard")
        sc2 = QVBoxLayout(stat_rec_card)
        sc2.setContentsMargins(14, 14, 14, 14)
        sc2.addWidget(self.stat_records_label)
        lbl2 = QLabel("观鸟记录数")
        lbl2.setObjectName("statLabel")
        lbl2.setAlignment(Qt.AlignCenter)
        sc2.addWidget(lbl2)
        layout.addWidget(stat_rec_card)

        layout.addStretch()
        return widget

    def _make_h_line(self):
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setStyleSheet("color: rgba(255,255,255,0.06);")
        return line

    def _create_main_area(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        # Toolbar
        toolbar = QHBoxLayout()
        title = QLabel("观鸟记录")
        title.setStyleSheet("font-size: 18px; font-weight: 400; color: #e0e0e0;")
        toolbar.addWidget(title)
        toolbar.addStretch()

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔍  搜索地址、鸟种...")
        self.search_input.setFixedWidth(260)
        self.search_input.textChanged.connect(self._on_search)
        toolbar.addWidget(self.search_input)

        add_btn = QPushButton("＋ 新建记录")
        add_btn.setObjectName("btnPrimary")
        add_btn.setCursor(Qt.PointingHandCursor)
        add_btn.clicked.connect(self._on_add_record)
        toolbar.addWidget(add_btn)

        layout.addLayout(toolbar)

        # Table
        self.table = QTableWidget()
        self.table.setColumnCount(len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setColumnWidth(0, 40)
        self.table.setColumnWidth(2, 100)
        self.table.setColumnWidth(4, 200)
        self.table.setColumnWidth(5, 80)
        layout.addWidget(self.table)

        return widget

    def load_records(self, search_text: str = ""):
        records = self.db.get_all_records()
        if search_text:
            records = [r for r in records if search_text.lower() in r.location.lower()
                       or search_text in self._get_species_names(r.id)]

        self.stat_total_label.setText(str(self.db.total_species_count()))
        self.stat_records_label.setText(str(len(records)))

        self.table.setRowCount(len(records))
        for i, rec in enumerate(records):
            species_count = self.db.record_species_count(rec.id)
            species_names = self._get_species_names(rec.id, limit=3)
            species_display = f"{species_count}种  " + ", ".join(sn[:6] for sn in species_names)
            if species_count > 3:
                species_display += "..."

            self.table.setItem(i, 0, QTableWidgetItem(str(i + 1)))
            self.table.setItem(i, 1, QTableWidgetItem(rec.location))
            self.table.setItem(i, 2, QTableWidgetItem(rec.date))
            self.table.setItem(i, 3, QTableWidgetItem(species_display))
            self.table.setItem(i, 4, QTableWidgetItem(rec.equipment))

            # Edit/Delete buttons
            btn_widget = QWidget()
            btn_layout = QHBoxLayout(btn_widget)
            btn_layout.setContentsMargins(2, 2, 2, 2)
            btn_layout.setSpacing(4)

            edit_btn = QPushButton("✏️")
            edit_btn.setFixedSize(28, 28)
            edit_btn.setStyleSheet("background: none; border: none; font-size: 14px;")
            edit_btn.setCursor(Qt.PointingHandCursor)
            _rid = rec.id
            edit_btn.clicked.connect(lambda ch, rid=_rid: self._on_edit_record(rid))
            btn_layout.addWidget(edit_btn)

            del_btn = QPushButton("🗑️")
            del_btn.setFixedSize(28, 28)
            del_btn.setStyleSheet("background: none; border: none; font-size: 14px;")
            del_btn.setCursor(Qt.PointingHandCursor)
            del_btn.clicked.connect(lambda ch, rid=_rid: self._on_delete_record(rid))
            btn_layout.addWidget(del_btn)

            btn_layout.addStretch()
            self.table.setCellWidget(i, 5, btn_widget)

            self.table.setRowHeight(i, 48)

    def _get_species_names(self, record_id: int, limit: int = 999) -> list:
        species = self.db.get_species_by_record(record_id)
        names = [s.species_name for s in species]
        if limit and len(names) > limit:
            return names[:limit]
        return names

    def _on_search(self, text: str):
        self.load_records(text)

    def _on_add_record(self):
        dialog = RecordDialog(self.db)
        if dialog.exec_():
            self.load_records(self.search_input.text())

    def _on_edit_record(self, record_id: int):
        dialog = RecordDialog(self.db, record_id)
        if dialog.exec_():
            self.load_records(self.search_input.text())

    def _on_delete_record(self, record_id: int):
        reply = QMessageBox.question(
            self, "确认删除", "确定要删除这条观鸟记录吗？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            self.db.delete_record(record_id)
            self.load_records(self.search_input.text())
```

---

### Task 6: 记录对话框（新建/编辑）

**文件:**
- 创建: `bird_app/ui/record_dialog.py`

**依赖:** Task 2 (exif_reader), Task 3 (database), Task 4 (styles)

- [ ] **Step 1: 创建 record_dialog.py**

```python
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QLineEdit,
    QLabel, QWidget, QScrollArea, QMessageBox, QFileDialog, QFrame
)
from PyQt5.QtCore import Qt, QSize
from PyQt5.QtGui import QFont

from ..models import Record, Species
from ..database import Database
from ..checklist import BirdChecklist
from ..exif_reader import read_date_from_exif, read_equipment_from_exif
from .styles import MAIN_STYLE


checklist = BirdChecklist()


class SpeciesItem(QWidget):
    def __init__(self, species: Species, on_remove):
        super().__init__()
        self.species = species
        self.on_remove = on_remove
        self._setup_ui()

    def _setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)

        info_layout = QVBoxLayout()
        info_layout.setSpacing(2)

        name_layout = QHBoxLayout()
        name_layout.setSpacing(6)
        name_label = QLabel(self.species.species_name)
        name_label.setStyleSheet("font-size: 14px; color: #e0e0e0;")
        name_layout.addWidget(name_label)

        if self.species.is_lifer:
            lifer_tag = QLabel("加新")
            lifer_tag.setObjectName("tagLifer")
            name_layout.addWidget(lifer_tag)

        name_layout.addStretch()
        info_layout.addLayout(name_layout)

        meta_parts = []
        if self.species.english_name:
            meta_parts.append(self.species.english_name)
        if self.species.iucn_status:
            status = self.species.iucn_status
            colors = {"LC": "#6c6", "NT": "#c0a030", "VU": "#e8a020", "EN": "#e06040", "CR": "#d04030"}
            color = colors.get(status, "#888")
            meta_parts.append(f'<span style="color:{color};">{status}</span>')
        if self.species.protection_level and self.species.protection_level not in ("-", ""):
            meta_parts.append(f'<span style="color:#c8a070;">{self.species.protection_level}</span>')

        if meta_parts:
            meta_label = QLabel("  ".join(meta_parts))
            meta_label.setStyleSheet("font-size: 11px; color: #888;")
            info_layout.addWidget(meta_label)

        layout.addLayout(info_layout)
        layout.addStretch()

        remove_btn = QPushButton("✕")
        remove_btn.setFixedSize(24, 24)
        remove_btn.setStyleSheet("background: none; border: none; color: #e07070; font-size: 14px;")
        remove_btn.setCursor(Qt.PointingHandCursor)
        remove_btn.clicked.connect(lambda: self.on_remove(self))
        layout.addWidget(remove_btn)

        self.setStyleSheet("background: rgba(255,255,255,0.03); border-radius: 6px; margin-bottom: 4px;")


class RecordDialog(QDialog):
    def __init__(self, db: Database, record_id: int = None):
        super().__init__()
        self.db = db
        self.record_id = record_id
        self.species_items: list[Species] = []
        self.setWindowTitle("编辑观鸟记录" if record_id else "新建观鸟记录")
        self.setMinimumSize(540, 520)
        self.setStyleSheet(MAIN_STYLE)
        self._setup_ui()

        if record_id:
            self._load_record(record_id)

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        # Title
        title = QLabel("编辑观鸟记录" if self.record_id else "新建观鸟记录")
        title.setStyleSheet("font-size: 18px; font-weight: 500; color: #e8d5b7; margin-bottom: 8px;")
        layout.addWidget(title)

        # Location
        layout.addWidget(self._make_label("📍  地址"))
        self.location_input = QLineEdit()
        self.location_input.setPlaceholderText("如：北京·奥林匹克森林公园")
        layout.addWidget(self.location_input)

        # Date
        date_layout = QHBoxLayout()
        date_layout.addWidget(self._make_label("📅  日期"))
        date_layout.addStretch()
        date_btn = QPushButton("📷  从照片读取")
        date_btn.setObjectName("btnSecondary")
        date_btn.setCursor(Qt.PointingHandCursor)
        date_btn.clicked.connect(self._read_date_from_photo)
        date_layout.addWidget(date_btn)
        layout.addLayout(date_layout)

        self.date_input = QLineEdit()
        self.date_input.setPlaceholderText("YYYY-MM-DD")
        layout.addWidget(self.date_input)

        # Equipment
        equip_layout = QHBoxLayout()
        equip_layout.addWidget(self._make_label("🔧  器材（相机 · 镜头）"))
        equip_layout.addStretch()
        equip_btn = QPushButton("📷  从照片读取 EXIF")
        equip_btn.setObjectName("btnSecondary")
        equip_btn.setCursor(Qt.PointingHandCursor)
        equip_btn.clicked.connect(self._read_equipment_from_photo)
        equip_layout.addWidget(equip_btn)
        layout.addLayout(equip_layout)

        self.equipment_input = QLineEdit()
        self.equipment_input.setPlaceholderText("如：Sony A7R5 · 200-600mm")
        layout.addWidget(self.equipment_input)

        # Species section
        layout.addWidget(self._make_label("🐦  鸟种记录"))

        add_species_layout = QHBoxLayout()
        self.species_input = QLineEdit()
        self.species_input.setPlaceholderText("输入中文鸟名...")
        add_species_layout.addWidget(self.species_input)

        add_sp_btn = QPushButton("＋ 添加")
        add_sp_btn.setObjectName("btnPrimary")
        add_sp_btn.setCursor(Qt.PointingHandCursor)
        add_sp_btn.clicked.connect(self._add_species)
        add_species_layout.addWidget(add_sp_btn)
        layout.addLayout(add_species_layout)

        # Species list (scrollable)
        self.species_container = QWidget()
        self.species_list_layout = QVBoxLayout(self.species_container)
        self.species_list_layout.setContentsMargins(0, 0, 0, 0)
        self.species_list_layout.setSpacing(4)
        self.species_list_layout.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.species_container)
        scroll.setStyleSheet("border: none; background: transparent; max-height: 200px;")
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        layout.addWidget(scroll)

        self.species_count_label = QLabel("已添加 0 种")
        self.species_count_label.setStyleSheet("font-size: 12px; color: #888;")
        layout.addWidget(self.species_count_label)

        layout.addStretch()

        # Buttons
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        cancel_btn = QPushButton("取消")
        cancel_btn.setObjectName("btnSecondary")
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)

        save_btn = QPushButton("保存记录")
        save_btn.setObjectName("btnPrimary")
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.clicked.connect(self._save)
        btn_layout.addWidget(save_btn)

        layout.addLayout(btn_layout)

    def _make_label(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet("font-size: 12px; color: #888; text-transform: uppercase; letter-spacing: 0.5px;")
        return lbl

    def _read_date_from_photo(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择照片读取日期", "",
            "照片文件 (*.CR2 *.CR3 *.NEF *.ARW *.RAF *.ORF *.RW2 *.DNG *.JPG *.JPEG *.TIF *.TIFF);;所有文件 (*.*)"
        )
        if path:
            date_val = read_date_from_exif(path)
            if date_val:
                self.date_input.setText(date_val)
            else:
                QMessageBox.warning(self, "读取失败", "无法从该照片中读取日期信息，请手动输入。")

    def _read_equipment_from_photo(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择照片读取器材", "",
            "照片文件 (*.CR2 *.CR3 *.NEF *.ARW *.RAF *.ORF *.RW2 *.DNG *.JPG *.JPEG *.TIF *.TIFF);;所有文件 (*.*)"
        )
        if path:
            equip_val = read_equipment_from_exif(path)
            if equip_val:
                self.equipment_input.setText(equip_val)
            else:
                QMessageBox.warning(self, "读取失败", "无法从该照片中读取器材信息，请手动输入。")

    def _add_species(self):
        name = self.species_input.text().strip()
        if not name:
            return
        self.species_input.clear()

        bird_info = checklist.search(name)
        is_lifer = self.db.check_is_lifer(name, self.record_id)

        sp = Species(
            species_name=name,
            matched_name=bird_info.chinese_name if bird_info else None,
            english_name=bird_info.english_name if bird_info else None,
            iucn_status=bird_info.iucn_status if bird_info else None,
            protection_level=bird_info.protection_level if bird_info else None,
            is_lifer=is_lifer,
        )
        self.species_items.append(sp)
        self._refresh_species_list()

    def _remove_species(self, item_widget: SpeciesItem):
        sp = item_widget.species
        if sp in self.species_items:
            self.species_items.remove(sp)
        self._refresh_species_list()

    def _refresh_species_list(self):
        while self.species_list_layout.count() > 1:
            item = self.species_list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        for sp in self.species_items:
            widget = SpeciesItem(sp, self._remove_species)
            self.species_list_layout.insertWidget(self.species_list_layout.count() - 1, widget)

        self.species_count_label.setText(f"已添加 {len(self.species_items)} 种")

    def _load_record(self, record_id: int):
        record = self.db.get_record_by_id(record_id)
        if record:
            self.location_input.setText(record.location)
            self.date_input.setText(record.date)
            self.equipment_input.setText(record.equipment)
            species_list = self.db.get_species_by_record(record_id)
            self.species_items = species_list
            self._refresh_species_list()

    def _save(self):
        location = self.location_input.text().strip()
        date_val = self.date_input.text().strip()
        equipment = self.equipment_input.text().strip()

        if not location:
            QMessageBox.warning(self, "提示", "请输入地址。")
            return
        if not date_val:
            QMessageBox.warning(self, "提示", "请输入日期。")
            return
        if not self.species_items:
            QMessageBox.warning(self, "提示", "请至少添加一种鸟种。")
            return

        record = Record(
            id=self.record_id,
            location=location,
            date=date_val,
            equipment=equipment,
        )

        if self.record_id:
            self.db.update_record(record, self.species_items)
        else:
            self.db.add_record(record, self.species_items)

        self.accept()
```

---

### Task 7: 入口文件

**文件:**
- 创建: `bird_app/main.py`

- [ ] **Step 1: 创建 main.py**

```python
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt5.QtWidgets import QApplication
from PyQt5.QtGui import QFont
from bird_app.ui.main_window import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    font = QFont("Microsoft YaHei", 10)
    app.setFont(font)

    window = MainWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: 验证启动**

```bash
& "C:\Program Files\Python310\python.exe" "F:\YHC\opencode\projects\bird\bird_app\main.py"
```

---

### Task 8: 验证与修复

- [ ] **Step 1: 启动应用，测试完整功能**
  - 新建记录（填地址、读照片日期、读器材、添加多个鸟种）
  - 编辑记录（修改字段、增减鸟种）
  - 删除记录
  - 验证加新标记
  - 验证种类统计
  - 搜索功能

- [ ] **Step 2: 确认所有功能正常运行**

---

### Task 9: 打包为 exe

- [ ] **Step 1: 安装 PyInstaller**

```bash
& "C:\Program Files\Python310\python.exe" -m pip install pyinstaller
```

- [ ] **Step 2: 打包**

```bash
& "C:\Program Files\Python310\python.exe" -m PyInstaller --onefile --windowed --name "BirdRecorder" --add-data "F:\YHC\opencode\projects\bird\bird_app;bird_app" --add-data "F:\YHC\opencode\projects\bird\中国观鸟年报-中国鸟类名录_v12.0.xls;." --distpath "F:\YHC\opencode\projects\bird\dist" --workpath "F:\YHC\opencode\projects\bird\build" --specpath "F:\YHC\opencode\projects\bird" "F:\YHC\opencode\projects\bird\bird_app\main.py"
```

- [ ] **Step 3: 验证 exe 正常运行**
