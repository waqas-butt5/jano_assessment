"""Regenerate only the summary from a persisted local consultation state."""
import argparse
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from time import perf_counter
from zoneinfo import ZoneInfo

from core.app.engine import new_id
from core.app.interview_engine import InterviewEngine, StructuredOutputTelemetry
from core.app.service import now
from core.app.patient_messages import summary_review_text
from core.app.physician_summary import build_physician_summary_text, record_summary_revision
from core.app.storage import Store
from core.app.summary_replay import prepare_replay_state
from core.app.observability import TRACE
from core.interview.config import load_settings_from_env


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE = ROOT / 'demo/data/test_lab.sqlite3'


# 功能：校验并解析测试用问诊模型配置，不输出其中的密钥。
def profile_path(profile):
    normalized = profile.replace('-', '').replace('_', '').replace('.', '')
    if not normalized.isalnum():
        raise ValueError('Invalid interview profile name.')
    path = ROOT / 'model_profiles' / (profile + '.env')
    if not path.is_file():
        raise FileNotFoundError('Interview profile not found: ' + str(path))
    return path


# 功能：从内部审计中区分已修复的映射问题和仍无法验证的声明。
def provenance_diagnostics(audit):
    audit = audit or {}
    actions = audit.get('actions') or []
    mapping_repairs = [item for item in actions if item.get('action') in {
        'category_alias_repaired', 'unknown_source_ids_removed',
        'measurement_category_repaired', 'unchanged_fact_replacement_link_removed'}]
    unverified_removals = [item for item in actions if item.get('action') == 'fact_removed']
    return {
        'initial_mapping_error': audit.get('initial_error'),
        'repair_result': audit.get('result'),
        'mapping_repairs': mapping_repairs,
        'unverified_fact_removals': unverified_removals,
        'interpretation': (
            'mapping_repairs retained a claim after repairing its structure or valid source links; '
            'unverified_fact_removals mean the saved evidence could not support the claim. '
            'An unverified claim is not automatically false and requires transcript/context review.'
        ),
    }


# 功能：将内部事实映射审计渲染成便于人工复核的 Markdown 报告。
def audit_markdown(audit):
    audit = audit or {}
    lines = ['# Summary mapping audit', '']
    lines.append('Result: `' + str(audit.get('result') or 'no_mapping_error') + '`')
    initial = audit.get('initial_error')
    if initial:
        lines.extend(['', '## Initial mapping error', '',
                      '- Message: ' + str(initial.get('message')),
                      '- Details: `' + json.dumps(initial.get('details') or {}, ensure_ascii=False) + '`'])
    removed = [item for item in audit.get('actions') or []
               if item.get('disposition') == 'removed_from_summary']
    retained = [item for item in audit.get('actions') or []
                if item.get('disposition') == 'retained_after_repair']
    lines.extend(['', '## Removed unverified facts', ''])
    if not removed:
        lines.append('None.')
    for number, item in enumerate(removed, 1):
        lines.extend([
            '### ' + str(number) + '. Fact index ' + str(item.get('fact_index')),
            '',
            '- Original claim: ' + str(item.get('original_claim')),
            '- Original category: `' + str(item.get('original_category')) + '`',
            '- Original source IDs: `' + json.dumps(item.get('original_source_turn_ids') or []) + '`',
            '- Valid source IDs: `' + json.dumps(item.get('valid_source_turn_ids') or []) + '`',
            '- Invalid source IDs: `' + json.dumps(item.get('invalid_source_turn_ids') or []) + '`',
            '- Reason: `' + str(item.get('reason')) + '`',
            '- Explanation: ' + str(item.get('reason_explanation')),
            '- Review note: ' + str(item.get('human_review_note')),
            '',
        ])
    lines.extend(['## Retained after mapping repair', ''])
    if not retained:
        lines.append('None.')
    for item in retained:
        lines.append('- Fact index ' + str(item.get('fact_index')) + ': `'
                     + str(item.get('action')) + '`')
    return '\n'.join(lines).rstrip() + '\n'


