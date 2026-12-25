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
    rank: str = "species"
    aliases: tuple = ()
    source: str = "中国鸟类名录 v12.0"
    protection_source: str = ""
    iucn_source: str = ""
