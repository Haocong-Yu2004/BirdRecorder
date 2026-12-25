from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QWidget, QScrollArea
)
from PyQt5.QtCore import Qt

from ..models import Record, Species
from ..database import Database, species_key
from .styles import MAIN_STYLE


class ViewRecordDialog(QDialog):
    def __init__(self, db: Database, record: Record, species_list: list):
        super().__init__()
        self.setWindowTitle("查看观鸟记录")
        self.setMinimumSize(560, 480)
        self.resize(600, 560)
        self.setStyleSheet(MAIN_STYLE)
        self._setup_ui(record, species_list)

    def _setup_ui(self, record: Record, species_list: list):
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
        layout.setContentsMargins(28, 28, 28, 28)
        layout.setSpacing(18)

        title = QLabel("查看观鸟记录")
        title.setStyleSheet("font-size: 18px; font-weight: 500; color: #e8d5b7; margin-bottom: 4px;")
        layout.addWidget(title)

        self._add_field(layout, "地址", record.location)
        self._add_field(layout, "日期", record.date)
        self._add_field(layout, "器材", record.equipment if record.equipment else "（无）")
        if record.notes:
            self._add_field(layout, "备注", record.notes)
        self._add_field(layout, "录入时间", record.created_at or "（未知）")

        layout.addSpacing(8)

        unique_count = len({species_key(sp.species_name) for sp in species_list
                            if species_key(sp.species_name)})
        section = QLabel(f"鸟种记录（{unique_count} 种）")
        section.setStyleSheet("font-size: 13px; color: #888;")
        layout.addWidget(section)

        for i, sp in enumerate(species_list):
            self._add_species_card(layout, sp, i + 1)

        scroll.setWidget(form)
        outer.addWidget(scroll, 1)

        btn_bar = QWidget()
        btn_bar.setStyleSheet("background: rgba(0,0,0,0.15); border-top: 1px solid rgba(255,255,255,0.06);")
        btn_layout = QHBoxLayout(btn_bar)
        btn_layout.setContentsMargins(24, 12, 24, 12)
        btn_layout.addStretch()
        close_btn = QPushButton("关闭")
        close_btn.setObjectName("btnPrimary")
        close_btn.setAutoDefault(False)
        close_btn.setStyleSheet(
            "QPushButton { background: #e8d5b7; color: #1a1a2e; border: none; "
            "border-radius: 8px; padding: 10px 24px; font-size: 14px; font-weight: 500; }"
            "QPushButton:hover { background: #f0e3cc; }"
        )
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        btn_layout.addWidget(close_btn)
        outer.addWidget(btn_bar)

    def _add_field(self, layout, label, value):
        row = QHBoxLayout()
        lbl = QLabel(label + "：")
        lbl.setStyleSheet("font-size: 13px; color: #888; min-width: 50px;")
        row.addWidget(lbl)
        val = QLabel(value)
        val.setStyleSheet("font-size: 14px; color: #e0e0e0;")
        val.setWordWrap(True)
        val.setTextInteractionFlags(Qt.TextSelectableByMouse)
        row.addWidget(val, 1)
        layout.addLayout(row)

    def _add_species_card(self, layout, sp: Species, index: int):
        card = QWidget()
        card.setStyleSheet("background: rgba(255,255,255,0.03); border-radius: 8px; margin-bottom: 4px;")

        cl = QVBoxLayout(card)
        cl.setContentsMargins(16, 10, 16, 10)
        cl.setSpacing(3)

        name_row = QHBoxLayout()
        name_row.setSpacing(6)

        index_label = QLabel(f"{index}.")
        index_label.setStyleSheet("font-size: 13px; color: #666;")
        name_row.addWidget(index_label)

        name = QLabel(sp.species_name)
        name.setStyleSheet("font-size: 15px; color: #e0e0e0;")
        name_row.addWidget(name)

        if sp.is_lifer:
            tag = QLabel("加新")
            tag.setStyleSheet(
                "background: rgba(232,213,183,0.15); color: #e8d5b7; "
                "border-radius: 3px; padding: 1px 6px; font-size: 10px; font-weight: 700;"
            )
            name_row.addWidget(tag)

        if sp.matched_name and species_key(sp.matched_name) != species_key(sp.species_name):
            matched = QLabel(f"→ {sp.matched_name}")
            matched.setStyleSheet("font-size: 11px; color: #88c8ff;")
            name_row.addWidget(matched)

        name_row.addStretch()
        cl.addLayout(name_row)

        meta_parts = []
        if sp.english_name:
            meta_parts.append(sp.english_name)
        if sp.iucn_status:
            colors = {"LC": "#6c6", "NT": "#c0a030", "VU": "#e8a020", "EN": "#e06040", "CR": "#d04030"}
            c = colors.get(sp.iucn_status, "#888")
            meta_parts.append(f'<span style="color:{c};">{sp.iucn_status}</span>')
        if sp.protection_level and sp.protection_level not in ("-", ""):
            meta_parts.append(f'<span style="color:#c8a070;">{sp.protection_level}</span>')
        if not sp.matched_name:
            meta_parts.append('<span style="color:#c0a030;">名录未匹配</span>')
        if meta_parts:
            meta = QLabel("  ".join(meta_parts))
            meta.setStyleSheet("font-size: 12px; color: #888;")
            cl.addWidget(meta)

        layout.addWidget(card)
