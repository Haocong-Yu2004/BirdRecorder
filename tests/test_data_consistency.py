"""Regression tests using synthetic databases only."""

import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from bird_app.database import Database
from bird_app.dates import normalize_date
from bird_app.models import Record, Species


class DataConsistencyTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.directory.name, "records.db")
        self.db = Database(self.path)

    def tearDown(self):
        self.db.close()
        self.directory.cleanup()

    def add(self, name, day, level="一级"):
        return self.db.add_record(
            Record(location=day, date=day),
            [Species(species_name=name, protection_level=level)],
        )

    def test_aliases_share_totals_details_and_lifer(self):
        first = self.add("小鸊鷉", "2026-01-01")
        second = self.add("小䴙䴘", "2026-02-01")
        self.assertEqual(self.db.total_species_count(), 1)
        self.assertEqual(self.db.count_protection_level("一级"), 1)
        stats = self.db.get_species_stats()
        self.assertEqual(len(stats), 1)
        self.assertEqual(stats[0]["record_count"], 2)
        self.assertEqual(stats[0]["first_date"], "2026-01-01")
        self.assertEqual(stats[0]["first_location"], "2026-01-01")
        self.assertFalse(self.db.check_is_lifer(" 小 䴙䴘 "))
        self.assertTrue(self.db.get_species_by_record(first)[0].is_lifer)
        self.assertFalse(self.db.get_species_by_record(second)[0].is_lifer)
        flags = [r[0] for r in self.db.conn.execute(
            "SELECT is_lifer FROM record_species ORDER BY id")]
        self.assertEqual(flags, [1, 0])
        self.assertEqual(self.db.species_timeline()["total_species"], 1)

    def test_alias_lifer_moves_after_edit_and_delete(self):
        first = self.add("小鸊鷉", "2026-01-01")
        second = self.add("小䴙䴘", "2026-02-01")
        self.db.update_record(Record(id=first, location="changed", date="2026-03-01"),
                              self.db.get_species_by_record(first))
        self.assertFalse(self.db.get_species_by_record(first)[0].is_lifer)
        self.assertTrue(self.db.get_species_by_record(second)[0].is_lifer)
        self.db.delete_record(second)
        self.assertTrue(self.db.get_species_by_record(first)[0].is_lifer)

    def test_legacy_duplicates_count_observations_not_rows(self):
        rid = self.add("小鸊鷉", "2026-01-01")
        with self.db.conn:
            self.db.conn.execute(
                "INSERT INTO record_species (record_id, species_name, is_lifer) VALUES (?, ?, 1)",
                (rid, " 小 䴙䴘 "),
            )
        # Reading old data must not require a destructive name migration.
        self.assertEqual(self.db.record_species_count(rid), 1)
        self.assertEqual(self.db.get_species_stats()[0]["record_count"], 1)
        self.assertEqual(len(self.db.species_names_by_record()[rid]), 1)
        self.assertEqual(sum(sp.is_lifer for sp in self.db.get_species_by_record(rid)), 1)
        self.db.recalculate_all_lifers()
        self.assertEqual(self.db.conn.execute(
            "SELECT SUM(is_lifer) FROM record_species").fetchone()[0], 1)
        self.assertEqual(self.db.conn.execute(
            "SELECT COUNT(*) FROM record_species").fetchone()[0], 2)

    def test_case_variants_share_history(self):
        self.add("BirdA", "2026-01-01")
        self.add("birda", "2026-02-01")
        self.assertEqual(self.db.total_species_count(), 1)
        self.assertEqual(self.db.get_species_stats()[0]["record_count"], 2)
        self.assertFalse(self.db.check_is_lifer("BIRDA", "2026-03-01"))

    def test_legacy_aliases_show_unique_species_count_in_dialogs(self):
        from PyQt5.QtWidgets import QApplication, QLabel
        from bird_app.ui.record_dialog import RecordDialog
        from bird_app.ui.view_dialog import ViewRecordDialog
        app = QApplication.instance() or QApplication([])
        rid = self.add("小鸊鷉", "2026-01-01")
        with self.db.conn:
            self.db.conn.execute(
                "INSERT INTO record_species (record_id, species_name) VALUES (?, ?)",
                (rid, "小䴙䴘"),
            )
        edit = RecordDialog(self.db, rid)
        view = ViewRecordDialog(self.db, self.db.get_record_by_id(rid),
                                self.db.get_species_by_record(rid))
        try:
            self.assertTrue(edit.species_count_label.text().startswith("已添加 1 种"))
            self.assertIn("鸟种记录（1 种）", [label.text() for label in view.findChildren(QLabel)])
        finally:
            edit.close()
            view.close()
            edit.deleteLater()
            view.deleteLater()
            app.processEvents()

    def test_invalid_historical_dates_are_reported_without_data_loss(self):
        self.add("鸟A", "2026-01-01")
        bad_id = self.add("鸟B", "unknown")
        self.add("鸟C", "2026-13-01")
        for granularity in ("day", "month", "quarter", "year"):
            with self.subTest(granularity=granularity):
                try:
                    timeline = self.db.species_timeline(granularity)
                except Exception as exc:
                    self.fail(f"Historical invalid dates crashed statistics: {exc}")
                self.assertEqual(len(timeline["points"]), 1)
                self.assertEqual(timeline["total_species"], 3)
                self.assertEqual(timeline["record_count"], 3)
                self.assertEqual(len(timeline["invalid_records"]), 2)
                self.assertEqual(timeline["first_date"], "2026-01-01")
                self.assertEqual(timeline["last_date"], "2026-01-01")
        self.assertEqual(self.db.get_record_by_id(bad_id).date, "unknown")

    def test_only_invalid_dates_produce_empty_curve_and_keep_totals(self):
        self.add("鸟A", "unknown")
        try:
            timeline = self.db.species_timeline()
        except Exception as exc:
            self.fail(f"Invalid-only database crashed statistics: {exc}")
        self.assertEqual(timeline["points"], [])
        self.assertEqual(timeline["first_date"], "")
        self.assertEqual(timeline["total_species"], 1)
        self.assertEqual(len(timeline["invalid_records"]), 1)

    def test_legacy_recognizable_date_formats_are_plotted(self):
        self.add("鸟A", "2026/1/2")
        timeline = self.db.species_timeline()
        self.assertEqual(timeline["points"][0]["label"], "2026-01-02")
        self.assertEqual(timeline["invalid_records"], [])

    def test_stats_page_discloses_omitted_dates_and_clears_warning(self):
        from PyQt5.QtWidgets import QApplication
        from bird_app.ui.main_window import StatsPage
        app = QApplication.instance() or QApplication([])
        rid = self.add("鸟A", "unknown")
        page = StatsPage(self.db)
        try:
            try:
                page.refresh()
            except Exception as exc:
                self.fail(f"Stats page failed on historical invalid dates: {exc}")
            self.assertEqual(page.curve_widget.point_count, 0)
            self.assertIn("1", page.curve_warning.text())
            self.assertFalse(page.curve_warning.isHidden())
            self.db.update_record(Record(id=rid, location="fixed", date="2026-01-01"),
                                  self.db.get_species_by_record(rid))
            page.refresh()
            self.assertTrue(page.curve_warning.isHidden())
            self.assertEqual(page.curve_widget.point_count, 1)
        finally:
            page.close()
            page.deleteLater()
            app.processEvents()


class DateValidationTests(unittest.TestCase):
    def test_rejects_trailing_garbage_and_invalid_times(self):
        for text in ("2026-05-29abc", "2026-05-299", "2026年5月9日备注",
                     "2026-05-29 25:00:00", "2026-05-29 08:60:00",
                     "2026-05-29 08:31:99", "2026-05-29 08:31:00junk",
                     "2026-05/29", "2026-02-30"):
            with self.subTest(text=text):
                self.assertIsNone(normalize_date(text))

    def test_preserves_supported_date_and_datetime_inputs(self):
        for text in ("2026-05-09", " 2026/5/9 ", "2026.5.9", "2026年5月9日",
                     "2026-05-09 08:31:00", "2026-05-09T08:31:00",
                     "2026-05-09 08:31", "2026-05-09T08:31:00.123+08:00"):
            with self.subTest(text=text):
                self.assertEqual(normalize_date(text), "2026-05-09")


if __name__ == "__main__":
    unittest.main()
