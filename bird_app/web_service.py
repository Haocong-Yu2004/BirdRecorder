"""Narrow JSON bridge between the local web UI and the existing bird database."""
from __future__ import annotations

import logging
import os
import sqlite3
import threading
from dataclasses import asdict
from datetime import date as _date
from pathlib import Path
from typing import Any, Callable

from .checklist import BirdChecklist, matches_species
from .database import Database, DB_PATH, dedupe_species
from .dates import normalize_date
from .exif_reader import read_date_from_exif, read_equipment_from_exif
from .models import Record, Species
from .names import clean_display_name, species_key
from .species_profile import build_species_profile, resolve_species_metadata, species_badges


def _record_summary(records: list[Record], today: _date | None = None) -> dict:
    dates = [value for record in records if (value := normalize_date(record.date))]
    first = min(dates) if dates else None
    last = max(dates) if dates else None
    days = max(0, ((today or _date.today()) - _date.fromisoformat(first)).days + 1) if first else 0
    return {"first_observation_date": first, "last_observation_date": last, "watching_days": days}


def _make_logger() -> logging.Logger:
    logger = logging.getLogger("bird_app.desktop")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    try:
        root = Path(os.environ.get("LOCALAPPDATA") or Path.home())
        log_dir = root / "BirdRecorder" / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        from logging.handlers import RotatingFileHandler

        handler = RotatingFileHandler(
            log_dir / "desktop.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
        )
    except OSError:
        handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    return logger


