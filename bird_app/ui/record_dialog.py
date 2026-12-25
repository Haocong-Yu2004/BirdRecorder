import sqlite3

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QLineEdit,
    QLabel, QWidget, QScrollArea, QMessageBox, QFileDialog, QTextEdit, QSizePolicy,
    QCompleter
)
from PyQt5.QtCore import Qt, QStringListModel

from ..models import Record, Species
from ..database import Database, dedupe_species, species_key
from ..checklist import BirdChecklist, matches_species
from ..dates import normalize_date
from ..names import clean_display_name
from ..exif_reader import read_date_from_exif, read_equipment_from_exif
from .styles import MAIN_STYLE

_checklist = None


def get_checklist() -> BirdChecklist:
    """名录按需加载：文件缺失时程序仍可使用，只是不显示匹配信息。"""
    global _checklist
    if _checklist is None:
        _checklist = BirdChecklist()
    return _checklist


class SpeciesItem(QWidget):
    def __init__(self, species: Species, index: int, on_remove):
        super().__init__()
        self.species = species
        self.index = index
        self.on_remove = on_remove
        self._setup_ui()

    def _setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)

        info_layout = QVBoxLayout()
        info_layout.setSpacing(2)

        name_layout = QHBoxLayout()
        name_layout.setSpacing(6)

        index_label = QLabel(f"{self.index:>2}")
        index_label.setFixedWidth(22)
        index_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        index_label.setStyleSheet("font-size: 12px; color: #666;")
        name_layout.addWidget(index_label)

        name_label = QLabel(self.species.species_name)
        name_label.setStyleSheet("font-size: 14px; color: #e0e0e0;")
        name_layout.addWidget(name_label)

        if self.species.is_lifer:
            lifer_tag = QLabel("加新")
            lifer_tag.setStyleSheet(
                "background: rgba(232,213,183,0.15); color: #e8d5b7; "
                "border-radius: 3px; padding: 1px 6px; font-size: 10px; font-weight: 700;"
            )
            name_layout.addWidget(lifer_tag)

        matched = self.species.matched_name
        if matched and species_key(matched) != species_key(self.species.species_name):
            match_tag = QLabel(f"→ {matched}")
            match_tag.setStyleSheet("font-size: 11px; color: #88c8ff;")
            name_layout.addWidget(match_tag)

        name_layout.addStretch()
        info_layout.addLayout(name_layout)

        meta_parts = []
        if self.species.english_name:
            meta_parts.append(self.species.english_name)
        if self.species.iucn_status:
            status = self.species.iucn_status
            colors = {"LC": "#6c6", "NT": "#c0a030", "VU": "#e8a020", "EN": "#e06040", "CR": "#d04030"}
            color = colors.get(status, "#888")
            meta_parts.append(f"<span style='color:{color};'>{status}</span>")
        if self.species.protection_level and self.species.protection_level not in ("-", ""):
            meta_parts.append(f"<span style='color:#c8a070;'>{self.species.protection_level}</span>")
        if not self.species.matched_name:
            meta_parts.append("<span style='color:#c0a030;'>名录未匹配</span>")

        if meta_parts:
            meta_label = QLabel("  ".join(meta_parts))
            meta_label.setStyleSheet("font-size: 11px; color: #888;")
            info_layout.addWidget(meta_label)

        layout.addLayout(info_layout)
        layout.addStretch()

        remove_btn = QPushButton("删除")
        remove_btn.setFixedSize(60, 30)
        remove_btn.setStyleSheet(
            "QPushButton { background: rgba(220,80,80,0.15); border: 1px solid rgba(220,80,80,0.3); "
            "border-radius: 4px; padding: 4px 8px; color: #e07070; font-size: 12px; }"
            "QPushButton:hover { background: rgba(220,80,80,0.3); }"
        )
        remove_btn.setCursor(Qt.PointingHandCursor)
        remove_btn.clicked.connect(lambda: self.on_remove(self))
        layout.addWidget(remove_btn)

        self.setStyleSheet("background: rgba(255,255,255,0.03); border-radius: 6px; margin-bottom: 4px;")


