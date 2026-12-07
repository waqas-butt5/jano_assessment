"""Offline CLI exports both summaries without rerunning or changing dialogue."""
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import sys
from types import SimpleNamespace
import pytest

from core.app.engine import new_id
from core.app.storage import Store
from demo import regenerate_summary as cli


@pytest.mark.parametrize('update_database',[False,True])
@pytest.mark.parametrize('flat',[False,True])
def test_cli_exports_both_summaries_without_changing_dialogue(tmp_path,monkeypatch,update_database,flat):
    database=tmp_path/'state.sqlite3';cid=new_id();store=Store(database)
    original=dict(consultation_id=cid,status='completed',latest_summary_version=2,last_event_sequence=0,
        summary_id=new_id(),context=dict(patient=dict(patient_id=new_id())),safety={},messages=[dict(text='Original.')],
        summary_history=[dict(summary_version=1,generated_at='2026-12-01T10:02:00+00:00')],
        corrections=[dict(text='Later addition.')],measurements=[],submissions=[],audit=[],
        interview_data=dict(transcript=[dict(turn_id='P1',speaker='patient',text='Original.'),
                                       dict(turn_id='C1',speaker='patient',text='Later addition.')],
            evidence={'P1':[dict(kind='patient_message',source_id='p1',occurred_at='2026-12-01T10:01:00+00:00')],
                      'C1':[dict(kind='patient_correction',source_id='c1',occurred_at='2026-12-01T10:03:00+00:00')]},
            current_summary={'old':'Old generated summary.'}))
    with store.transaction() as db:store.save(db,original)
    before=database.read_bytes()
    class FakeEngine:
        def __init__(self,**kwargs):
            self.model=SimpleNamespace(summary_prompt='Shared summary prompt',
                llm=SimpleNamespace(generate_structured=lambda **kwargs:None))
        def summary(self,state):
            assert state['corrections']==[] and state['summary_history']==[]
            assert [t['turn_id'] for t in state['interview_data']['transcript']]==['P1']
            self.model.llm.generate_structured(system_prompt=self.model.summary_prompt,
                user_prompt=json.dumps({'mode':'summary_only','transcript':state['interview_data']['transcript']}),
                response_model=type('BaselineSummaryOutput',(),{}))
            state['interview_data']['current_summary']={'facts':[]}
            return dict(subjective={'chief_complaint':[dict(text='Original concern.',fact_ids=[])]},
                objective=[],facts=[],safety_handoff={},outstanding_questions=[]),'- You reported your original concern.\n- Weight: 52.0 kg.'
    monkeypatch.setattr(cli,'InterviewEngine',FakeEngine)
    monkeypatch.setattr(cli,'profile_path',lambda p:Path('fake.env'))
    monkeypatch.setattr(cli,'load_settings_from_env',lambda p:SimpleNamespace(llm_model='test-model'))
    argv=['regenerate_summary',cid,'--database',str(database),'--output-dir',str(tmp_path/'out')]
    if flat:
        (tmp_path/'out').mkdir()
        (tmp_path/'out'/'original_v2.md').write_text('Original saved summary.')
        argv.append('--flat-output')
    if update_database:argv.append('--update-database')
    monkeypatch.setattr(sys,'argv',argv)
    assert cli.main()==0
    output=next((tmp_path/'out').rglob('*summary_replay.json'));result=json.loads(output.read_text())
    prefix=output.name.removesuffix('summary_replay.json')
    if flat:
        assert output.parent==tmp_path/'out'
        assert (tmp_path/'out'/'original_v2.md').read_text()=='Original saved summary.'
    assert result['database_updated'] is update_database and result['conversation_unchanged'] is True
    assert result['input_selection']['scope']=='original_intake'
    assert (output.parent/(prefix+'patient_summary.md')).is_file()
    assert (output.parent/(prefix+'physician_summary.md')).is_file()
    assert (output.parent/(prefix+'summary_prompt.txt')).is_file()
    assert '- Weight: 52.0 kg.\n\nPlease check' in result['patient_confirmation_text']
    inputs=json.loads((output.parent/(prefix+'summary_inputs.json')).read_text())
    assert inputs[0]['transcript']==[original['interview_data']['transcript'][0]]
    with sqlite3.connect(database) as db:stored=json.loads(db.execute('SELECT data FROM consultations WHERE id=?',(cid,)).fetchone()[0])
    if not update_database:
        assert database.read_bytes()==before and stored==original
    else:
        assert stored['interview_data']['transcript']==original['interview_data']['transcript']
        assert stored['interview_data']['evidence']==original['interview_data']['evidence']
        assert stored['corrections']==original['corrections']
        assert stored['summary_history'][:1]==original['summary_history']
        assert stored['latest_summary_version']==3
