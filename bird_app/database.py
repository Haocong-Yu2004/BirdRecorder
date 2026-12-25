import calendar
import os
import sqlite3
import sys
from datetime import date as _date
from typing import Iterable, List, Optional

from .models import Record, Species
from .names import clean_display_name, normalize_species_name, species_key
from .dates import normalize_date


GRANULARITIES = ("day", "month", "quarter", "year")


def _parse_iso_date(text) -> Optional[_date]:
    normalized = normalize_date(text)
    return _date.fromisoformat(normalized) if normalized else None


def period_bounds(day: _date, granularity: str):
    """该日期所属时间段的（起, 止）。granularity 为 day/month/quarter/year。"""
    if granularity == "month":
        start = day.replace(day=1)
        end = day.replace(day=calendar.monthrange(day.year, day.month)[1])
    elif granularity == "quarter":
        first_month = 3 * ((day.month - 1) // 3) + 1
        last_month = first_month + 2
        start = _date(day.year, first_month, 1)
        end = _date(day.year, last_month, calendar.monthrange(day.year, last_month)[1])
    elif granularity == "year":
        start = _date(day.year, 1, 1)
        end = _date(day.year, 12, 31)
    else:
        start = end = day
    return start, end


def period_label(day: _date, granularity: str) -> str:
    if granularity == "month":
        return f"{day.year:04d}-{day.month:02d}"
    if granularity == "quarter":
        return f"{day.year:04d}-Q{(day.month - 1) // 3 + 1}"
    if granularity == "year":
        return f"{day.year:04d}"
    return day.isoformat()


def _get_db_path():
    if getattr(sys, 'frozen', False):
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "bird_records.db")


DB_PATH = _get_db_path()


def dedupe_species(species_list: Iterable[Species], identity_key=species_key) -> List[Species]:
    """按鸟名去重，保留首次出现的顺序（后面的重复项只补充缺失的字段）。

    名称会统一去掉空白（“白 鹭”→“白鹭”），避免同一个鸟种被拆成两条记录。
    """
    result: List[Species] = []
    index = {}
    for sp in species_list:
        sp.species_name = clean_display_name(sp.species_name)
        key = identity_key(sp.species_name)
        if not key:
            continue
        if key in index:
            first = result[index[key]]
            for field in ("matched_name", "english_name", "iucn_status", "protection_level"):
                if not getattr(first, field) and getattr(sp, field):
                    setattr(first, field, getattr(sp, field))
            continue
        index[key] = len(result)
        result.append(sp)
    return result


