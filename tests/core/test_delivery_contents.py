"""Check the release boundary without credentials or external model calls."""
import hashlib
import json
import re
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]


def test_manual_only_delivery_has_no_case_inputs_or_patient_simulator():
    # Respect the intentionally removed recorded Case 3 files and profile templates.
    assert not (ROOT/'testing').exists()
    assert not (ROOT/'examples').exists()
    assert not (ROOT/'demo/tests').exists()
    assert (ROOT/'demo/run.py').is_file()
    assert (ROOT/'tests/demo/test_web_ui.py').is_file()
    assert not (ROOT/'demo/patient_simulator.py').exists()


def test_shared_environment_template_has_no_api_credentials():
    values = dotenv_values(ROOT/'core/.env.example')
    assert values['OPENAI_API_KEY'] == ''
    assert values['LLM_MODEL']
    assert values['OPENAI_BASE_URL'].startswith('https://')


def test_selected_source_assets_match_release_manifest():
    manifest = json.loads((ROOT/'docs/delivery/DELIVERY_MANIFEST.json').read_text())
    for item in manifest['copied_files']:
        assert hashlib.sha256((ROOT/item['target']).read_bytes()).hexdigest() == item['sha256'], item['target']
    for item in manifest['release_inventory']:
        assert hashlib.sha256((ROOT/item['path']).read_bytes()).hexdigest() == item['sha256'], item['path']
    assert not (ROOT/'archive').exists()
    assert not (ROOT/'testing').exists()


def test_two_static_score_snapshots_have_all_three_blocks_without_extra_case_data():
    # 功能：交付仅增加两份完整静态评分，不引入病例输入或批量测试程序。
    expected = [('glm_20261130_154921', 'glm-5.3-flashx'),
                ('qwen_20261201_105858', 'qwen3.8-flash')]
    for directory, model in expected:
        path = ROOT / 'docs/evaluation' / directory
        assert sorted(p.name for p in path.iterdir()) == ['scores_summary.json', 'scores_summary.md', 'source.json']
        report = json.loads((path/'scores_summary.json').read_text())
        assert report['scored'] == report['total'] == 21
        for row in report['items']:
            saved = row['complete_scores']
            assert saved['interview_model'] == model
            assert saved['hard_gates']['passed'] == row['hard_gates_passed']
            assert saved['clinical_quality']['score'] == row['clinical_score']
            assert saved['clinical_quality']['metric_scores'] == row['metrics']
            assert saved['engineering_metrics']['tokens']
        text = (path/'scores_summary.md').read_text()
        assert text.count('## Complete scoring appendix: hard gates, clinical quality, and engineering metrics') == 1
        assert 'Engineering metrics' in text and 'Clinical quality' in text
        assert re.search(r'[\u3400-\u9fff]', text) is None
