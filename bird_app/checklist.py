"""AviList catalogue with conservative supplementation from the old Chinese list."""
import csv
import difflib
import os
import re
import sys
from collections import defaultdict
from dataclasses import replace

from .models import BirdInfo
from .names import normalize_species_name, species_key


def _resource_path(name):
    base = sys._MEIPASS if getattr(sys, 'frozen', False) else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


XL_PATH = _resource_path('中国观鸟年报-中国鸟类名录_v12.0.xls')
AVILIST_PATH = _resource_path('resources/avilist-basic-33698-taxa.csv')
LEGACY_SOURCE = '中国鸟类名录 v12.0'
AVILIST_SOURCE = 'AviList 2026'


def _normalize(value):
    return normalize_species_name(value)


def _is_species(entry):
    return entry.rank == 'species'


def matches_species(entry, name):
    """Exact names and registered aliases only; never accept a fuzzy guess."""
    return bool(entry and _is_species(entry) and any(
        species_key(value) == species_key(name) for value in
        (entry.chinese_name, entry.english_name, entry.scientific_name, *entry.aliases) if value))


class BirdChecklist:
    def __init__(self):
        self._all_entries = {}
        self._species_entries = {}
        self._exact_index = {}
        self._search_index = []
        self._legacy_index = {}
        self._merged_legacy = {}
        self._history_conflicts = set()
        self._species_name_cache = None
        self._loaded = False
        self.load_error = None
        self.load_warning = None
        self.source_label = ''
        self.mapping_issues = []
        self._avilist_species_count = 0
        self._legacy_added_names = 0
        self._avilist_path = AVILIST_PATH
        self._legacy_path = XL_PATH

    @property
    def loaded(self):
        return self._loaded

    def _ensure_loaded(self):
        if not self._loaded and self.load_error is None:
            self.load()
        return self._loaded

    def _read_legacy(self):
        import xlrd
        sheet = xlrd.open_workbook(self._legacy_path).sheet_by_name('Checklist_12.0')
        result = []
        for row in range(9, sheet.nrows):
            name = str(sheet.cell_value(row, 2)).strip()
            if not name or name == 'None':
                continue
            risk = str(sheet.cell_value(row, 4)).strip()
            result.append(BirdInfo(name, str(sheet.cell_value(row, 3)).strip(),
                                   str(sheet.cell_value(row, 1)).strip(), risk,
                                   str(sheet.cell_value(row, 5)).strip(),
                                   rank='species' if risk else 'group',
                                   protection_source=LEGACY_SOURCE, iucn_source=LEGACY_SOURCE if risk else ''))
        return result

    def _read_avilist(self):
        result, seen = [], set()
        with open(self._avilist_path, encoding='utf-8-sig', newline='') as stream:
            reader = csv.DictReader(stream)
            required = {'RANK', 'SCIENTIFIC NAME', 'ENGLISH NAME: AVILIST', '中文 (SIM)', 'IUCN RED LIST CATEGORY'}
            if not required.issubset(reader.fieldnames or []):
                raise ValueError('AviList CSV 缺少必需的列。')
            for row in reader:
                if (row['RANK'] or '').strip().lower() != 'species':
                    continue
                scientific = (row['SCIENTIFIC NAME'] or '').strip()
                if not scientific or species_key(scientific) in seen:
                    raise ValueError(f'AviList 学名缺失或重复（CSV 第 {reader.line_num} 行）。')
                seen.add(species_key(scientific))
                chinese = (row['中文 (SIM)'] or '').strip()
                parts = [part.strip() for part in re.split(r'[（(]', chinese, maxsplit=1)]
                aliases = tuple(value.strip() for value in re.split(r'[、,，;；/]', parts[1].rstrip(')）')) if value.strip()) if len(parts) == 2 else ()
                result.append(BirdInfo(parts[0] or scientific, (row['ENGLISH NAME: AVILIST'] or '').strip(),
                                       scientific, (row['IUCN RED LIST CATEGORY'] or '').strip(), '',
                                       aliases=aliases, source=AVILIST_SOURCE,
                                       iucn_source=AVILIST_SOURCE if (row['IUCN RED LIST CATEGORY'] or '').strip() else ''))
        if not result:
            raise ValueError('AviList CSV 没有有效的种级条目。')
        labels = defaultdict(list)
        for item in result:
            labels[species_key(item.chinese_name)].append(item)
        return [replace(item, chinese_name=f'{item.chinese_name} [{item.scientific_name}]')
                if len(labels[species_key(item.chinese_name)]) > 1 else item for item in result]

    def _supplement_protection(self, current, legacy):
        old_scientific, new_names = defaultdict(list), defaultdict(set)
        for item in legacy:
            if _is_species(item):
                old_scientific[species_key(item.scientific_name)].append(item)
                self._legacy_index[species_key(item.chinese_name)] = item
        for item in current:
            for name in (item.chinese_name, *item.aliases):
                new_names[species_key(name)].add(species_key(item.scientific_name))
        by_scientific = {species_key(item.scientific_name): item for item in current}
        for old in self._legacy_index.values():
            targets = new_names.get(species_key(old.chinese_name), set())
            if targets and targets != {species_key(old.scientific_name)}:
                self._history_conflicts.add(species_key(old.chinese_name))
                self.mapping_issues.append({'reason': 'taxonomy_changed', 'old_name': old.chinese_name,
                                            'old_scientific': old.scientific_name, 'new_scientific': sorted(targets)})
            elif species_key(old.scientific_name) not in by_scientific:
                self.mapping_issues.append({'reason': 'legacy_unmatched', 'old_name': old.chinese_name,
                                            'old_scientific': old.scientific_name})
            else:
                new = by_scientific[species_key(old.scientific_name)]
                if species_key(old.chinese_name) != species_key(new.chinese_name):
                    self.mapping_issues.append({'reason': 'name_changed', 'old_name': old.chinese_name,
                                                'new_name': new.chinese_name, 'scientific': new.scientific_name})
        result = []
        legacy_by_name = defaultdict(list)
        for old in legacy:
            if _is_species(old):
                legacy_by_name[species_key(old.chinese_name)].append(old)
        valid_risks = {'LC', 'NT', 'VU', 'EN', 'CR', 'DD', 'NE', 'EX', 'EW', 'CR (PE)', 'CR (PEW)'}
        def epithet_stem(scientific):
            parts = scientific.lower().split()
            return re.sub(r'(?:us|um|a)$', '', parts[-1]) if len(parts) == 2 else scientific.lower()
        for item in current:
            matches = old_scientific.get(species_key(item.scientific_name), [])
            if not matches:
                # Accept a unique name+English match for a genus move, with the
                # same epithet (including grammatical gender changes).
                named = legacy_by_name.get(species_key(item.chinese_name), [])
                if len(named) == 1:
                    old = named[0]
                    if (species_key(old.english_name) == species_key(item.english_name)
                            and old.english_name
                            and species_key(old.scientific_name) not in by_scientific
                            and epithet_stem(old.scientific_name) == epithet_stem(item.scientific_name)):
                        matches = named
            if len(matches) == 1:
                old = matches[0]
                targets = new_names.get(species_key(old.chinese_name), set())
                if not targets or targets == {species_key(item.scientific_name)}:
                    risk = item.iucn_status
                    risk_source = item.iucn_source
                    if risk.strip().upper() not in valid_risks and old.iucn_status.strip().upper() in valid_risks:
                        risk, risk_source = old.iucn_status, LEGACY_SOURCE
                    elif not risk:
                        risk, risk_source = old.iucn_status, LEGACY_SOURCE if old.iucn_status else ''
                    aliases = tuple(dict.fromkeys((*item.aliases, old.chinese_name,
                                                   old.english_name, old.scientific_name)))
                    item = replace(item,
                                   chinese_name=old.chinese_name if species_key(item.chinese_name) == species_key(item.scientific_name) else item.chinese_name,
                                   english_name=item.english_name or old.english_name,
                                   iucn_status=risk, iucn_source=risk_source,
                                   protection_level=old.protection_level if old.protection_level in ('一级', '二级') else item.protection_level,
                                   protection_source=LEGACY_SOURCE if old.protection_level in ('一级', '二级') else item.protection_source,
                                   aliases=aliases, source=f'{AVILIST_SOURCE} + {LEGACY_SOURCE}（合并资料）')
                    self._merged_legacy[species_key(old.chinese_name)] = item
            result.append(item)
        return result

    def _index(self, active, legacy):
        candidates = defaultdict(list)
        primary_names = {species_key(item.chinese_name) for item in active if _is_species(item)}
        for item in active:
            self._all_entries[item.chinese_name] = item
            self._all_entries[_normalize(item.chinese_name)] = item
            if _is_species(item):
                self._species_entries[item.chinese_name] = item
                terms = (item.chinese_name, item.english_name, item.scientific_name, *item.aliases)
                for term in terms:
                    if term:
                        candidates[species_key(term)].append(item)
                self._search_index.append((item.chinese_name, tuple(species_key(term) for term in terms if term)))
        for key, entries in candidates.items():
            if len({species_key(item.scientific_name) for item in entries}) == 1:
                self._exact_index[key] = entries[0]
        legacy_terms = defaultdict(list)
        for old in legacy:
            key = species_key(old.chinese_name)
            item = self._merged_legacy.get(key, old)
            if _is_species(item) and key not in primary_names:
                self._species_entries[old.chinese_name] = item
                terms = (old.chinese_name, old.english_name, old.scientific_name)
                self._search_index.append((old.chinese_name, tuple(species_key(term) for term in terms if term)))
                self._legacy_added_names += 1
                primary_names.add(key)
                # Keep the actual legacy name selectable even when AviList lists it as an alias.
                self._exact_index[key] = item
                for term in terms:
                    if term and species_key(term) not in candidates:
                        legacy_terms[species_key(term)].append(item)
            if key not in candidates:
                self._exact_index.setdefault(key, item)
                self._all_entries.setdefault(old.chinese_name, item)
        for key, entries in legacy_terms.items():
            if len({species_key(item.scientific_name) for item in entries}) == 1:
                self._exact_index.setdefault(key, entries[0])

    def load(self):
        for index in (self._all_entries, self._species_entries, self._exact_index, self._legacy_index):
            index.clear()
        self._search_index.clear()
        self._history_conflicts.clear()
        self._merged_legacy.clear()
        self._species_name_cache = None
        self.mapping_issues = []
        self._avilist_species_count = 0
        self._legacy_added_names = 0
        self._loaded = False
        self.load_error = self.load_warning = None
        legacy, legacy_error = [], None
        try:
            legacy = self._read_legacy()
        except Exception as exc:
            legacy_error = exc
        try:
            active = self._supplement_protection(self._read_avilist(), legacy)
            self._avilist_species_count = len(active)
            self.source_label = f'{AVILIST_SOURCE} + {LEGACY_SOURCE}' if legacy else AVILIST_SOURCE
            if legacy_error:
                self.load_warning = '旧中国名录未能加载，国家保护等级无法补充。'
        except Exception as exc:
            if not legacy:
                self.load_error = f'{type(exc).__name__}: {exc}；旧名录也不可用。'
                return False
            active = legacy
            self.source_label = LEGACY_SOURCE
            self.load_warning = f'AviList 未能加载，暂用旧中国名录：{type(exc).__name__}: {exc}'
        self._index(active, legacy)
        self._loaded = True
        return True

    def exact_match(self, name):
        if not self._ensure_loaded():
            return None
        return self._exact_index.get(species_key(name)) or self._all_entries.get(_normalize(name))

    def history_match(self, name):
        self._ensure_loaded()
        if species_key(name) in self._merged_legacy:
            return self._merged_legacy[species_key(name)]
        if species_key(name) in self._history_conflicts:
            old = self._legacy_index[species_key(name)]
            return replace(old, source=f'{LEGACY_SOURCE}（旧名与 AviList 分类对应待核对，历史记录未改判）')
        return self.exact_match(name)

    def identity_key(self, name):
        info = self.exact_match(name)
        return species_key(info.chinese_name) if matches_species(info, name) else species_key(name)

    def suggest_names(self, query, limit=30):
        if not self._ensure_loaded() or not species_key(query):
            return []
        key, hits = species_key(query), []
        for index, (name, terms) in enumerate(self._search_index):
            if any(key in term for term in terms):
                score = 0 if key in terms else 1 if any(term.startswith(key) for term in terms) else 2
                hits.append((score, index, name))
        hits.sort()
        names, seen = [], set()
        for _, _, name in hits:
            key = self.identity_key(name)
            if key not in seen:
                seen.add(key)
                names.append(name)
                if len(names) >= limit:
                    break
        return names

    def fuzzy_match(self, name, prefer_species=True):
        if not self._ensure_loaded():
            return None
        names = self.species_names() if prefer_species else self.all_names()
        matches = difflib.get_close_matches(name, names, n=1, cutoff=0.6)
        return self.exact_match(matches[0]) if matches else None

    def search(self, name, prefer_species=True):
        return self.exact_match(name) or self.fuzzy_match(name, prefer_species)

    def species_names(self):
        if not self._ensure_loaded():
            return []
        if self._species_name_cache is None:
            self._species_name_cache = list(self._species_entries)
        return self._species_name_cache

    def all_names(self):
        return list(self._all_entries) if self._ensure_loaded() else []

    def details(self):
        self._ensure_loaded()
        return {'source': self.source_label, 'species_count': len(self.species_names()),
                'avilist_species_count': self._avilist_species_count,
                'legacy_added_names': self._legacy_added_names,
                'warning': self.load_warning or self.load_error, 'mapping_issues': len(self.mapping_issues)}