class Database:
    def __init__(self, db_path: str = DB_PATH, identity_key=None):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        # 查询与界面判重使用相同键，兼容旧库中的空白、异体字和大小写。
        # 保留原始鸟名与数据库结构，不需要改写历史数据。
        self.identity_key = identity_key or species_key
        self.conn.create_function("species_key", 1, self.identity_key, deterministic=True)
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

    # ------------------------------------------------------------------ 写入

    def add_record(self, record: Record, species_list: List[Species]) -> int:
        species_list = dedupe_species(species_list, self.identity_key)
        with self.conn:  # 事务：要么全部写入，要么全部回滚
            cur = self.conn.execute(
                "INSERT INTO records (location, date, equipment, notes) VALUES (?, ?, ?, ?)",
                (record.location, record.date, record.equipment, record.notes or "")
            )
            record_id = cur.lastrowid
            for sp in species_list:
                sp.record_id = record_id
                self.conn.execute(
                    "INSERT INTO record_species (record_id, species_name, matched_name, english_name, iucn_status, protection_level) VALUES (?, ?, ?, ?, ?, ?)",
                    (record_id, sp.species_name, sp.matched_name, sp.english_name, sp.iucn_status, sp.protection_level)
                )
            # 加新标记的连带更新也放在同一个事务里，避免中途失败留下半套数据
            for sp in species_list:
                self._recalculate_lifer_for_species(sp.species_name)
        return record_id

    def update_record(self, record: Record, species_list: List[Species]):
        """更新记录。采用“按鸟名比对”的差异写入，而不是先清空再插入：

        - 新增鸟种不会影响记录中已有的鸟种（旧写法一旦中途出错会丢掉整份鸟种表）；
        - 已有鸟种原地更新，保留其主键与加新标记，便于按 id 追踪；
        - 只有用户确实删除掉的鸟种才会被删除。
        """
        old_species = self.get_species_by_record(record.id)
        new_species = dedupe_species(species_list, self.identity_key)

        # 兜底：鸟种列表为空会删光该记录的全部鸟种（例如名称全是空白的脏数据）。
        # 界面不允许出现这种状态，这里再挡一次，避免静默丢数据。
        if not new_species and old_species:
            raise ValueError("记录至少要保留一种鸟种，已取消保存。")

        old_names = [s.species_name for s in old_species]
        new_names = [s.species_name for s in new_species]
        all_affected = list(dict.fromkeys(old_names + new_names))

        old_by_key = {}
        for old in old_species:
            old_by_key.setdefault(self.identity_key(old.species_name), old)

        used_ids = set()
        with self.conn:
            self.conn.execute(
                "UPDATE records SET location=?, date=?, equipment=?, notes=? WHERE id=?",
                (record.location, record.date, record.equipment, record.notes or "", record.id)
            )
            for sp in new_species:
                sp.record_id = record.id
                matched = old_by_key.get(self.identity_key(sp.species_name))
                if matched is not None and matched.id not in used_ids:
                    used_ids.add(matched.id)
                    self.conn.execute(
                        "UPDATE record_species SET species_name=?, matched_name=?, english_name=?, "
                        "iucn_status=?, protection_level=? WHERE id=?",
                        (sp.species_name, sp.matched_name, sp.english_name, sp.iucn_status,
                         sp.protection_level, matched.id)
                    )
                else:
                    self.conn.execute(
                        "INSERT INTO record_species (record_id, species_name, matched_name, english_name, iucn_status, protection_level) VALUES (?, ?, ?, ?, ?, ?)",
                        (record.id, sp.species_name, sp.matched_name, sp.english_name,
                         sp.iucn_status, sp.protection_level)
                    )
            stale_ids = [s.id for s in old_species if s.id not in used_ids]
            if stale_ids:
                self.conn.executemany(
                    "DELETE FROM record_species WHERE id=?", [(i,) for i in stale_ids]
                )
            for name in all_affected:
                self._recalculate_lifer_for_species(name)

    def delete_record(self, record_id: int):
        affected = list(dict.fromkeys(s.species_name for s in self.get_species_by_record(record_id)))
        with self.conn:
            self.conn.execute("DELETE FROM record_species WHERE record_id=?", (record_id,))
            self.conn.execute("DELETE FROM records WHERE id=?", (record_id,))
            for name in affected:
                self._recalculate_lifer_for_species(name)

    # ------------------------------------------------------------------ 读取

    def get_all_records(self) -> List[Record]:
        rows = self.conn.execute("SELECT * FROM records ORDER BY date DESC, created_at DESC").fetchall()
        return [Record(**dict(r)) for r in rows]

    def get_record_by_id(self, record_id: int) -> Optional[Record]:
        row = self.conn.execute("SELECT * FROM records WHERE id=?", (record_id,)).fetchone()
        if row:
            return Record(**dict(row))
        return None

    def get_species_by_record(self, record_id: int) -> List[Species]:
        rows = self.conn.execute(
            """SELECT * FROM (
                SELECT rs.*, ROW_NUMBER() OVER (
                    PARTITION BY species_key(rs.species_name)
                    ORDER BY r.date ASC, r.created_at ASC, rs.id ASC
                ) AS lifer_rank
                FROM record_species rs JOIN records r ON r.id=rs.record_id
            ) WHERE record_id=? ORDER BY id""", (record_id,)
        ).fetchall()
        result = []
        for row in rows:
            data = dict(row)
            # 旧库可能缓存了两个异体字各自的“加新”，读取时也保证口径正确。
            rank = data.pop("lifer_rank")
            data["is_lifer"] = bool(self.identity_key(data["species_name"])) and rank == 1
            result.append(Species(**data))
        return result

    def total_species_count(self) -> int:
        row = self.conn.execute("SELECT COUNT(DISTINCT species_key(species_name)) AS cnt "
                                "FROM record_species WHERE species_key(species_name) <> ''").fetchone()
        return row["cnt"] if row else 0

    def record_species_count(self, record_id: int) -> int:
        row = self.conn.execute("SELECT COUNT(DISTINCT species_key(species_name)) AS cnt "
                                "FROM record_species WHERE record_id=? AND species_key(species_name) <> ''",
                                (record_id,)).fetchone()
        return row["cnt"] if row else 0

    def species_timeline(self, granularity: str = "day") -> dict:
        """统计数据页“鸟种数目-时间曲线”的数据。

        granularity: day / month / quarter / year —— 决定把记录按天、月、季度还是年聚合。

        返回：
        {
          "granularity": "day",
          "points": [
             {"label": "2026-09-20",       # 时间段标签（用于刻度与提示）
              "start": "2026-09-20",       # 时间段起
              "end":   "2026-09-20",       # 时间段止（曲线点画在这里）
              "count": 9,                  # 该时间段内看到的鸟种数（去重）
              "new_species": 2,            # 该时间段首次出现的鸟种数
              "cumulative": 74,            # 截至该时间段结束的累计鸟种数
              "records": 1},               # 该时间段内的观鸟记录条数
             ...
          ],
          "first_date": "2024-02-12", "last_date": "2026-09-29",
          "total_species": 75, "record_count": 58,
          "invalid_records": [{"record_id": 1, "date": "无法识别的历史日期"}],
        }
        无效日期记录不进入 points；total_species 和 record_count 仍包含它们。
        first_date / last_date 是有效记录的规范化日期，全无效时返回空字符串。
        """
        if granularity not in GRANULARITIES:
            granularity = "day"

        record_rows = self.conn.execute(
            "SELECT id, date, created_at FROM records"
        ).fetchall()
        species_by_record = {}
        for row in self.conn.execute(
            "SELECT record_id, species_name FROM record_species ORDER BY record_id, id"
        ):
            species_by_record.setdefault(row["record_id"], []).append(row["species_name"])

        # 无效日期不能在时间轴上虚构位置，单独返回供界面提示。
        # 原记录和历史总数仍然保留；可识别的旧格式只在查询时规范化。
        invalid_records = []
        dated_records = []
        for row in record_rows:
            day = _parse_iso_date(row["date"])
            if day is None:
                invalid_records.append({"record_id": row["id"], "date": row["date"]})
            else:
                dated_records.append((row, day))
        ordered = sorted(dated_records, key=lambda item: (
            item[1], item[0]["created_at"] or "", item[0]["id"]))
        all_species = {self.identity_key(n) for row in record_rows
                       for n in species_by_record.get(row["id"], []) if self.identity_key(n)}

        seen = set()
        points = []
        current_label = None
        period_seen = set()
        period_records = 0
        period_start = period_end = None

        def flush():
            if current_label is None:
                return
            points.append({
                "label": current_label,
                "start": period_start.isoformat(),
                "end": period_end.isoformat(),
                "count": len(period_seen),
                "new_species": len(seen) - (points[-1]["cumulative"] if points else 0),
                "cumulative": len(seen),
                "records": period_records,
            })

        for row, day in ordered:
            label = period_label(day, granularity)
            start, end = period_bounds(day, granularity)
            if label != current_label:
                flush()
                current_label = label
                period_seen = set()
                period_records = 0
                period_start, period_end = start, end
            period_seen.update(self.identity_key(n) for n in species_by_record.get(row["id"], [])
                               if self.identity_key(n))
            seen.update(period_seen)
            period_records += 1
        flush()

        dates = [day.isoformat() for row, day in ordered]
        return {
            "granularity": granularity,
            "points": points,
            "first_date": dates[0] if dates else "",
            "last_date": dates[-1] if dates else "",
            "total_species": len(all_species),
            "record_count": len(record_rows),
            "invalid_records": invalid_records,
        }

    def species_names_by_record(self) -> dict:
        """一次取回所有记录的鸟种名，避免逐行查询（列表刷新从 2N 次查询降到 2 次）。"""
        result = {}
        seen = {}
        for row in self.conn.execute("SELECT record_id, species_name FROM record_species ORDER BY record_id, id"):
            key = self.identity_key(row["species_name"])
            record_seen = seen.setdefault(row["record_id"], set())
            if key and key not in record_seen:
                record_seen.add(key)
                result.setdefault(row["record_id"], []).append(clean_display_name(row["species_name"]))
        return result

    def count_protection_level(self, level: str) -> int:
        row = self.conn.execute(
            "SELECT COUNT(DISTINCT species_key(species_name)) AS cnt FROM record_species "
            "WHERE protection_level=? AND species_key(species_name) <> ''",
            (level,)
        ).fetchone()
        return row["cnt"] if row else 0

    def total_records_count(self) -> int:
        row = self.conn.execute("SELECT COUNT(*) AS cnt FROM records").fetchone()
        return row["cnt"] if row else 0

    def get_species_stats(self) -> list:
        rows = self.conn.execute("""
            WITH ranked AS (
                SELECT rs.species_name, species_key(rs.species_name) AS name_key,
                       rs.record_id, r.date, r.location,
                       ROW_NUMBER() OVER (
                           PARTITION BY species_key(rs.species_name)
                           ORDER BY r.date ASC, r.created_at ASC, rs.id ASC
                       ) AS position
                FROM record_species rs JOIN records r ON r.id=rs.record_id
                WHERE species_key(rs.species_name) <> ''
            ), counts AS (
                SELECT name_key, COUNT(DISTINCT record_id) AS record_count
                FROM ranked GROUP BY name_key
            )
            SELECT first.species_name, counts.record_count,
                   first.date AS first_date, first.location AS first_location
            FROM ranked first JOIN counts ON counts.name_key=first.name_key
            WHERE first.position=1 ORDER BY first.name_key
        """).fetchall()
        result = [dict(r) for r in rows]
        for row in result:
            row["species_name"] = normalize_species_name(row["species_name"])
        return result

    # ------------------------------------------------------------------ 加新判定

    def _recalculate_lifer_for_species(self, species_name: str):
        rows = self.conn.execute("""
            SELECT rs.id, r.date
            FROM record_species rs
            JOIN records r ON r.id = rs.record_id
            WHERE species_key(rs.species_name) = ?
            ORDER BY r.date ASC, r.created_at ASC, rs.id ASC
        """, (self.identity_key(species_name),)).fetchall()
        if not rows:
            return
        # 只有最早的那一条才算“加新”。同一天有多条记录时，按创建时间取最早的一条，
        # 避免同一天的两条记录都把同一鸟种标成加新。
        first_id = rows[0]["id"]
        for row in rows:
            val = 1 if row["id"] == first_id else 0
            self.conn.execute("UPDATE record_species SET is_lifer=? WHERE id=?", (val, row["id"]))

    def recalculate_all_lifers(self):
        """按当前数据整体重算加新标记（维护用）。"""
        names = [r["name_key"] for r in self.conn.execute(
            "SELECT DISTINCT species_key(species_name) AS name_key FROM record_species "
            "WHERE species_key(species_name) <> ''")]
        with self.conn:
            for name in names:
                self._recalculate_lifer_for_species(name)
        self.conn.commit()

    def check_is_lifer(self, species_name: str, exclude_date: Optional[str] = None) -> bool:
        if exclude_date:
            row = self.conn.execute("""
                SELECT COUNT(*) AS cnt FROM record_species rs
                JOIN records r ON r.id = rs.record_id
                WHERE species_key(rs.species_name)=? AND r.date < ?
            """, (self.identity_key(species_name), exclude_date)).fetchone()
        else:
            row = self.conn.execute("""
                SELECT COUNT(*) AS cnt FROM record_species
                WHERE species_key(species_name)=?
            """, (self.identity_key(species_name),)).fetchone()
        return row["cnt"] == 0

    def close(self):
        try:
            self.conn.close()
        except sqlite3.Error:
            pass
