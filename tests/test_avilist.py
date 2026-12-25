"""AviList integration against real CSV/XLS assets and temporary observation data."""
import csv
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bird_app import checklist as catalogue
from bird_app.database import Database
from bird_app.web_service import BirdService


FIELDS = ['#', 'RANK', 'ORDER', 'FAMILY', 'FAMILY: ENGLISH NAME', 'SCIENTIFIC NAME',
          'ENGLISH NAME: AVILIST', '中文 (SIM)', 'IUCN RED LIST CATEGORY']
ROOT = Path(__file__).resolve().parents[1]


class AviListTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.folder = Path(self.temporary.name)
        self.csv = self.folder / 'birds.csv'
        self.db_path = self.folder / 'records.db'
        self.write_csv([
            ('order', 'Struthioniformes', 'Ostriches', '', ''),
            ('species', 'Struthio molybdophanes', 'Somali Ostrich', '灰颈鸵鸟', 'VU'),
            ('species', 'Egretta garzetta', 'Little Egret', '白鹭', ''),
            ('subspecies', 'Egretta garzetta garzetta', '', '白鹭指名亚种', 'LC'),
            ('species', 'Leiothrix lutea', 'Red-billed Leiothrix', '红嘴相思鸟', 'LC'),
        ])

    def tearDown(self):
        self.temporary.cleanup()

    def write_csv(self, rows):
        with self.csv.open('w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=FIELDS)
            writer.writeheader()
            for index, (rank, scientific, english, chinese, risk) in enumerate(rows, 1):
                writer.writerow({'#': index, 'RANK': rank, 'SCIENTIFIC NAME': scientific,
                                 'ENGLISH NAME: AVILIST': english, '中文 (SIM)': chinese,
                                 'IUCN RED LIST CATEGORY': risk})

    def load(self, file=None):
        with patch.object(catalogue, 'AVILIST_PATH', str(file or self.csv), create=True):
            result = catalogue.BirdChecklist()
            result.load()
            return result

    def service(self, checklist):
        service = BirdService(str(self.db_path))
        service._checklist = checklist
        return service

    def test_species_rank_not_iucn_controls_candidates(self):
        checklist = self.load()
        self.assertTrue({'灰颈鸵鸟', '白鹭', '红嘴相思鸟'}.issubset(checklist.species_names()))
        self.assertNotIn('白鹭指名亚种', checklist.species_names())
        self.assertNotIn('Struthioniformes', checklist.species_names())
        self.assertEqual(checklist.exact_match('白鹭').iucn_status, 'LC')

    def test_english_scientific_and_chinese_queries_find_same_species(self):
        service = self.service(self.load())
        for query in ('灰颈', 'somali ostrich', 'Struthio molybdophanes'):
            self.assertEqual(service.suggest_species(query)['data']['names'][0], '灰颈鸵鸟')

    def test_species_without_chinese_uses_scientific_name(self):
        self.write_csv([('species', 'Testus novus', 'Test Bird', '', '')])
        checklist = self.load()
        self.assertIn('Testus novus', checklist.species_names())
        self.assertIsNotNone(checklist.exact_match('testus novus'))

    def test_scientific_fallback_display_keeps_word_spacing_after_save(self):
        self.write_csv([('species', 'Testus novus', 'Test Bird', '', '')])
        service = self.service(self.load())
        saved = service.save_record({'location': 'Forest', 'date': '2026-10-28',
                                     'species': [{'species_name': 'Test Bird'}]})
        self.assertTrue(saved['ok'], saved)
        self.assertEqual(service.list_records()['data']['records'][0]['species_names'], ['Testus novus'])
        record = service.get_record(saved['data']['record_id'])['data']
        self.assertEqual(record['species'][0].get('display_name'), 'Testus novus')

    def test_parenthesized_chinese_alias_is_searchable(self):
        self.write_csv([('species', 'Mergellus albellus', 'Smew', '斑头秋沙鸭 (白秋沙鸭)', 'LC')])
        checklist = self.load()
        self.assertIn('斑头秋沙鸭', checklist.species_names())
        info = checklist.exact_match('白秋沙鸭')
        self.assertIsNotNone(info)
        self.assertEqual(info.chinese_name, '斑头秋沙鸭')

    def test_national_protection_is_supplemented_by_unambiguous_scientific_match(self):
        info = self.load().exact_match('红嘴相思鸟')
        self.assertEqual(info.protection_level, '二级')

    def test_split_name_conflict_does_not_spread_national_protection(self):
        self.write_csv([
            ('species', 'Leiothrix example', 'New Bird', '红嘴相思鸟', 'LC'),
            ('species', 'Leiothrix lutea', 'Red-billed Leiothrix', '新相思鸟', 'LC'),
        ])
        checklist = self.load()
        self.assertIsNotNone(checklist.exact_match('新相思鸟'))
        self.assertEqual(checklist.exact_match('新相思鸟').protection_level, '')
        self.assertTrue(getattr(checklist, 'mapping_issues', []))

    def test_missing_csv_falls_back_with_visible_source_and_warning(self):
        checklist = self.load(self.folder / 'absent.csv')
        self.assertTrue(checklist.loaded)
        self.assertIn('中国', getattr(checklist, 'source_label', ''))
        self.assertTrue(getattr(checklist, 'load_warning', None))

    def test_missing_iucn_still_resolves_saves_and_shows_avilist_source(self):
        service = self.service(self.load())
        resolved = service.resolve_species('Little Egret', '2026-10-28')['data']
        self.assertEqual(resolved['species']['species_name'], '白鹭')
        self.assertEqual(resolved['species']['english_name'], 'Little Egret')
        self.assertIsNone(resolved['warning'])
        result = service.save_record({'location': 'Wetland', 'date': '2026-10-28',
                                     'species': [{'species_name': 'Egretta garzetta'}]})
        self.assertTrue(result['ok'], result)
        profile = service.get_species_profile('白鹭')['data']
        self.assertEqual(profile['english_name'], 'Little Egret')
        self.assertIn('AviList', profile['metadata_source'])
        self.assertEqual(profile['conservation']['label'], '无危（LC）')

    def test_historic_names_counts_and_bytes_are_not_migrated_on_read(self):
        service = self.service(self.load())
        result = service.save_record({'location': 'Old wetland', 'date': '2025-01-01',
                                     'species': [{'species_name': '旧观鸟名称'}]})
        self.assertTrue(result['ok'], result)
        before = hashlib.sha256(self.db_path.read_bytes()).digest()
        data = service.list_records()['data']
        self.assertEqual(data['records'][0]['species_names'], ['旧观鸟名称'])
        self.assertEqual(data['total_species'], 1)
        service.statistics('day')
        self.assertEqual(hashlib.sha256(self.db_path.read_bytes()).digest(), before)

    def test_csv_blank_iucn_uses_confirmed_legacy_grade(self):
        service = self.service(self.load())
        db = Database(str(self.db_path))
        try:
            db.conn.execute("INSERT INTO records(location,date) VALUES('Old','2024-01-01')")
            db.conn.execute("INSERT INTO record_species(record_id,species_name,iucn_status) VALUES(1,'白鹭','LC')")
            db.conn.commit()
        finally:
            db.close()
        data = service.get_species_profile('白鹭')['data']
        self.assertEqual(data['conservation']['label'], '无危（LC）')
        self.assertIn('AviList', data['metadata_source'])

    def test_real_uploaded_file_loads_all_species_including_blank_names_and_risks(self):
        checklist = self.load(ROOT / 'resources/avilist-basic-33698-taxa.csv')
        self.assertTrue(checklist.loaded, checklist.load_error)
        self.assertEqual(checklist.details()['avilist_species_count'], 11172)
        self.assertGreaterEqual(len(checklist.species_names()), 11172)
        self.assertIsNotNone(checklist.exact_match('灰颈鸵鸟'))
        self.assertEqual(checklist.exact_match('白鹭').iucn_status, 'LC')
        self.assertEqual(checklist.exact_match('仙八色鸫').iucn_status, 'VU')

    def test_legacy_stonechat_is_searchable_and_reports_its_actual_source(self):
        checklist = self.load(ROOT / 'resources/avilist-basic-33698-taxa.csv')
        self.assertIn('黑喉石䳭', checklist.species_names())
        service = self.service(checklist)
        for query in ('黑喉石䳭', 'Siberian Stonechat', 'Saxicola maurus'):
            result = service.suggest_species(query)['data']
            self.assertIn('黑喉石䳭', result['names'])
            self.assertIn('中国', result.get('sources', {}).get('黑喉石䳭', ''))
        self.assertIn('灰颈鸵鸟', checklist.species_names())
        self.assertNotIn('鸭科', checklist.species_names())

    def test_english_and_scientific_entries_cannot_create_duplicate_species(self):
        service = self.service(self.load())
        result = service.save_record({'location': 'Wetland', 'date': '2026-10-28', 'species': [
            {'species_name': 'Little Egret'}, {'species_name': 'Egretta garzetta'}, {'species_name': '白鹭'}]})
        self.assertTrue(result['ok'], result)
        self.assertEqual(service.list_records()['data']['total_species'], 1)
        record = service.get_record(result['data']['record_id'])['data']
        self.assertEqual(len(record['species']), 1)

    def test_malformed_csv_does_not_publish_partial_entries_and_warns_on_fallback(self):
        self.csv.write_text('RANK,SCIENTIFIC NAME\nspecies,Badus partial\n', encoding='utf-8')
        checklist = self.load()
        self.assertTrue(checklist.loaded)
        self.assertTrue(checklist.load_warning)
        self.assertIsNone(checklist.exact_match('Badus partial'))

    def test_historical_taxonomy_conflict_keeps_old_protection_with_source_warning(self):
        self.write_csv([('species', 'Leiothrix example', 'New Bird', '红嘴相思鸟', 'VU'),
                        ('species', 'Leiothrix lutea', 'Old Bird', '新相思鸟', 'EN')])
        service = self.service(self.load())
        db = Database(str(self.db_path))
        try:
            db.conn.execute("INSERT INTO records(location,date) VALUES('Old','2024-01-01')")
            db.conn.execute("INSERT INTO record_species(record_id,species_name) VALUES(1,'红嘴相思鸟')")
            db.conn.commit()
        finally:
            db.close()
        data = service.get_species_profile('红嘴相思鸟')['data']
        self.assertIn('待核对', data['metadata_source'])
        self.assertEqual(data['protection']['label'], '国家二级保护')

    def test_avilist_critically_endangered_qualifiers_are_explained(self):
        from bird_app.species_profile import conservation_labels
        self.assertIn('可能灭绝', conservation_labels('', 'CR (PE)')[1]['label'])
        self.assertIn('可能野外灭绝', conservation_labels('', 'CR (PEW)')[1]['label'])

    def test_protection_cards_include_history_resolved_yellow_breasted_bunting(self):
        service = self.service(self.load(ROOT / 'resources/avilist-basic-33698-taxa.csv'))
        for name in ('黄胸鹀', '勺嘴鹬'):
            saved = service.save_record({'location': 'Wetland', 'date': '2026-11-03',
                                         'species': [{'species_name': name}]})
            self.assertTrue(saved['ok'], saved)
        before = hashlib.sha256(self.db_path.read_bytes()).digest()
        data = service.statistics('day')['data']
        self.assertEqual(data['totals']['level1'], 2)
        self.assertEqual(data['totals']['level2'], 0)
        names = [row['species_name'] for row in data['species_stats']
                 if any(b['kind'] == 'protection' and b['text'] == '一级' for b in row['badges'])]
        self.assertEqual(set(names), {'黄胸鹀', '勺嘴鹬'})
        self.assertEqual(hashlib.sha256(self.db_path.read_bytes()).digest(), before)

    def test_screenshot_species_have_merged_iucn_in_record_editor_without_rewriting_db(self):
        service = self.service(self.load(ROOT / 'resources/avilist-basic-33698-taxa.csv'))
        db = Database(str(self.db_path))
        try:
            db.conn.execute("INSERT INTO records(location,date) VALUES('Wetland','2026-11-03')")
            for name in ('白鹭','金腰燕','珠颈斑鸠'):
                db.conn.execute("INSERT INTO record_species(record_id,species_name,iucn_status) VALUES(1,?,'')", (name,))
            db.conn.commit()
        finally:
            db.close()
        before = hashlib.sha256(self.db_path.read_bytes()).digest()
        rows = service.get_record(1)['data']['species']
        self.assertEqual([r['iucn_status'] for r in rows], ['LC','LC','LC'])
        self.assertTrue(all(r['english_name'] for r in rows))
        for name in ('白鹭','金腰燕','珠颈斑鸠'):
            self.assertEqual(service.get_species_profile(name)['data']['conservation']['label'], '无危（LC）')
        self.assertEqual(hashlib.sha256(self.db_path.read_bytes()).digest(), before)

    def test_same_species_old_and_new_names_share_counts_timeline_and_lifer(self):
        service = self.service(self.load(ROOT / 'resources/avilist-basic-33698-taxa.csv'))
        db = Database(str(self.db_path))
        try:
            for day,name in (('2025-01-01','雉鸡'),('2026-01-01','环颈雉')):
                record = db.conn.execute("INSERT INTO records(location,date) VALUES('Forest',?)", (day,))
                db.conn.execute("INSERT INTO record_species(record_id,species_name) VALUES(?,?)", (record.lastrowid,name))
            db.conn.commit()
        finally:
            db.close()
        before = hashlib.sha256(self.db_path.read_bytes()).digest()
        data = service.statistics('day')['data']
        self.assertEqual(data['totals']['species'], 1)
        self.assertEqual(len(data['species_stats']), 1)
        self.assertEqual([p['cumulative'] for p in data['timeline']['points']], [1,1])
        self.assertEqual([p['new_species'] for p in data['timeline']['points']], [1,0])
        self.assertFalse(service.get_record(2)['data']['species'][0]['is_lifer'])
        self.assertEqual(service.get_species_profile('雉鸡')['data']['summary']['record_count'], 2)
        self.assertEqual(hashlib.sha256(self.db_path.read_bytes()).digest(), before)

    def test_avilist_nonempty_risk_wins_over_old_lc(self):
        self.write_csv([('species','Egretta garzetta','Little Egret','白鹭','NT')])
        service = self.service(self.load())
        result = service.save_record({'location':'Wetland','date':'2026-11-03','species':[{'species_name':'白鹭'}]})
        self.assertTrue(result['ok'], result)
        self.assertEqual(service.get_record(result['data']['record_id'])['data']['species'][0]['iucn_status'], 'NT')

    def test_two_catalogues_missing_risk_do_not_fabricate_lc(self):
        self.write_csv([('species','Testus ignotus','Unknown Bird','无分级测试鸟','')])
        service = self.service(self.load())
        result = service.save_record({'location':'Forest','date':'2026-11-03','species':[{'species_name':'无分级测试鸟'}]})
        self.assertTrue(result['ok'], result)
        self.assertEqual(service.get_species_profile('无分级测试鸟')['data']['conservation']['label'], '未标注')

    def test_missing_avilist_chinese_name_is_filled_from_same_legacy_species(self):
        self.write_csv([('species','Saxicola maurus','Siberian Stonechat','','')])
        checklist = self.load()
        self.assertEqual(checklist.exact_match('黑喉石䳭').chinese_name, '黑喉石䳭')
        self.assertEqual(checklist.species_names().count('黑喉石䳭'), 1)
        self.assertNotIn('Saxicola maurus', checklist.species_names())

    def test_search_returns_one_merged_result_for_old_and_new_names(self):
        checklist = self.load(ROOT / 'resources/avilist-basic-33698-taxa.csv')
        self.assertEqual(checklist.suggest_names('Phasianus colchicus'), ['环颈雉'])
        self.assertEqual(checklist.suggest_names('雉鸡'), ['环颈雉'])


if __name__ == '__main__':
    unittest.main()