# 功能：使用已持久化会话的副本单独生成总结，默认不改写原会话或数据库。
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('consultation_id')
    parser.add_argument('--interview-profile', default='glm-flashx')
    parser.add_argument('--database', type=Path, default=DEFAULT_DATABASE)
    parser.add_argument('--output-dir', type=Path,
                        default=ROOT / 'demo/summary_replays')
    parser.add_argument('--flat-output', action='store_true',
                        help='Save timestamp-prefixed files directly in --output-dir, beside existing summaries.')
    parser.add_argument('--include-summary-corrections', action='store_true',
                        help='Explicitly include later summary corrections; default uses only the original intake.')
    parser.add_argument('--update-database', action='store_true',
                        help=('Store the replay as a new current summary version. The previous '
                              'version remains in summary_history for audit.'))
    args = parser.parse_args()

    database = args.database.expanduser().resolve()
    # No Store constructor/CREATE statements on the default read-only path.
    with sqlite3.connect(database.as_uri() + '?mode=ro', uri=True) as db:
        row = db.execute('SELECT data FROM consultations WHERE id=?', (args.consultation_id,)).fetchone()
    if row is None:
        raise SystemExit('Consultation not found in database: ' + args.consultation_id)
    original = json.loads(row[0])
    source_hash = sha256(row[0].encode()).hexdigest()

    settings = load_settings_from_env(profile_path(args.interview_profile))
    engine = InterviewEngine(settings=settings)
    replay_state, selection = prepare_replay_state(original, include_summary_corrections=args.include_summary_corrections)
    captured_inputs = []
    captured_prompts = {}
    generate = engine.model.llm.generate_structured
    def capture(**kwargs):
        schema = kwargs['response_model'].__name__
        if schema in {'BaselineSummaryOutput','SummaryEvidenceReview','SummaryEvidencePatch','SummaryDisplayRepair'}:
            payload = json.loads(kwargs['user_prompt'])
            prompt_key = schema + (':' + payload['mode'] if payload.get('mode') else '')
            captured_inputs.append(dict(payload, response_schema=schema, prompt_key=prompt_key))
            captured_prompts[schema] = kwargs['system_prompt']
            captured_prompts[prompt_key] = kwargs['system_prompt']
        return generate(**kwargs)
    engine.model.llm.generate_structured = capture
    print('Generating patient and physician summaries only; saved dialogue is not rerun or modified.', flush=True)
    print('Input scope: ' + selection['scope'] + '; previous generated summaries excluded.', flush=True)
    generated_at = datetime.now(ZoneInfo('Asia/Shanghai'))
    trace = TRACE.set({'consultation_id': args.consultation_id, 'model_purpose': 'summary_generation'})
    started = perf_counter()
    try:
        content, patient_summary = engine.summary(replay_state)
    finally:
        TRACE.reset(trace)
    duration = perf_counter() - started
    physician_text = build_physician_summary_text(content, replay_state)
    summary = replay_state['interview_data']['current_summary']
    warnings = replay_state['interview_data'].get('summary_generation_warnings') or []
    mapping_audit = replay_state['interview_data'].get('summary_mapping_audit')
    primary_prompt = captured_prompts.get('SummaryEvidenceReview') or engine.model.summary_prompt
    timestamp = datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S_%f')
    flat = args.flat_output
    run_dir = args.output_dir if flat else args.output_dir / args.consultation_id / timestamp
    run_dir.mkdir(parents=True, exist_ok=flat)
    prefix = args.consultation_id + '_replay_' + timestamp + '_' if flat else ''
    def artifact(name):
        return run_dir / (prefix + name)
    database_updated = False
    new_summary_version = None
    if args.update_database:
        backup_path = artifact('database_state_before_update.json')
        backup_path.write_text(json.dumps(original, ensure_ascii=False, indent=2) + '\n')
        # Persist only new derived summary data. Never write the filtered input
        # copy over the original transcript, evidence, corrections or history.
        updated = deepcopy(original)
        for key in ('current_summary', 'summary_mapping_audit', 'summary_mapping_audit_history',
                    'summary_fact_review', 'summary_fact_review_history',
                    'summary_display_policy', 'summary_fallback_used', 'summary_generation_warnings',
                    'model_telemetry', 'review_required'):
            if key in replay_state['interview_data']:
                updated['interview_data'][key] = replay_state['interview_data'][key]
        updated['interview_data']['phase'] = 'confirmation'
        updated['latest_summary_version'] = (original.get('latest_summary_version') or 0) + 1
        new_summary_version = updated['latest_summary_version']
        updated['status'] = 'summary_pending_confirmation'
        preview = {
            'event_id': new_id(),
            'summary_id': updated['summary_id'],
            'summary_version': new_summary_version,
            'completion_reason': 'intake_complete',
            'generated_at': now(),
            'content': content,
            'confirmation_status': 'pending_confirmation',
            'patient_confirmation_text': summary_review_text(patient_summary),
            'patient_id': updated['context']['patient']['patient_id'],
            'status': 'summary_pending_confirmation',
        }
        store = Store(database)
        with store.transaction() as db:
            current = store.load(db, args.consultation_id)
            if current != original:
                raise RuntimeError('Consultation changed while the summary replay was running; database was not updated.')
            record_summary_revision(updated, preview, physician_text)
            store.notify_patient_preview(db, updated, preview)
            store.save(db, updated)
        database_updated = True
    output = {
        'consultation_id': args.consultation_id,
        'source_database': str(database),
        'source_state_sha256': source_hash,
        'input_selection': selection,
        'generated_at': generated_at.isoformat(),
        'duration_seconds': round(duration, 3),
        'summary_prompt_sha256': sha256(primary_prompt.encode()).hexdigest(),
        'interview_profile': args.interview_profile,
        'model': settings.llm_model,
        'model_settings': {key:getattr(settings,key,None) for key in (
            'llm_provider','llm_api_mode','llm_model','llm_enable_thinking','llm_reasoning_effort',
            'llm_max_output_tokens','llm_summary_max_output_tokens','llm_summary_timeout_seconds')},
        'database_updated': database_updated,
        'new_summary_version': new_summary_version,
        'patient_summary': patient_summary,
        'patient_confirmation_text': summary_review_text(patient_summary),
        'physician_summary_text': physician_text,
        'confirmation_status': 'pending_confirmation',
        'clinician_summary': summary,
        'api_summary_content': content,
        'summary_fallback_used': replay_state['interview_data'].get('summary_fallback_used', False),
        'summary_generation_warnings': warnings,
        'summary_mapping_audit': mapping_audit,
        'summary_display_policy': replay_state['interview_data'].get('summary_display_policy'),
        'summary_fact_review': replay_state['interview_data'].get('summary_fact_review'),
        'model_telemetry': replay_state['interview_data'].get('model_telemetry'),
        'stage_prompt_sha256': {key:sha256(text.encode()).hexdigest() for key,text in captured_prompts.items()},
        'provenance_diagnostics': provenance_diagnostics(mapping_audit),
    }
    old_call_count = len((original['interview_data'].get('model_telemetry') or {}).get('model_calls') or [])
    replay_calls = ((output.get('model_telemetry') or {}).get('model_calls') or [])[old_call_count:]
    replay_telemetry = StructuredOutputTelemetry()
    replay_telemetry.hydrate(args.consultation_id, {'model_calls': replay_calls})
    output['summary_replay_telemetry'] = replay_telemetry.snapshot(args.consultation_id)
    with sqlite3.connect(database.as_uri() + '?mode=ro', uri=True) as db:
        current = json.loads(db.execute('SELECT data FROM consultations WHERE id=?', (args.consultation_id,)).fetchone()[0])
    conversation_fields = ('messages', 'audit', 'measurements', 'submissions', 'corrections')
    output['conversation_unchanged'] = (all(current.get(key) == original.get(key) for key in conversation_fields)
        and all(current['interview_data'].get(key) == original['interview_data'].get(key) for key in ('transcript','evidence')))
    if not output['conversation_unchanged']:
        raise RuntimeError('The saved conversation changed while generating the replay; outputs were not finalized.')
    output_path = artifact('summary_replay.json')
    output_path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + '\n')
    artifact('patient_summary.md').write_text('# Patient summary\n\nRegenerated draft awaiting patient review.\n\n'
        + output['patient_confirmation_text'] + '\n', encoding='utf-8')
    artifact('physician_summary.md').write_text('# Physician summary\n\nRegenerated draft; not confirmed or delivered to the backend.\n\n'
        + physician_text + '\n', encoding='utf-8')
    artifact('summary_inputs.json').write_text(json.dumps(captured_inputs, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    artifact('summary_prompt.txt').write_text(primary_prompt, encoding='utf-8')
    artifact('summary_stage_prompts.json').write_text(json.dumps(captured_prompts,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    audit_path = artifact('summary_mapping_audit.md')
    audit_path.write_text(audit_markdown(mapping_audit))
    print('Summary replay completed.')
    print('Model: ' + settings.llm_model)
    print('Fallback used: ' + str(output['summary_fallback_used']))
    print('Database updated: ' + str(database_updated))
    if database_updated:
        print('Current summary version: ' + str(new_summary_version))
        print('Patient confirmation required: True')
    print('Result: ' + str(output_path.resolve()))
    print('Mapping audit: ' + str(audit_path.resolve()))
    print('Patient summary: ' + str(artifact('patient_summary.md').resolve()))
    print('Physician summary: ' + str(artifact('physician_summary.md').resolve()))
    print('\nPatient summary:\n' + patient_summary)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