class RecordDialog(QDialog):
    def __init__(self, db: Database, record_id: int = None):
        super().__init__()
        self.db = db
        self.record_id = record_id
        self.species_items: list = []
        self.species_completer = None
        self._saved = False
        self.setWindowTitle("编辑观鸟记录" if record_id else "新建观鸟记录")
        self.setMinimumSize(640, 560)
        self.resize(700, 780)   # 高一点，让“鸟种记录”列表不用滚动就能看到
        self.setStyleSheet(MAIN_STYLE)
        self._setup_ui()

        if record_id:
            self._load_record(record_id)

        checklist = get_checklist()
        if not checklist.loaded and checklist.load_error:
            self._show_hint(f"鸟类名录未加载（{checklist.load_error}），鸟种将按输入的名称原样记录。", "warn")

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
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)

        title = QLabel("编辑观鸟记录" if self.record_id else "新建观鸟记录")
        title.setStyleSheet("font-size: 18px; font-weight: 500; color: #e8d5b7; margin-bottom: 4px;")
        layout.addWidget(title)

        self._add_photo_import_row(layout)

        layout.addWidget(self._make_label("地址"))
        self.location_input = QLineEdit()
        self.location_input.setPlaceholderText("如：北京·奥林匹克森林公园")
        layout.addWidget(self.location_input)

        layout.addWidget(self._make_label("日期"))
        self.date_input = QLineEdit()
        self.date_input.setPlaceholderText("YYYY-MM-DD")
        layout.addWidget(self.date_input)

        layout.addWidget(self._make_label("器材（相机 · 镜头）"))
        self.equipment_input = QLineEdit()
        self.equipment_input.setPlaceholderText("如：Sony A7R5 · 200-600mm")
        layout.addWidget(self.equipment_input)

        layout.addWidget(self._make_label("备注"))
        self.notes_input = QTextEdit()
        self.notes_input.setPlaceholderText("可留空。例如：天气、同行者、行为记录等")
        self.notes_input.setFixedHeight(76)
        layout.addWidget(self.notes_input)

        layout.addWidget(self._make_label("鸟种记录"))
        self._add_species_editor(layout)

        layout.addStretch()

        scroll.setWidget(form)
        outer.addWidget(scroll, 1)
        outer.addWidget(self._make_button_bar())

    # ------------------------------------------------------------- 鸟种编辑区

    def _add_species_editor(self, layout):
        add_species_layout = QHBoxLayout()
        self.species_input = QLineEdit()
        self.species_input.setPlaceholderText("输入中文鸟名，可从下拉候选里选，回车添加...")
        self.species_input.returnPressed.connect(self._add_species)
        add_species_layout.addWidget(self.species_input)

        add_sp_btn = QPushButton("+ 添加")
        add_sp_btn.setObjectName("btnPrimary")
        add_sp_btn.setAutoDefault(False)
        add_sp_btn.setCursor(Qt.PointingHandCursor)
        add_sp_btn.clicked.connect(self._add_species)
        add_species_layout.addWidget(add_sp_btn)
        layout.addLayout(add_species_layout)

        self._setup_species_completer()

        self.species_hint = QLabel("")
        self.species_hint.setWordWrap(True)
        self.species_hint.setStyleSheet("font-size: 12px; color: #888;")
        self.species_hint.setVisible(False)
        layout.addWidget(self.species_hint)

        self.species_container = QWidget()
        self.species_list_layout = QVBoxLayout(self.species_container)
        self.species_list_layout.setContentsMargins(0, 0, 0, 0)
        self.species_list_layout.setSpacing(4)
        self.species_list_layout.addStretch()

        self.species_scroll = QScrollArea()
        self.species_scroll.setWidgetResizable(True)
        self.species_scroll.setWidget(self.species_container)
        self.species_scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        self.species_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # 明确的可见高度：此前该区域会被外层滚动区挤到只剩几十像素，
        # 新增的鸟种看不见，用户会以为“刚加的鸟种不见了”。
        self.species_scroll.setMinimumHeight(210)
        self.species_scroll.setMaximumHeight(330)
        self.species_scroll.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        layout.addWidget(self.species_scroll)

        self.species_count_label = QLabel("已添加 0 种")
        self.species_count_label.setStyleSheet("font-size: 12px; color: #e8d5b7;")
        layout.addWidget(self.species_count_label)

    def _make_button_bar(self):
        btn_bar = QWidget()
        btn_bar.setStyleSheet("background: rgba(0,0,0,0.15); border-top: 1px solid rgba(255,255,255,0.06);")
        btn_layout = QHBoxLayout(btn_bar)
        btn_layout.setContentsMargins(24, 12, 24, 12)
        btn_layout.addStretch()
        cancel_btn = QPushButton("取消")
        cancel_btn.setObjectName("btnSecondary")
        cancel_btn.setAutoDefault(False)
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)

        save_btn = QPushButton("保存记录")
        save_btn.setObjectName("btnPrimary")
        save_btn.setAutoDefault(False)
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.setStyleSheet(
            "QPushButton { background: #e8d5b7; color: #1a1a2e; border: none; "
            "border-radius: 8px; padding: 10px 24px; font-size: 14px; font-weight: 500; }"
            "QPushButton:hover { background: #f0e3cc; }"
        )
        save_btn.clicked.connect(self._save)
        btn_layout.addWidget(save_btn)
        btn_layout.setSpacing(12)
        return btn_bar

    def _setup_species_completer(self):
        """鸟名输入下拉候选：直接列出名录里的种级中文名。

        有了它就不用再依赖模糊匹配去“猜”：输入“翠”会列出所有含“翠”的鸟种，
        选哪个由用户决定，从源头避免把“翠鸟”猜成“蓝耳翠鸟”这类错误。
        """
        names = get_checklist().species_names()
        if not names:
            return
        model = QStringListModel(names, self)
        completer = QCompleter(model, self)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)   # 输入中间的字也能筛出来
        completer.setCompletionMode(QCompleter.PopupCompletion)
        completer.setMaxVisibleItems(12)
        completer.setWrapAround(False)
        popup = completer.popup()
        popup.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        popup.setUniformItemSizes(True)
        popup.setStyleSheet(
            "QListView { background: #16213e; color: #e0e0e0; outline: none; "
            "border: 1px solid rgba(255,255,255,0.12); border-radius: 6px; padding: 4px; }"
            "QListView::item { padding: 6px 10px; border-radius: 4px; }"
            "QListView::item:selected { background: rgba(232,213,183,0.18); color: #e8d5b7; }"
        )
        self.species_input.setCompleter(completer)
        completer.activated[str].connect(self._on_candidate_chosen)
        self.species_completer = completer

    def _on_candidate_chosen(self, name: str):
        """从候选里选中一个鸟名：填入并立即加入记录（一次操作完成）。"""
        if not name:
            return
        self.species_input.setText(name)
        self._add_species()

    def _add_photo_import_row(self, layout):
        row = QHBoxLayout()
        import_btn = QPushButton("从照片导入日期与器材")
        import_btn.setObjectName("btnSecondary")
        import_btn.setAutoDefault(False)
        import_btn.setCursor(Qt.PointingHandCursor)
        import_btn.clicked.connect(self._import_from_photo)
        row.addWidget(import_btn)
        row.addStretch()
        layout.addLayout(row)

    def _make_label(self, text):
        lbl = QLabel(text)
        lbl.setStyleSheet("font-size: 12px; color: #888;")
        return lbl

    def _show_hint(self, text, kind="info"):
        colors = {"info": "#88c8ff", "warn": "#e0a040", "ok": "#8fd08f"}
        self.species_hint.setText(text)
        self.species_hint.setStyleSheet(f"font-size: 12px; color: {colors.get(kind, '#888')};")
        self.species_hint.setVisible(bool(text))

    def _import_from_photo(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择照片导入日期与器材信息", "",
            "照片文件 (*.CR2 *.CR3 *.NEF *.ARW *.RAF *.ORF *.RW2 *.DNG *.JPG *.JPEG *.TIF *.TIFF);;所有文件 (*.*)"
        )
        if not path:
            return
        date_val = read_date_from_exif(path)
        if date_val:
            self.date_input.setText(normalize_date(date_val) or date_val)
        equip_val = read_equipment_from_exif(path)
        if equip_val:
            self.equipment_input.setText(equip_val)
        if not date_val and not equip_val:
            QMessageBox.warning(self, "读取失败", "无法从该照片中读取日期与器材信息，请手动输入。")

    # ------------------------------------------------------------- 鸟种增删

    def _add_species(self):
        # 鸟名统一去掉空白：“白 鹭”与“白鹭”必须算同一个鸟种
        name = clean_display_name(self.species_input.text())
        if not name:
            return

        # 同一次记录里不允许出现重复鸟种：重复写入会让“鸟种总数”看起来没变化，
        # 也会让统计里的记录次数虚高。
        existing = {species_key(s.species_name) for s in self.species_items}
        if species_key(name) in existing:
            self.species_input.selectAll()
            self._show_hint(f"「{name}」已在本次记录中，未重复添加。", "warn")
            return

        self.species_input.clear()

        checklist = get_checklist()
        bird_info = checklist.search(name)
        # 模糊匹配猜到的是“另一种鸟”时不再采用它的英文名/IUCN/保护等级：
        # 输入“翠鸟”会被猜成“蓝耳翠鸟”，把错误信息写进记录。现在改为只提示最接近的候选，
        # 让用户从下拉里选正确的鸟名（下拉候选已经是权威来源）。
        suggestion = None
        if bird_info is not None and not matches_species(bird_info, name):
            suggestion = bird_info.chinese_name
            bird_info = None

        record_date = normalize_date(self.date_input.text()) or self.date_input.text().strip()
        exclude_date = record_date if record_date else None
        is_lifer = self.db.check_is_lifer(name, exclude_date=exclude_date)

        sp = Species(
            species_name=name,
            matched_name=bird_info.chinese_name if bird_info else None,
            english_name=bird_info.english_name if bird_info else None,
            iucn_status=bird_info.iucn_status if bird_info else None,
            protection_level=bird_info.protection_level if bird_info else None,
            is_lifer=is_lifer,
        )
        self.species_items.append(sp)
        self._refresh_species_list(scroll_to=len(self.species_items) - 1)

        if suggestion:
            self._show_hint(
                f"「{name}」不在名录中（最接近的是「{suggestion}」）。"
                f"已按你输入的名称记录；如需英文名/IUCN 等信息，请从下拉候选里选择标准鸟名。",
                "warn"
            )
        elif not bird_info:
            self._show_hint(f"「{name}」在鸟类名录中未找到，已按输入的名称记录。", "warn")
        else:
            self._show_hint(f"已添加「{name}」。", "ok")

        self.species_input.setFocus()

    def _remove_species(self, item_widget: SpeciesItem):
        sp = item_widget.species
        for i, existing in enumerate(self.species_items):
            if existing is sp:
                del self.species_items[i]
                break
        else:
            if sp in self.species_items:
                self.species_items.remove(sp)
        self._refresh_species_list()
        self._show_hint(f"已删除「{sp.species_name}」。", "info")

    def _refresh_species_list(self, scroll_to=None):
        while self.species_list_layout.count() > 1:
            item = self.species_list_layout.takeAt(0)
            if item.widget():
                item.widget().setParent(None)
                item.widget().deleteLater()

        target_widget = None
        for i, sp in enumerate(self.species_items):
            widget = SpeciesItem(sp, i + 1, self._remove_species)
            self.species_list_layout.insertWidget(self.species_list_layout.count() - 1, widget)
            if scroll_to is not None and i == scroll_to:
                target_widget = widget

        self.species_count_label.setText(self._species_count_text())
        if target_widget is not None:
            self.species_scroll.ensureWidgetVisible(target_widget, 0, 12)

    def _species_count_text(self):
        total = len(self.species_items)
        unique = len({species_key(s.species_name) for s in self.species_items})
        if unique != total:
            return f"已添加 {unique} 种（共 {total} 条，其中 {total - unique} 条为重复鸟种，建议删除）"
        return f"已添加 {total} 种"

    # ------------------------------------------------------------- 读写

    def _load_record(self, record_id: int):
        record = self.db.get_record_by_id(record_id)
        if not record:
            return
        self.location_input.setText(record.location)
        self.date_input.setText(record.date)
        self.equipment_input.setText(record.equipment or "")
        self.notes_input.setPlainText(record.notes or "")
        self.species_items = self.db.get_species_by_record(record_id)
        self._refresh_species_list()

    def _save(self):
        location = self.location_input.text().strip()
        raw_date = self.date_input.text().strip()
        equipment = self.equipment_input.text().strip()
        notes = self.notes_input.toPlainText().strip()

        if not location:
            QMessageBox.warning(self, "提示", "请输入地址。")
            return
        if not raw_date:
            QMessageBox.warning(self, "提示", "请输入日期。")
            return
        date_val = normalize_date(raw_date)
        if not date_val:
            QMessageBox.warning(self, "日期格式不正确", "请按 YYYY-MM-DD 输入日期，例如 2026-05-29。")
            return
        self.date_input.setText(date_val)

        # 输入框里已经打好的鸟名，保存时自动补进去：避免“以为加了，其实没按回车”的静默丢失
        if self.species_input.text().strip():
            self._add_species()

        species = dedupe_species(self.species_items)
        if not species:
            QMessageBox.warning(self, "提示", "请至少添加一种鸟种（鸟名不能为空）。")
            return
        if len(species) != len(self.species_items):
            # 兜底：正常情况下新增时已经拦掉重复/空名
            self.species_items = species
            self._refresh_species_list()

        record = Record(
            id=self.record_id,
            location=location,
            date=date_val,
            equipment=equipment,
            notes=notes,
        )

        try:
            if self.record_id:
                self.db.update_record(record, species)
            else:
                self.record_id = self.db.add_record(record, species)
        except (sqlite3.Error, ValueError) as exc:
            QMessageBox.critical(
                self, "保存失败",
                f"写入数据库时出错，记录未保存：\n{exc}\n\n请重试，或先备份 bird_records.db。"
            )
            return

        self._saved = True
        self.accept()
