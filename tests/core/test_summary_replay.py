"""Summary replay selects primary input without mutating saved dialogue."""
from copy import deepcopy

from core.app.summary_replay import prepare_replay_state


def saved():
    ref=lambda kind,source,time: dict(kind=kind,source_id=source,occurred_at=time)
    return dict(summary_history=[dict(summary_version=1,generated_at='2026-12-01T10:02:00+00:00')],
        corrections=[dict(corrections_context='Later addition.')],
        measurements=[dict(measurement_id='m1',measured_at='2026-12-01T10:00:00+00:00'),
                      dict(measurement_id='m2',measured_at='2026-12-01T10:03:00+00:00')],
        submissions=[dict(mearsument_request_id='task1',measurements=[dict(measurement_id='m1')]),
                     dict(mearsument_request_id='task2',measurements=[dict(measurement_id='m2')])],
        audit=[dict(answered_at='2026-12-01T10:01:00+00:00'),dict(answered_at='2026-12-01T10:03:00+00:00')],
        interview_data=dict(current_summary={'old':'Do not reuse.'},summary_mapping_audit={'old':'audit'},
            transcript=[dict(turn_id='M1',speaker='device'),dict(turn_id='P1',speaker='patient',text='Original.'),
                        dict(turn_id='A2',speaker='assistant',text='Clarify the summary?'),
                        dict(turn_id='C1',speaker='patient',text='Later addition.'),dict(turn_id='M2',speaker='device')],
            evidence={'M1':[ref('device_measurement','m1','2026-12-01T10:00:00+00:00')],
                      'P1':[ref('patient_message','p1','2026-12-01T10:01:00+00:00')],
                      'C1':[ref('patient_correction','c1','2026-12-01T10:03:00+00:00')],
                      'M2':[ref('device_measurement','m2','2026-12-01T10:03:00+00:00')]}))


def test_default_replay_excludes_old_summary_and_post_summary_feedback_without_touching_source():
    original=saved();before=deepcopy(original)
    state,details=prepare_replay_state(original)
    assert original==before
    assert details['scope']=='original_intake'
    assert details['included_turn_ids']==['M1','P1']
    assert 'current_summary' not in state['interview_data']
    assert not state['summary_history'] and not state['corrections']
    assert set(state['interview_data']['evidence'])=={'M1','P1'}
    assert len(state['measurements'])==len(state['submissions'])==len(state['audit'])==1


def test_later_corrections_require_explicit_opt_in_and_still_do_not_reuse_old_summary():
    original=saved();state,details=prepare_replay_state(original,include_summary_corrections=True)
    assert details['scope']=='full_conversation'
    assert state['interview_data']['transcript']==original['interview_data']['transcript']
    assert state['corrections']==original['corrections']
    assert 'current_summary' not in state['interview_data']
    assert state['summary_history']==[]


def test_replay_without_existing_summary_uses_current_original_intake():
    original=saved();original['summary_history']=[]
    original['interview_data']['transcript']=original['interview_data']['transcript'][:2]
    state,details=prepare_replay_state(original)
    assert details['original_intake_cutoff'] is None
    assert len(state['interview_data']['transcript'])==2