class BirdService:
    """Public methods return plain JSON-compatible envelopes for pywebview."""

    def __init__(self, db_path: str = DB_PATH):
        self._db_path = os.fspath(db_path)
        self._lock = threading.RLock()
        self._state_lock = threading.Lock()
        self._checklist = BirdChecklist()
        self._window = None
        self._editor_open = False
        self._write_active = False
        self._write_reservations = 0
        self._database_writes = 0
        self._logger = _make_logger()
        self._photo_lock = threading.Lock()

    def _ok(self, data: Any) -> dict:
        return {"ok": True, "data": data, "error": None}

    def _fail(self, exc: Exception) -> dict:
        if isinstance(exc, (ValueError, sqlite3.Error, OSError)):
            message = str(exc).strip() or "操作失败，请重试。"
        else:
            self._logger.exception("Unexpected desktop bridge error")
            message = "操作失败，请重试；详细信息已记录。"
        return {"ok": False, "data": None, "error": message}

    def _invoke(self, operation: Callable[[], Any]) -> dict:
        try:
            return self._ok(operation())
        except Exception as exc:
            return self._fail(exc)

    def _with_database(self, operation: Callable[[Database], Any], write: bool = False) -> Any:
        with self._lock:
            if write:
                with self._state_lock:
                    self._database_writes += 1
                    self._write_active = True
            db = None
            try:
                db = Database(self._db_path, identity_key=self._identity_key)
                return operation(db)
            finally:
                if db is not None:
                    db.close()
                if write:
                    with self._state_lock:
                        self._database_writes = max(0, self._database_writes - 1)
                        self._write_active = bool(self._database_writes or self._write_reservations)

    @staticmethod
    def _valid_id(value: Any) -> int:
        if type(value) is not int or value <= 0:
            raise ValueError("记录编号无效，请刷新列表后重试。")
        return value

    @staticmethod
    def _record_dict(record: Record) -> dict:
        return asdict(record)

    def _identity_key(self, name: str) -> str:
        return getattr(self._checklist, "identity_key", species_key)(name)

    def _display_species_name(self, name: str) -> str:
        if name.isascii():
            info = self._checklist.exact_match(name)
            if matches_species(info, name) and info.chinese_name.isascii():
                return info.chinese_name
        return name

    def _species_dict(self, species: Species) -> dict:
        data = asdict(species)
        data["key"] = self._identity_key(species.species_name)
        data["display_name"] = self._display_species_name(species.species_name)
        data["is_lifer"] = bool(species.is_lifer)
        metadata = resolve_species_metadata(species.species_name, self._checklist, data)
        for field in ("english_name", "iucn_status", "protection_level"):
            data[field] = metadata[field]
        data["metadata_source"] = metadata["metadata_source"]
        return data

    def list_records(self) -> dict:
        def run():
            def read(db):
                db.conn.execute("BEGIN")
                try:
                    records = db.get_all_records()
                    names = db.species_names_by_record()
                    total_species = db.total_species_count()
                    return {
                        "records": [
                            {
                                **self._record_dict(record),
                                "species_names": [self._display_species_name(name) for name in names.get(record.id, [])],
                                "species_count": len(names.get(record.id, [])),
                            }
                            for record in records
                        ],
                        "total_records": len(records),
                        "total_species": total_species,
                        "summary": _record_summary(records),
                    }
                finally:
                    db.conn.rollback()

            return self._with_database(read)

        return self._invoke(run)

    def get_record(self, record_id: int) -> dict:
        def run():
            validated_id = self._valid_id(record_id)

            def read(db):
                record = db.get_record_by_id(validated_id)
                if record is None:
                    raise ValueError("该记录已不存在，请刷新列表。")
                species = db.get_species_by_record(validated_id)
                return {
                    "record": self._record_dict(record),
                    "species": [self._species_dict(item) for item in species],
                }

            return self._with_database(read)

        return self._invoke(run)

    def save_record(self, payload: dict) -> dict:
        def run():
            if not isinstance(payload, dict):
                raise ValueError("记录内容无效，请重新编辑。")
            record_id = payload.get("id")
            if record_id is not None:
                record_id = self._valid_id(record_id)
            location = payload.get("location")
            raw_date = payload.get("date")
            equipment = payload.get("equipment", "")
            notes = payload.get("notes", "")
            incoming = payload.get("species")
            if not all(isinstance(value, str) for value in (location, raw_date, equipment, notes)):
                raise ValueError("请检查地点、日期、器材和备注的填写内容。")
            location = location.strip()
            date_value = normalize_date(raw_date)
            if not location:
                raise ValueError("请输入地点。")
            if not date_value:
                raise ValueError("日期格式不正确，请按 YYYY-MM-DD 输入。")
            if not isinstance(incoming, list):
                raise ValueError("鸟种列表无效，请重新编辑。")
            if not incoming:
                raise ValueError("请至少添加一种鸟种。")

            def write(db):
                old_species = db.get_species_by_record(record_id) if record_id else []
                if record_id and db.get_record_by_id(record_id) is None:
                    raise ValueError("该记录已不存在，请刷新列表。")
                old_by_id = {item.id: item for item in old_species}
                used_ids = set()
                species_items = []
                for item in incoming:
                    if not isinstance(item, dict) or not isinstance(item.get("species_name"), str):
                        raise ValueError("有鸟种名称无效，请检查后重试。")
                    name = clean_display_name(item["species_name"])
                    if not name or not species_key(name):
                        raise ValueError("鸟种名称不能为空。")
                    item_id = item.get("id")
                    old = None
                    if item_id is not None:
                        item_id = self._valid_id(item_id)
                        old = old_by_id.get(item_id)
                        if old is None or item_id in used_ids:
                            raise ValueError("鸟种记录已变化，请关闭窗口后重新编辑。")
                        if self._identity_key(old.species_name) != self._identity_key(name):
                            raise ValueError("鸟种名称已变化，请刷新后重新编辑。")
                        used_ids.add(item_id)
                    info = None
                    if old is None:
                        try:
                            info = self._checklist.exact_match(name)
                        except Exception as exc:
                            self._logger.warning("Bird checklist lookup failed: %s", type(exc).__name__)
                        if info and not matches_species(info, name):
                            info = None
                        if info and name.isascii():
                            name = clean_display_name(info.chinese_name)
                    old_metadata = resolve_species_metadata(name, self._checklist, asdict(old)) if old else None
                    species_items.append(
                        Species(
                            id=item_id,
                            species_name=name,
                            matched_name=(old.matched_name if old else info.chinese_name if info else None),
                            english_name=(old_metadata["english_name"] if old else info.english_name if info else None),
                            iucn_status=(old_metadata["iucn_status"] if old else info.iucn_status if info else None),
                            protection_level=(old_metadata["protection_level"] if old else info.protection_level if info else None),
                        )
                    )
                species_items = dedupe_species(species_items, self._identity_key)
                if not species_items:
                    raise ValueError("请至少添加一种鸟种。")
                record = Record(
                    id=record_id,
                    location=location,
                    date=date_value,
                    equipment=equipment.strip(),
                    notes=notes.strip(),
                )
                if record_id is None:
                    result_id = db.add_record(record, species_items)
                else:
                    db.update_record(record, species_items)
                    result_id = record_id
                return {"record_id": result_id}

            return self._with_database(write, write=True)

        return self._invoke(run)

    def delete_record(self, record_id: int) -> dict:
        def run():
            validated_id = self._valid_id(record_id)

            def write(db):
                if db.get_record_by_id(validated_id) is None:
                    raise ValueError("该记录已不存在，请刷新列表。")
                db.delete_record(validated_id)
                return {"record_id": validated_id}

            return self._with_database(write, write=True)

        return self._invoke(run)

    def statistics(self, granularity: str) -> dict:
        def run():
            if granularity not in ("day", "month", "quarter", "year"):
                raise ValueError("统计时间粒度无效。")

            def read(db):
                db.conn.execute("BEGIN")
                try:
                    species_stats = db.get_species_stats()
                    protection_species = {"一级": set(), "二级": set()}
                    historical = {}
                    for row in db.conn.execute("""SELECT species_name, protection_level, iucn_status
                                                   FROM record_species ORDER BY record_id DESC, id DESC"""):
                        fields = historical.setdefault(self._identity_key(row["species_name"]), {})
                        for field in ("protection_level", "iucn_status"):
                            if row[field] and field not in fields:
                                fields[field] = row[field]
                    for item in species_stats:
                        metadata = resolve_species_metadata(item["species_name"], self._checklist,
                                                            historical.get(self._identity_key(item["species_name"]), {}))
                        item["badges"] = species_badges(metadata["protection_level"], metadata["iucn_status"])
                        for badge in item["badges"]:
                            if badge["kind"] == "protection" and badge["text"] in protection_species:
                                protection_species[badge["text"]].add(self._identity_key(item["species_name"]))
                        item["display_name"] = metadata["species_name"]
                    return {
                        "totals": {
                            "species": db.total_species_count(),
                            "records": db.total_records_count(),
                            "level1": len(protection_species["一级"]),
                            "level2": len(protection_species["二级"]),
                        },
                        "species_stats": species_stats,
                        "catalogue": getattr(self._checklist, "details", lambda: {})(),
                        "timeline": db.species_timeline(granularity),
                    }
                finally:
                    db.conn.rollback()

            return self._with_database(read)

        return self._invoke(run)

    def get_species_profile(self, name: str) -> dict:
        def run():
            if not isinstance(name, str) or not species_key(name) or len(name) > 500:
                raise ValueError("鸟种名称无效，请从鸟种列表重新打开档案。")

            def read(db):
                db.conn.execute("BEGIN")
                try:
                    return build_species_profile(db, name, self._checklist)
                finally:
                    db.conn.rollback()
            return self._with_database(read)
        return self._invoke(run)

    def suggest_species(self, query: str) -> dict:
        def run():
            if not isinstance(query, str):
                raise ValueError("鸟名搜索内容无效。")
            query_key = species_key(query)
            if not query_key:
                return {"names": [], "checklist_loaded": self._checklist.loaded, "warning": None}
            matches = self._checklist.suggest_names(query)
            warning = self._checklist.load_warning if self._checklist.loaded else "鸟类名录未能加载，仍可按输入名称记录。"
            return {"names": matches, "checklist_loaded": self._checklist.loaded,
                    "warning": warning, "source": self._checklist.source_label,
                    "sources": {name: self._checklist.exact_match(name).source for name in matches}}

        with self._lock:
            return self._invoke(run)

    def resolve_species(self, name: str, date: str) -> dict:
        def run():
            if not isinstance(name, str) or not isinstance(date, str):
                raise ValueError("鸟种信息无效，请重新输入。")
            cleaned_name = clean_display_name(name)
            if not cleaned_name:
                raise ValueError("鸟种名称不能为空。")
            key = species_key(cleaned_name)
            day = normalize_date(date)
            info = self._checklist.exact_match(cleaned_name)
            if info and not matches_species(info, cleaned_name):
                info = None
            if info and cleaned_name.isascii():
                cleaned_name = info.chinese_name
            lifer = False
            if day:
                def lookup(db):
                    return db.check_is_lifer(cleaned_name, exclude_date=day)
                lifer = self._with_database(lookup)
            species = Species(
                species_name=cleaned_name,
                matched_name=info.chinese_name if info else None,
                english_name=info.english_name if info else None,
                iucn_status=info.iucn_status if info else None,
                protection_level=info.protection_level if info else None,
                is_lifer=lifer,
            )
            warning = None if info else f"「{cleaned_name}」未在名录中精确匹配，保存时仍会保留这个名称。"
            if not day:
                warning = (warning + " " if warning else "") + "日期有效后才能预览加新状态。"
            return {"species": self._species_dict(species), "warning": warning}

        with self._lock:
            return self._invoke(run)

    def import_photo(self) -> dict:
        def run():
            if not self._photo_lock.acquire(blocking=False):
                raise ValueError("照片选择窗口已打开。")
            try:
                if self._window is None:
                    raise ValueError("照片读取只能从桌面程序调用。")
                import webview

                selected = self._window.create_file_dialog(
                    webview.FileDialog.OPEN,
                    allow_multiple=False,
                    file_types=(
                        "照片文件 (*.CR2;*.CR3;*.NEF;*.ARW;*.RAF;*.ORF;*.RW2;*.DNG;*.JPG;*.JPEG;*.TIF;*.TIFF)",
                        "所有文件 (*.*)",
                    ),
                )
                if not selected:
                    return {"cancelled": True, "date": None, "equipment": None, "warning": None}
                path = os.path.abspath(os.fspath(selected[0]))
                date_raw = read_date_from_exif(path)
                date_value = normalize_date(date_raw) if date_raw else None
                equipment = read_equipment_from_exif(path)
                warning = None
                if not date_value and not equipment:
                    warning = "这张照片没有可用的拍摄日期或器材信息，原有表单内容未更改。"
                return {
                    "cancelled": False,
                    "date": date_value,
                    "equipment": equipment,
                    "warning": warning,
                }
            finally:
                self._photo_lock.release()

        return self._invoke(run)

    def set_editor_open(self, opened: bool) -> dict:
        def run():
            if type(opened) is not bool:
                raise ValueError("编辑窗口状态无效。")
            with self._state_lock:
                self._editor_open = opened
            return {"opened": opened}

        return self._invoke(run)

    def set_write_active(self, active: bool) -> dict:
        """Reserve the window-close guard across the UI-to-database call boundary."""
        def run():
            if type(active) is not bool:
                raise ValueError("写入状态无效。")
            with self._state_lock:
                if active:
                    self._write_reservations += 1
                elif self._write_reservations:
                    self._write_reservations -= 1
                else:
                    raise ValueError("没有等待结束的写入操作。")
                self._write_active = bool(self._database_writes or self._write_reservations)
                return {"active": self._write_active}

        return self._invoke(run)
