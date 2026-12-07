"""Initial manual readings travel through the mock backend before intake."""
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from core.app.contract import validate
from core.app.engine import new_id
from tests.support.lab import lab
from test_api import post, reading
from test_interview_engine import engine


def test_actual_browser_builder_produces_valid_empty_partial_and_complete_packages():
    node = shutil.which('node')
    if not node:
        pytest.skip('Node is optional for browser-script regression tests.')
    script = Path(__file__).resolve().parents[2] / 'demo' / 'web' / 'app.js'
    program = r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const code=fs.readFileSync(process.argv[1],'utf8');
const found=code.match(/function buildInitialMeasurements\([^]*?\n}/);
assert(found);
const controls={};
const get=id=>controls[id]||(controls[id]={value:''});
let serial=0;
const context=vm.createContext({$:get,newUUID:()=>'00000000-0000-4000-8000-'+String(++serial).padStart(12,'0')});
const constants=['initialMeasurementMetrics','units','metricNames'].map(name=>{
 const line=code.split('\n').find(line=>line.startsWith('const '+name+' = '));
 assert(line,'Missing '+name);return line;
}).join('\n');
vm.runInContext(constants+'\n'+found[0],context);
const build=()=>vm.runInContext('buildInitialMeasurements()',context);
const empty=build();
assert.equal(empty.outcome,'not_completed');assert.equal(empty.measurements.length,0);
get('initial-temperature_c').value='36.7';
const partial=build();
assert.equal(partial.measurements.length,1);
assert.equal(partial.measurements[0].source,'manual');
const values={bp_systolic:120,bp_diastolic:80,spo2:98,heart_rate:75,temperature_c:36.7,height_cm:160,weight_kg:60};
for(const [metric,value] of Object.entries(values))get('initial-'+metric).value=String(value);
const full=build();
assert.equal(full.outcome,'completed');assert.equal(full.failure_reason,null);
assert.equal(full.measurements.length,7);
assert.equal(new Set(full.measurements.map(m=>m.measurement_id)).size,7);
assert(full.measurements.every(m=>m.repeat_of_measurement_id===null&&m.device_id===null));
get('initial-height_cm').value='0';
assert.equal(build().measurements.find(m=>m.metric==='height_cm').value,0);
get('initial-height_cm').value='invalid';
assert.throws(build,/finite numbers/);
process.stdout.write(JSON.stringify({empty,partial,full}));
"""
    result = subprocess.run([node, '-e', program, str(script)], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr
    for payload in json.loads(result.stdout).values():
        validate('InitialMeasurements', payload)


NORMAL_READINGS = [('bp_systolic',120,'mmHg'),('bp_diastolic',80,'mmHg'),
                   ('spo2',98,'%'),('heart_rate',75,'beats/min'),
                   ('temperature_c',36.7,'°C'),('height_cm',160,'cm'),('weight_kg',60,'kg')]


@pytest.mark.parametrize('mode', ['complete', 'partial', 'empty', 'repeat'])
def test_initial_readings_register_then_reach_intake_with_real_source_ids(lab, mode):
    client, backend, service = lab
    service.engine, llm = engine([])
    cid = new_id()
    values = list(NORMAL_READINGS) if mode in ('complete','repeat') else NORMAL_READINGS[4:5] if mode=='partial' else []
    if mode == 'repeat':
        values[:2] = [('bp_systolic',145,'mmHg'),('bp_diastolic',95,'mmHg')]
    measurements = [reading(*value) for value in values]
    initial = dict(collection_id=new_id(), outcome='completed' if len(values)==7 else 'not_completed',
                   failure_reason=None if len(values)==7 else 'No initial readings provided for remaining metrics.',
                   measurements=measurements)
    registered = post(client,'/testing/api/consultations',dict(
        consultation_id=cid, age=42, sex='M',
        initial_measurements=initial))
    assert registered.status_code == 200, registered.text
    context = backend.get('/ai/consultations/'+cid+'/context').json()
    assert context['initial_measurements'] == initial
    response = post(client,'/v1/consultations',dict(consultation_id=cid))
    assert response.status_code == 201, response.text
    result = response.json()
    if mode == 'complete':
        assert result['action'] == 'ask_question'
        assert 'Your measurements have been recorded.' in result['question']
    elif mode == 'repeat':
        assert result['action'] == 'request_measurement'
        assert result['repeat_of_request_id'] == initial['collection_id']
        assert set(result['metrics']) == {'bp_systolic','bp_diastolic'}
    else:
        assert result['action'] == 'request_measurement'
        assert "I don't have readings for your" in result['reason']
    with service.store.read() as db:
        saved = service.store.load(db,cid)
    assert saved['context']['initial_measurements'] == initial
    assert {r['measurement_id'] for r in saved['measurements']} == {r['measurement_id'] for r in measurements}
    assert {r['metric']:r['value'] for r in saved['measurements']} == {metric:value for metric,value,_ in values}
    assert saved['interview_data']['patient_turn_count'] == 0
    assert not llm.calls
