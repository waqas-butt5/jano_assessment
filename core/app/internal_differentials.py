"""Private, durable five-turn research jobs, never delivered in clinical packages."""
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor

from .engine import new_id
from .observability import TRACE
from .service import now


def enqueue_snapshot(db, state, engine):
    count = (state.get('interview_data') or {}).get('patient_turn_count', 0)
    if not count or count % 5:
        return
    resolver = getattr(engine, 'resolve_internal_engine', None)
    if resolver is not None:
        engine = resolver(state)
    if not hasattr(engine, 'internal_differential_input'):
        return
    cid = state['consultation_id']
    if db.execute('SELECT 1 FROM internal_differential_snapshots WHERE consultation_id=? AND patient_turn_count=?',
                  (cid, count)).fetchone():
        return
    prompt = engine.internal_differential_prompt
    payload = dict(consultation_id=cid, patient_turn_count=count, interview_profile=state.get('interview_profile'),
                   model=engine.settings.llm_model, provider_adapter=engine.settings.llm_provider,
                   prompt=prompt, prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest())
    try:
        payload['facts'] = engine.internal_differential_input(state)
        serialized = json.dumps(payload, ensure_ascii=False)
    except Exception as exc:
        # A private snapshot preparation failure must not roll back an answer.
        payload.pop('facts', None)
        db.execute('INSERT INTO internal_differential_snapshots '
                   '(id,consultation_id,patient_turn_count,created_at,input_json,result_json,status,error_type) '
                   "VALUES (?,?,?,?,?,?,'failed',?)",
                   (new_id(), cid, count, now(), json.dumps(payload, ensure_ascii=False),
                    json.dumps(dict(status='failed', visibility='internal_only', error_type=type(exc).__name__)),
                    type(exc).__name__))
        return
    db.execute('INSERT INTO internal_differential_snapshots '
               '(id, consultation_id, patient_turn_count, created_at, input_json) VALUES (?, ?, ?, ?, ?)',
               (new_id(), cid, count, now(), serialized))


def generate_pending_snapshots(service):
    """Recover abandoned jobs after restart, with at most three attempts per job."""
    if service.internal_differential_mode != 'every_5_turns':
        return
    if not (hasattr(service.engine, 'generate_internal_differential')
            or hasattr(service.engine, 'resolve_internal_engine')):
        return
    with service.store.transaction() as db:
        db.execute("UPDATE internal_differential_snapshots SET status='failed',error_type='WorkerLeaseExpired' "
                   "WHERE status='running' AND attempts>=3 AND claimed_at<?", (time.time() - 900,))
    with service.store.read() as db:
        ids = [r['id'] for r in db.execute(
            "SELECT id FROM internal_differential_snapshots WHERE attempts<3 AND "
            "((status='pending' AND next_attempt<=?) OR (status='running' AND claimed_at<?)) "
            'ORDER BY created_at,patient_turn_count LIMIT 2', (time.time(), time.time() - 900))]
    if ids:
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda job: generate_snapshot(service, job), ids))


def generate_snapshot(service, job_id):
    with service.store.transaction() as db:
        row = db.execute('SELECT * FROM internal_differential_snapshots WHERE id=?', (job_id,)).fetchone()
        if (not row or row['attempts'] >= 3 or row['status'] in ('completed', 'failed')
                or (row['status'] == 'running' and row['claimed_at'] > time.time() - 900)
                or (row['status'] == 'pending' and row['next_attempt'] > time.time())):
            return
        claimed_at = time.time()
        db.execute("UPDATE internal_differential_snapshots SET status='running',attempts=attempts+1,claimed_at=? WHERE id=?",
                   (claimed_at, job_id))
    saved = json.loads(row['input_json'])
    started = time.perf_counter()
    calls = []
    try:
        engine = service.engine
        resolver = getattr(engine, 'resolve_internal_engine', None)
        if resolver is not None:
            engine = resolver(dict(consultation_id=saved['consultation_id'],
                                   interview_profile=saved.get('interview_profile')))
        # Never relabel an old queued job using a different model or prompt.
        if (saved['model'] != engine.settings.llm_model
                or saved['provider_adapter'] != engine.settings.llm_provider
                or saved['prompt'] != engine.internal_differential_prompt):
            raise ValueError('Internal snapshot configuration changed.')
        with service.activities.operation(row['consultation_id'], 'internal_differential'):
            trace_token = TRACE.set(dict(TRACE.get() or {}, model_purpose='internal_research', snapshot_id=job_id))
            try:
                result = engine.generate_internal_differential(saved['facts'])
            finally:
                calls = [c for c in engine.model_telemetry.snapshot(row['consultation_id'], include_research=True)['model_calls']
                         if c.get('purpose') == 'internal_research' and c.get('snapshot_id') == job_id]
                TRACE.reset(trace_token)
    except Exception as exc:
        result = dict(status='failed', visibility='internal_only', not_for_clinical_use=True,
                      error_type=type(exc).__name__, model=saved['model'])
        failed = True
    else:
        failed = False
    result.update(patient_turn_count=row['patient_turn_count'], generated_at=now(),
                  latency_ms=round((time.perf_counter() - started) * 1000, 1),
                  prompt_sha256=saved['prompt_sha256'], model_calls=calls)
    status = ('failed' if row['attempts'] + 1 >= 3 else 'pending') if failed else 'completed'
    with service.store.transaction() as db:
        # Never update consultation JSON: concurrent patient requests and summary
        # generation must not receive STATE_CONFLICT because of a research job.
        db.execute("UPDATE internal_differential_snapshots SET status=?,result_json=?,completed_at=?,error_type=?,next_attempt=? WHERE id=? AND status='running' AND claimed_at=?",
                   (status, json.dumps(result, ensure_ascii=False), now(), result.get('error_type'),
                    time.time() + 30 if failed else 0, job_id, claimed_at))
