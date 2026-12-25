"""Dossier invariants: aliases, historic dates, deduplication and live updates."""
import hashlib
import os
import tempfile
import unittest

from bird_app.database import Database
from bird_app.models import BirdInfo
from bird_app.species_profile import conservation_labels, species_badges
from bird_app.web_service import BirdService


class ChecklistStub:
    def __init__(self, info=None):
        self.info = info

    def exact_match(self, name):
        return self.info


class SpeciesProfileTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.directory.name, "birds.db")
        self.service = BirdService(self.path)
        self.service._checklist = ChecklistStub()
        self.db = Database(self.path)

    def tearDown(self):
        self.db.close()
        self.directory.cleanup()

    def add(self, name, day, place="Wetland", note="", duplicates=1, **metadata):
        cursor = self.db.conn.execute(
            "INSERT INTO records(location,date,notes,equipment) VALUES (?,?,?,?)",
            (place, day, note, "Camera"))
        record_id = cursor.lastrowid
        for _ in range(duplicates):
            self.db.conn.execute("""INSERT INTO record_species
                (record_id,species_name,english_name,protection_level,iucn_status)
                VALUES (?,?,?,?,?)""", (record_id, name, metadata.get("english_name"),
                                       metadata.get("protection_level"), metadata.get("iucn_status")))
        self.db.conn.commit()
        return record_id

    def profile(self, name):
        response = self.service.get_species_profile(name)
        self.assertTrue(response["ok"], response)
        return response["data"]

    def test_aliases_duplicate_rows_and_normalized_date_order(self):
        oldest = self.add("小鸊鷉", "2024/2/12", " Wetland ", duplicates=2)
        newest = self.add("小䴙䴘", "2026-10-02", "Wetland", note="<script>literal</script>\nSecond line")
        invalid = self.add("小 䴙䴘", "bad-date", "Lake")
        self.add("白鹭", "2023-01-01")
        data = self.profile(" 小鸊鷉 ")
        self.assertEqual(data["summary"], {
            "record_count": 3, "location_count": 2, "first_date": "2024-02-12",
            "last_date": "2026-10-02", "first_location": " Wetland ",
            "last_location": "Wetland", "invalid_date_count": 1})
        self.assertEqual([r["id"] for r in data["records"]], [newest, oldest, invalid])
        self.assertEqual(data["locations"][0], {"name": "Wetland", "record_count": 2})
        self.assertEqual(data["records"][0]["notes"], "<script>literal</script>\nSecond line")

    def test_same_day_trips_and_case_variants_are_separate_visits(self):
        first = self.add("TESTbird", "2026-10-01", duplicates=3)
        second = self.add("testBIRD", "2026-10-01")
        data = self.profile("testbird")
        self.assertEqual(data["summary"]["record_count"], 2)
        self.assertEqual([r["id"] for r in data["records"]], [second, first])

    def test_invalid_dates_and_missing_locations(self):
        self.add("白鹭", "unknown", "")
        self.add("白鹭", "2026-02-30", " ")
        data = self.profile("白鹭")
        self.assertIsNone(data["summary"]["first_date"])
        self.assertIsNone(data["summary"]["last_date"])
        self.assertEqual(data["summary"]["invalid_date_count"], 2)
        self.assertEqual(data["summary"]["location_count"], 0)
        self.assertEqual(len(data["records"]), 2)

    def test_metadata_uses_catalogue_then_historic_fallback(self):
        self.add("白鹭", "2026-10-01", english_name="Little Egret", protection_level="二级", iucn_status="LC")
        data = self.profile("白鹭")
        self.assertEqual(data["english_name"], "Little Egret")
        self.assertEqual(data["protection"]["label"], "国家二级保护")
        self.assertEqual(data["conservation"]["label"], "无危（LC）")
        self.service._checklist = ChecklistStub(BirdInfo("白鹭", "Catalogue English", "Egretta garzetta", "NT", "一级"))
        data = self.profile("白鹭")
        self.assertEqual(data["english_name"], "Catalogue English")
        self.assertEqual(data["scientific_name"], "Egretta garzetta")
        self.assertEqual(data["conservation"]["label"], "近危（NT）")

    def test_unmatched_catalogue_does_not_invent_metadata(self):
        self.add("未识别鸟种", "2026-10-01")
        self.service._checklist = ChecklistStub(BirdInfo("白鹭", "Wrong", "Wrong", "LC", "一级"))
        data = self.profile("未识别鸟种")
        self.assertEqual(data["english_name"], "")
        self.assertEqual(data["protection"]["label"], "未标注")
        self.assertIn("不代表", data["protection"]["explanation"])

    def test_read_does_not_write_database(self):
        self.add("白鹭", "2026-10-01")
        with open(self.path, "rb") as stream:
            before = hashlib.sha256(stream.read()).digest()
        self.profile("白鹭")
        with open(self.path, "rb") as stream:
            self.assertEqual(hashlib.sha256(stream.read()).digest(), before)

    def test_edit_and_delete_are_reflected_in_new_reads(self):
        record_id = self.add("白鹭", "2026-10-01")
        self.profile("白鹭")
        self.db.conn.execute("UPDATE records SET date=?,location=?,notes=? WHERE id=?",
                             ("2025/1/2", "Forest", "Edited", record_id))
        self.db.conn.commit()
        data = self.profile("白鹭")
        self.assertEqual(data["summary"]["first_date"], "2025-01-02")
        self.assertEqual(data["records"][0]["notes"], "Edited")
        self.db.delete_record(record_id)
        self.assertFalse(self.service.get_species_profile("白鹭")["ok"])

    def test_bad_input_and_sql_text_do_not_broaden_query(self):
        self.add("白鹭", "2026-10-01")
        for name in (None, True, 1, [], "", " \t", "x" * 501, "' OR 1=1 --"):
            self.assertFalse(self.service.get_species_profile(name)["ok"], name)
        self.assertEqual(self.profile("白鹭")["summary"]["record_count"], 1)

    def test_risk_explanations_and_statutory_protection_are_independent(self):
        protection, risk = conservation_labels("一级", "LC")
        self.assertIn("一级", protection["label"])
        self.assertIn("无危", risk["label"])
        for code in ("NT", "VU", "EN", "CR", "DD", "NE", "EX", "EW"):
            _, risk = conservation_labels(None, code)
            self.assertIn(code, risk["label"])
        self.assertEqual(conservation_labels(None, "-")[1]["label"], "未标注")
        self.assertIn("原始标记", conservation_labels(None, "NR")[1]["label"])
        self.assertIn("不据此判断", conservation_labels(None, "NR")[1]["explanation"])

    def test_badge_rules_allow_both_levels_and_hide_missing_or_lc(self):
        cases = [
            ("一级", "LC", ["一级"]), ("二级", "NT", ["二级", "NT"]),
            (None, "en", ["EN"]), (None, "NR", ["NR"]),
            ("国家一级保护", "DD", ["一级", "DD"]), (None, "NE", ["NE"]),
            (None, "LC", []), ("-", "-", []), (None, None, []),
        ]
        for protection, risk, expected in cases:
            with self.subTest(protection=protection, risk=risk):
                self.assertEqual([b["text"] for b in species_badges(protection, risk)], expected)

    def test_statistics_badges_merge_aliases_and_share_dossier_metadata(self):
        self.add("小鸊鷉", "2025-01-01", duplicates=2)
        latest = self.add("小䴙䴘", "2026-01-01", protection_level="二级", iucn_status="EN")
        self.add("白鹭", "2026-01-02", iucn_status="LC")
        response = self.service.statistics("day")
        self.assertTrue(response["ok"], response)
        rows = response["data"]["species_stats"]
        merged = next(row for row in rows if row["species_name"] == "小䴙䴘")
        self.assertEqual(merged["record_count"], 2)
        self.assertEqual([b["text"] for b in merged["badges"]], ["二级", "EN"])
        self.assertEqual(next(row for row in rows if row["species_name"] == "白鹭")["badges"], [])
        self.assertEqual(self.profile("小鸊鷉")["conservation"]["label"], "濒危（EN）")
        self.db.conn.execute("UPDATE record_species SET iucn_status='LC',protection_level=NULL WHERE record_id=?", (latest,))
        self.db.conn.commit()
        rows = self.service.statistics("day")["data"]["species_stats"]
        self.assertEqual(next(row for row in rows if row["species_name"] == "小䴙䴘")["badges"], [])

    def test_statistics_badges_prefer_same_catalogue_as_dossier(self):
        self.add("白鹭", "2026-01-01", protection_level="二级", iucn_status="EN")
        self.service._checklist = ChecklistStub(BirdInfo("白鹭", "Little Egret", "Egretta garzetta", "LC", "一级"))
        stats = self.service.statistics("day")["data"]["species_stats"]
        self.assertEqual([badge["text"] for badge in stats[0]["badges"]], ["一级"])
        self.assertEqual(self.profile("白鹭")["protection"]["label"], "国家一级保护")

    def test_protection_cards_follow_resolved_metadata_instead_of_stale_cache(self):
        self.add("白鹭", "2026-01-01", protection_level="一级", duplicates=3)
        self.service._checklist = ChecklistStub(BirdInfo("白鹭", "Little Egret", "Egretta garzetta", "LC", "二级"))
        data = self.service.statistics("day")["data"]
        self.assertEqual(data["totals"]["level1"], 0)
        self.assertEqual(data["totals"]["level2"], 1)

    def test_protection_cards_dedupe_variant_names_and_duplicate_rows(self):
        self.add("小鸊鷉", "2025-01-01", protection_level="国家二级保护", duplicates=3)
        self.add("小䴙䴘", "2026-01-01", protection_level="二级")
        data = self.service.statistics("day")["data"]
        self.assertEqual(data["totals"]["level1"], 0)
        self.assertEqual(data["totals"]["level2"], 1)


if __name__ == "__main__":
    unittest.main()
