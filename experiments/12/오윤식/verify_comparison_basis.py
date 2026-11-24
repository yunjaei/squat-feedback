"""비교 구간·경계 주석·본문 집계가 실제 자료와 일치하는지 검사한다."""

import copy
import csv
import importlib.util
import unittest
from pathlib import Path

from .recalibrate_heel import OUT, ROOT, read
from .comparison_reporting import (AUTO_BASIS, HUMAN_BASIS, automatic_comparison,
    comparison_claims, validate_comparison_text, validate_reporting, without_reporting)


class ComparisonBasisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = read(OUT/'current.json')

    def test_review_boundary_notes(self):
        rows = read(OUT/'current.json')['datasets']['02_heel_lift']['rows']
        for index, event, offset in [(3, 13843, 24), (4, 16172, 95)]:
            with self.subTest(rep=index+1):
                self.assertEqual(rows[index].get('boundary_note'), '자동 구간 시작 직전 감지')
                self.assertEqual(rows[index]['sensor_before_start_ms'], event)
                self.assertEqual(rows[index]['sensor_before_start_offset_ms'], offset)
                self.assertEqual(rows[index]['sensor_events_auto_interval'], [])
                self.assertEqual(rows[index]['camera_sensor_comparison_auto_interval'], '일치')
                self.assertIn('정답으로 해석하지 않음', rows[index]['agreement_interpretation'])
        self.assertEqual(read(OUT/'current.json')['datasets']['02_heel_lift']['sensor_events_outside_auto_intervals'],
                         [8906, 13843, 16172])

    def test_separate_basis_counts_and_csv_annotations(self):
        data = self.report['datasets']
        self.assertEqual(data['02_heel_lift']['comparison_summary']['automatic']['counts'],
                         {'일치':2, '불일치':3, '보류':0, '센서 확인 불가':0})
        self.assertEqual(data['l09']['comparison_summary']['human']['counts']['일치'], 10)
        self.assertEqual(data['l09']['comparison_summary']['human']['basis'], HUMAN_BASIS)
        self.assertEqual(data['l09']['comparison_summary']['automatic']['counts']['일치'], 7)
        self.assertEqual(data['l09']['comparison_summary']['automatic']['counts']['불일치'], 3)
        self.assertEqual([r['rep'] for r in data['l09']['rows'] if r['camera_sensor_comparison_auto_interval']=='불일치'], [8,9,10])
        with (OUT/'02_heel_lift_sensor_comparison.csv').open(encoding='utf-8-sig',newline='') as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual((rows[3]['sensor_before_start_offset_ms'],rows[4]['sensor_before_start_offset_ms']),('24','95'))
        self.assertTrue(all(row['comparison_basis']==AUTO_BASIS for row in rows))
        with (OUT/'current_human_comparison.csv').open(encoding='utf-8-sig',newline='') as stream:
            self.assertTrue(all(row['비교 기준']==HUMAN_BASIS for row in csv.DictReader(stream)))

    def test_half_open_intervals_and_sensor_unavailable(self):
        self.assertEqual(automatic_comparison('good',100,200,[99,100,199,200],available=True),([100,199],'불일치'))
        self.assertEqual(automatic_comparison('good',100,200,[],available=True),([],'일치'))
        self.assertEqual(automatic_comparison('good',100,200,[],available=False),(None,'센서 확인 불가'))
        self.assertEqual(automatic_comparison('withheld',100,200,[100],available=True),([100],'보류'))

    def test_generated_reporting_and_tampered_annotations(self):
        validate_reporting(self.report)
        for field, value in [('sensor_before_start_offset_ms',25),('boundary_note',''),('comparison_basis',HUMAN_BASIS)]:
            changed=copy.deepcopy(self.report)
            changed['datasets']['02_heel_lift']['rows'][3][field]=value
            with self.assertRaises(ValueError):
                validate_reporting(changed)
        changed=copy.deepcopy(self.report)
        changed['datasets']['l09']['comparison_summary']['human']['counts']['일치']=7
        with self.assertRaises(ValueError):
            validate_reporting(changed)

    def test_body_rejects_wrong_numbers_and_missing_basis(self):
        body='\n'.join(comparison_claims(self.report))
        validate_comparison_text(body,self.report)
        validate_comparison_text((OUT.parent.parent/'뒤꿈치-재조정-기록.md').read_text(encoding='utf-8'), self.report)
        for wrong in [body.replace('② 자동 구간 기준: 일치 2회·불일치 3회.','② 자동 구간 기준: 일치 0회·불일치 5회.'),
                      body.replace('L09 사람 구간 기준:','L09:'),
                      body+'\n| ② | 각 1건이라 5회 불일치 |',
                      body+'\n| L09 | 카메라–센서 10회 일치 |']:
            with self.assertRaises(ValueError):
                validate_comparison_text(wrong,self.report)

    def test_display_projection_preserves_unknown_and_analysis_fields(self):
        data=self.report['datasets']['l09']
        stripped=without_reporting(data)
        self.assertEqual(stripped['assessment'],data['assessment'])
        self.assertEqual(stripped['repetitions'],data['repetitions'])
        changed=copy.deepcopy(data);changed['rows'][0]['unexpected_field']=True
        self.assertIn('unexpected_field',without_reporting(changed)['rows'][0])

    @unittest.skipUnless((ROOT.parent/'뒤꿈치-PR-게시점검.py').exists(),'개인 바깥 게시 도구가 없는 환경')
    def test_actual_publication_guard_rejects_bad_body(self):
        path=ROOT.parent/'뒤꿈치-PR-게시점검.py'
        spec=importlib.util.spec_from_file_location('heel_publication_guard',path)
        guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard)
        body=guard.render(draft=True)
        guard.validate_body(body,self.report)
        for wrong in [body.replace('② 자동 구간 기준: 일치 2회·불일치 3회.','② 자동 구간 기준: 일치 0회·불일치 5회.'),
                      body.replace('L09 사람 구간 기준:','L09:')]:
            with self.assertRaises(ValueError):
                guard.validate_body(wrong,self.report)


if __name__ == '__main__':
    unittest.main()
