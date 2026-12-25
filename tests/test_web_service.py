"""Exercise desktop bridge operations against temporary databases."""
import os
import tempfile
import unittest
from datetime import date

from bird_app.models import Record
from bird_app.web_service import BirdService, _record_summary


class WebServiceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.service = BirdService(os.path.join(self.directory.name, "records.db"))
        self.payload = {
            "location": "Test wetland", "date": "2026-10-02",
            "equipment": "", "notes": "", "species": [{"species_name": "白鹭"}],
        }

    def tearDown(self):
        self.directory.cleanup()

    def create_record(self):
        result = self.service.save_record(self.payload)
        self.assertTrue(result["ok"], result)
        return result["data"]["record_id"]

    def test_read_edit_and_delete_record(self):
        record_id = self.create_record()
        result = self.service.get_record(record_id)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["data"]["record"]["location"], self.payload["location"])
        updated = {**self.payload, "id": record_id, "location": "Updated wetland"}
        self.assertTrue(self.service.save_record(updated)["ok"])
        self.assertEqual(self.service.list_records()["data"]["total_records"], 1)
        self.assertEqual(self.service.get_record(record_id)["data"]["record"]["location"], "Updated wetland")
        deleted = self.service.delete_record(record_id)
        self.assertTrue(deleted["ok"], deleted)
        self.assertEqual(self.service.list_records()["data"]["total_records"], 0)

    def test_resolve_species_accepts_valid_name(self):
        result = self.service.resolve_species(" 白鹭 ", "2026-10-02")
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["data"]["species"]["species_name"], "白鹭")

    def test_invalid_ids_return_validation_errors(self):
        for operation in (self.service.get_record, self.service.delete_record):
            for record_id in (None, True, 0, -1, "1"):
                with self.subTest(operation=operation.__name__, record_id=record_id):
                    result = operation(record_id)
                    self.assertFalse(result["ok"])
                    self.assertIn("编号无效", result["error"])

    def test_statistics_distinguish_new_species_from_observed_species(self):
        for day, names in (("2026-01-01", ["白鹭"]),
                           ("2026-01-02", ["白鹭", "苍鹭"]),
                           ("2026-01-03", ["白鹭"])):
            result = self.service.save_record({**self.payload, "date": day,
                                               "species": [{"species_name": name} for name in names]})
            self.assertTrue(result["ok"], result)
        daily = self.service.statistics("day")["data"]["timeline"]["points"]
        self.assertEqual([point["count"] for point in daily], [1, 2, 1])
        self.assertEqual([point["new_species"] for point in daily], [1, 1, 0])
        self.assertEqual([point["cumulative"] for point in daily], [1, 2, 2])
        for granularity in ("month", "quarter", "year"):
            point = self.service.statistics(granularity)["data"]["timeline"]["points"][0]
            self.assertEqual(point["new_species"], 2)
        summary = self.service.list_records()["data"]["summary"]
        self.assertEqual(summary["first_observation_date"], "2026-01-01")
        self.assertEqual(summary["last_observation_date"], "2026-01-03")


class RecordSummaryTests(unittest.TestCase):
    def test_empty_and_invalid_dates(self):
        for records in ([], [Record(date="invalid")]):
            self.assertEqual(_record_summary(records, date(2026, 10, 2)), {
                "first_observation_date": None, "last_observation_date": None, "watching_days": 0,
            })

    def test_calendar_span_is_inclusive_and_ignores_record_order(self):
        records = [Record(date="2026-09-29"), Record(date="bad"), Record(date="2024/02/12")]
        summary = _record_summary(records, date(2026, 10, 2))
        self.assertEqual(summary["first_observation_date"], "2024-02-12")
        self.assertEqual(summary["last_observation_date"], "2026-09-29")
        self.assertEqual(summary["watching_days"], (date(2026, 10, 2) - date(2024, 2, 12)).days + 1)

    def test_leap_day_same_day_and_future_date(self):
        self.assertEqual(_record_summary([Record(date="2024-02-28")], date(2024, 3, 1))["watching_days"], 3)
        self.assertEqual(_record_summary([Record(date="2026-10-02")], date(2026, 10, 2))["watching_days"], 1)
        self.assertEqual(_record_summary([Record(date="2026-10-03")], date(2026, 10, 2))["watching_days"], 0)


if __name__ == "__main__":
    unittest.main()
