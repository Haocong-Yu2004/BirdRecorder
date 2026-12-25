"""Read-only, deduplicated personal bird dossiers built from existing records."""
from collections import Counter

from .dates import normalize_date
from .names import normalize_species_name, species_key
from .checklist import matches_species


_RISK = {
    "LC": ("无危", "评估显示全球灭绝风险较低。"),
    "NT": ("近危", "接近受威胁标准，或可能在近期达到该标准。"),
    "VU": ("易危", "在野外面临较高的灭绝风险。"),
    "EN": ("濒危", "在野外面临很高的灭绝风险。"),
    "CR": ("极危", "在野外面临极高的灭绝风险。"),
    "DD": ("数据缺乏", "资料不足，尚不能可靠评估灭绝风险。"),
    "NE": ("未评估", "尚未按这套标准开展评估。"),
    "EW": ("野外灭绝", "仅在圈养、栽培或原分布区外的归化种群中存活。"),
    "EX": ("灭绝", "没有合理怀疑其最后一个个体已经死亡。"),
    "CR (PE)": ("极危（可能灭绝）", "极危类别的可能灭绝标记，尚不能等同于已确认灭绝。"),
    "CR (PEW)": ("极危（可能野外灭绝）", "极危类别的可能野外灭绝标记，尚不能等同于已确认野外灭绝。"),
}


def conservation_labels(protection, risk):
    """Keep statutory protection and global extinction-risk categories separate."""
    level = (protection or "").strip()
    if level in ("一级", "国家一级", "国家一级保护"):
        protected = {"label": "国家一级保护", "explanation": "国家重点保护野生动物的一级类别，实行严格保护管理。"}
    elif level in ("二级", "国家二级", "国家二级保护"):
        protected = {"label": "国家二级保护", "explanation": "国家重点保护野生动物的二级类别，同样需要重点保护。"}
    elif level and level not in ("-", "—", "无", "None"):
        protected = {"label": level, "explanation": "这是名录或历史记录中的保护标注。"}
    else:
        protected = {"label": "未标注", "explanation": "没有提供国家重点保护等级；未标注不代表不受其他保护规定约束。"}
    code = (risk or "").strip().upper()
    if code in _RISK:
        title, explanation = _RISK[code]
        risk_label = f"{title}（{code}）"
    elif not code or code in ("-", "—", "NONE"):
        risk_label, explanation = "未标注", "没有提供可解释的 IUCN 风险等级。"
    else:
        risk_label = f"{code}（原始标记）"
        explanation = "该标记未对应标准 IUCN 风险类别，保留原始标注，不据此判断灭绝风险。"
    threatened = {"label": risk_label, "explanation": explanation}
    return protected, threatened


def species_badges(protection, risk):
    """Compact labels for national protection and every provided non-LC status."""
    protected, threatened = conservation_labels(protection, risk)
    badges = []
    if protected["label"] in ("国家一级保护", "国家二级保护"):
        badges.append({"text": protected["label"][2:4], "kind": "protection",
                       "title": f'{protected["label"]}：{protected["explanation"]}'})
    code = (risk or "").strip().upper()
    if code and code not in ("LC", "-", "—", "NONE", "无"):
        badges.append({"text": code, "kind": "iucn",
                       "title": f'IUCN {threatened["label"]}：{threatened["explanation"]}'})
    return badges


def resolve_species_metadata(name, checklist, historical):
    """Use the same catalogue-first metadata in dossiers and statistics badges."""
    display_name = normalize_species_name(name)
    info = getattr(checklist, "history_match", checklist.exact_match)(display_name)
    if info and not matches_species(info, name):
        info = None
    values = {field: (getattr(info, field, "") if info else "") or historical.get(field, "")
              for field in ("english_name", "protection_level", "iucn_status")}
    source = info.source if info else "历史观鸟记录"
    if info:
        source += f"；IUCN：{info.iucn_source or ('历史记录' if values['iucn_status'] else '两份名录均未提供')}"
        source += f"；国家保护资料：{info.protection_source or '历史记录（如有）'}"
    return {**values, "species_name": info.chinese_name if info else display_name,
            "scientific_name": info.scientific_name if info else "",
            "metadata_source": source}


def build_species_profile(db, name, checklist):
    key = db.identity_key(name)
    rows = db.conn.execute("""
        SELECT r.id, r.location, r.date, r.equipment, r.notes, r.created_at,
               rs.species_name, rs.english_name, rs.protection_level, rs.iucn_status
        FROM records r JOIN record_species rs ON rs.record_id = r.id
        WHERE species_key(rs.species_name) = ? ORDER BY r.id, rs.id
    """, (key,)).fetchall()
    if not rows:
        raise ValueError("该鸟种已没有观鸟记录，请刷新鸟种列表。")
    records = {}
    for row in rows:
        if row["id"] not in records:
            records[row["id"]] = {field: row[field] or "" for field in
                                  ("id", "location", "date", "equipment", "notes", "created_at")}
            records[row["id"]]["normalized_date"] = normalize_date(row["date"])
    history = sorted(records.values(), key=lambda r: (
        bool(r["normalized_date"]), r["normalized_date"] or "", r["created_at"], r["id"]), reverse=True)
    valid = [record for record in history if record["normalized_date"]]
    locations = Counter(record["location"].strip() for record in history if record["location"].strip())
    historical = {field: next((row[field] for row in reversed(rows) if row[field]), "")
                  for field in ("english_name", "protection_level", "iucn_status")}
    metadata = resolve_species_metadata(rows[0]["species_name"], checklist, historical)
    protection, risk = conservation_labels(metadata["protection_level"], metadata["iucn_status"])
    return {
        "species_name": metadata["species_name"],
        "english_name": metadata["english_name"],
        "scientific_name": metadata["scientific_name"],
        "protection": protection, "conservation": risk,
        "metadata_source": metadata["metadata_source"],
        "summary": {
            "record_count": len(history), "location_count": len(locations),
            "first_date": valid[-1]["normalized_date"] if valid else None,
            "last_date": valid[0]["normalized_date"] if valid else None,
            "first_location": valid[-1]["location"] if valid else None,
            "last_location": valid[0]["location"] if valid else None,
            "invalid_date_count": len(history) - len(valid),
        },
        "locations": [{"name": place, "record_count": count} for place, count in
                      sorted(locations.items(), key=lambda item: (-item[1], item[0]))],
        "records": history,
    }
