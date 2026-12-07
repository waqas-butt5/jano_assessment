"""Classify pediatric BP against published AAP 2017 age/sex/height tables.

This evaluates a reading, not a diagnosis. No exact percentile, interpolation,
height extrapolation or independent emergency diagnosis is invented.
"""
from bisect import bisect_left
import json
import math
from pathlib import Path

REFERENCE_FILE = Path(__file__).with_name('clinical_rules') / 'pediatric_bp_aap2017.json'


class PediatricBloodPressureReference:
    # 功能：加载有来源与校验值的原始参考表，运行时不依赖网络或第三方计算服务。
    def __init__(self, reference=None, reference_file=REFERENCE_FILE):
        self.reference = reference if reference is not None else json.loads(Path(reference_file).read_text())

    # 功能：按单个已发表身高列分类本次读数，应用指南表3的较低绝对上限。
    @staticmethod
    def category_at_column(row, column, systolic, diastolic):
        thresholds = (
            ('stage_2_range', 'p95_plus_12', 140, 90),
            ('stage_1_range', 'p95', 130, 80),
            ('elevated_range', 'p90', 120, 80),
        )
        for category, percentile, systolic_cap, diastolic_cap in thresholds:
            if (systolic >= min(row[percentile]['systolic'][column], systolic_cap)
                    or diastolic >= min(row[percentile]['diastolic'][column], diastolic_cap)):
                return category
        return 'below_high_bp_thresholds'

    # 功能：按年龄、性别和实测身高查表；身高跨列分类不一致或缺失资料时明确要求复核。
    def classify(self, *, age_years, sex, height_cm, systolic, diastolic):
        result = {'category': 'not_evaluable', 'reference_id': self.reference['reference_id'],
                  'is_diagnosis': False}
        values = {'age_years': age_years, 'height_cm': height_cm,
                  'systolic': systolic, 'diastolic': diastolic}
        for name, value in values.items():
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) or value <= 0):
                return dict(result, reason='missing_or_invalid_' + name)
        if not 1 <= age_years < 13:
            return dict(result, reason='age_outside_1_to_12_year_table')
        if sex not in ('M', 'F'):
            return dict(result, reason='missing_or_unsupported_reference_sex')
        if systolic <= diastolic:
            return dict(result, reason='inconsistent_systolic_diastolic_pair')
        age_group = math.floor(age_years)
        row = self.reference['tables'][sex][str(age_group)]
        heights = row['height_cm']
        if not heights[0] <= height_cm <= heights[-1]:
            return dict(result, reason='height_outside_published_columns', age_group=age_group,
                        supported_height_cm=[heights[0], heights[-1]])
        upper = bisect_left(heights, height_cm)
        lower = upper if heights[upper] == height_cm else upper - 1
        columns = sorted(set([lower, upper]))
        categories = [self.category_at_column(row, index, systolic, diastolic) for index in columns]
        reference_columns = []
        for index in columns:
            reference_columns.append(dict(
                height_cm=heights[index], height_percentile=self.reference['height_percentiles'][index],
                p90={metric: row['p90'][metric][index] for metric in ('systolic', 'diastolic')},
                p95={metric: row['p95'][metric][index] for metric in ('systolic', 'diastolic')},
                p95_plus_12={metric: row['p95_plus_12'][metric][index] for metric in ('systolic', 'diastolic')}))
        category = categories[0] if len(set(categories)) == 1 else 'boundary_uncertain'
        return dict(result, category=category, reason='published_table_comparison',
                    age_group=age_group, sex=sex, height_cm=height_cm,
                    source_table=4 if sex == 'M' else 5, source_pdf_page=row['pdf_page'],
                    height_percentile_bounds=[self.reference['height_percentiles'][lower],
                                              self.reference['height_percentiles'][upper]],
                    reference_columns=reference_columns, possible_categories=list(dict.fromkeys(categories)))
