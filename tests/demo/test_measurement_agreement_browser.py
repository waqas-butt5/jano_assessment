"""Actual response-handling/render functions show a form after agreement."""
from pathlib import Path
import shutil
import subprocess

import pytest


def test_measurement_task_response_shows_inputs_once_and_preserves_typed_values():
    node = shutil.which('node')
    if not node:
        pytest.skip('Node is optional for browser-script regression tests.')
    script = Path(__file__).resolve().parents[2] / 'demo' / 'web' / 'app.js'
    program = r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const code=fs.readFileSync(process.argv[1],'utf8');
const select=name=>{
 const found=code.match(new RegExp('(?:async )?function '+name+'\\([^]*?\\n}'));
 assert(found,'Missing browser function '+name);
 return found[0];
};
function element(){return {value:'',hidden:true,dataset:{},children:[],textContent:'',
 append(...nodes){this.children.push(...nodes);},
 replaceChildren(...nodes){this.children=nodes;}};}
const controls={};
const get=id=>controls[id]||(controls[id]=element());
const state={id:'test-consultation',pending:null,revision:0,displayedPatientMessageIds:[],messages:[],history:{}};
const context=vm.createContext({state,$:get,document:{createElement:element},busy:false,renderedMessages:-1,
 initialMeasurementMetrics:[],
 metricNames:{bp_systolic:'Systolic BP',bp_diastolic:'Diastolic BP'},
 units:{bp_systolic:'mmHg',bp_diastolic:'mmHg'},
 addMessage:(role,text)=>state.messages.push({role,text}),save(){}});
vm.runInContext(select('handleResult')+'\n'+select('renderMeasurements')+'\n'+select('render'),context);
(async()=>{
 const task={action:'request_measurement',status:'waiting_measurement',
  mearsument_request_id:'task-one',metrics:['bp_systolic','bp_diastolic'],
  reason:'Please ask the onsite staff to measure your blood pressure.',repeat_of_request_id:null};
 context.task=task;
 await vm.runInContext("handleResult('start',task)",context);
 vm.runInContext('render()',context);
 assert.equal(get('answer').disabled,false);
 assert.equal(get('send').disabled,false);
 assert.equal(get('submit-measurement').disabled,false);
 assert.equal(get('measurement-panel').hidden,false);
 assert.equal(get('measurement-fields').children.length,2);
 const inputs=get('measurement-fields').children.map(group=>group.children[1]);
 assert.equal(inputs[0].id,'metric-bp_systolic');
 assert.equal(inputs[1].id,'metric-bp_diastolic');
 assert.equal(state.messages.filter(m=>m.role==='ai').length,1);
 inputs[0].value='120';
 context.followup={...task,reason:'Your message is recorded. Staff can help here.'};
 await vm.runInContext("handleResult('answer',followup,{message_id:'agreement',text:'okay'})",context);
 vm.runInContext('render()',context);
 assert.equal(get('measurement-fields').children[0].children[1].value,'120');
 assert.equal(get('measurement-panel').hidden,false);
 assert.equal(get('send').disabled,false);
})();
"""
    result = subprocess.run([node, '-e', program, str(script)], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr


def test_mixed_task_has_repeat_ids_only_for_repeated_metrics_and_one_form():
    node = shutil.which('node')
    if not node:
        pytest.skip('Node is optional for browser-script regression tests.')
    script = Path(__file__).resolve().parents[2] / 'demo' / 'web' / 'app.js'
    program = r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const code=fs.readFileSync(process.argv[1],'utf8');
const select=name=>code.match(new RegExp('function '+name+'\\([^]*?\\n}'))[0];
function element(){return {value:'',hidden:true,dataset:{},children:[],textContent:'',
 append(...nodes){this.children.push(...nodes);},replaceChildren(...nodes){this.children=nodes;}};}
const controls={},get=id=>controls[id]||(controls[id]=element());
const task={mearsument_request_id:'mixed-task',repeat_of_request_id:'initial',
 metrics:['bp_systolic','bp_diastolic','height_cm'],reason:'Repeat BP and take the missing height.',
 repeat_measurement_ids:{bp_systolic:'old-systolic',bp_diastolic:'old-diastolic'}};
let serial=0;
const context=vm.createContext({$:get,state:{pending:task,history:{}},
 document:{createElement:element},newUUID:()=>String(++serial),
 metricNames:{bp_systolic:'Systolic BP',bp_diastolic:'Diastolic BP',height_cm:'Height'},
 units:{bp_systolic:'mmHg',bp_diastolic:'mmHg',height_cm:'cm'}});
vm.runInContext(select('renderMeasurements')+'\n'+select('buildMeasurementSubmission'),context);
vm.runInContext('renderMeasurements()',context);
assert.equal(get('measurement-panel').hidden,false);
const groups=get('measurement-fields').children;
assert.equal(groups.length,3);
assert.equal(groups[0].children.length,4);
assert.equal(groups[1].children.length,4);
assert.equal(groups[2].children.length,2); // No old-reading field for first-time height.
for (const group of groups) for (const input of group.children) if(input.id) controls[input.id]=input;
assert.equal(get('previous-bp_systolic').value,'old-systolic');
assert.equal(get('previous-bp_diastolic').value,'old-diastolic');
assert.equal(get('previous-bp_systolic').readOnly,true);
get('metric-bp_systolic').value='120';get('metric-bp_diastolic').value='80';
get('metric-height_cm').value='160';get('source').value='manual';
context.task=task;
let payload=vm.runInContext('buildMeasurementSubmission(task)',context);
assert.equal(payload.outcome,'completed');
assert.equal(payload.measurements[0].repeat_of_measurement_id,'old-systolic');
assert.equal(payload.measurements[1].repeat_of_measurement_id,'old-diastolic');
assert.equal(payload.measurements[2].repeat_of_measurement_id,null);
get('metric-height_cm').value='';
payload=vm.runInContext('buildMeasurementSubmission(task)',context);
assert.equal(payload.outcome,'not_completed');
assert.equal(payload.measurements.length,2);
get('metric-bp_systolic').value='';get('metric-bp_diastolic').value='';
get('metric-height_cm').value='160';
payload=vm.runInContext('buildMeasurementSubmission(task)',context);
assert.equal(payload.measurements.length,1);
assert.equal(payload.measurements[0].repeat_of_measurement_id,null);
get('metric-bp_systolic').value='120';get('previous-bp_systolic').value='';
assert.throws(()=>vm.runInContext('buildMeasurementSubmission(task)',context),/previous reading ID/);
"""
    result = subprocess.run([node, '-e', program, str(script)], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr


def test_blank_readings_are_omitted_and_partial_results_use_existing_api_status():
    node = shutil.which('node')
    if not node:
        pytest.skip('Node is optional for browser-script regression tests.')
    script = Path(__file__).resolve().parents[2] / 'demo' / 'web' / 'app.js'
    program = r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const code=fs.readFileSync(process.argv[1],'utf8');
const found=code.match(/function buildMeasurementSubmission\([^]*?\n}/);
assert(found,'Missing measurement payload builder');
const controls={};
const get=id=>controls[id]||(controls[id]={value:''});
let serial=0;
const context=vm.createContext({$:get,newUUID:()=>String(++serial),
 metricNames:{height_cm:'Height',weight_kg:'Weight'},
 units:{height_cm:'cm',weight_kg:'kg',spirometry:'text'}});
vm.runInContext(found[0],context);
const task={mearsument_request_id:'task-one',metrics:['height_cm','weight_kg'],repeat_of_request_id:null};
context.task=task;
get('source').value='manual';
get('outcome').value='completed';
get('metric-height_cm').value='160';
get('metric-weight_kg').value='  ';
let payload=vm.runInContext('buildMeasurementSubmission(task)',context);
assert.equal(payload.outcome,'not_completed');
assert.equal(payload.measurements.length,1);
assert.equal(payload.measurements[0].metric,'height_cm');
assert.equal(payload.measurements[0].value,160);
assert(payload.failure_reason.includes('Weight'));
assert(!payload.failure_reason.includes('refus'));
assert(!payload.measurements.some(item=>item.value===0));
get('metric-height_cm').value='';
payload=vm.runInContext('buildMeasurementSubmission(task)',context);
assert.equal(payload.outcome,'not_completed');
assert.equal(payload.measurements.length,0);
assert(payload.failure_reason.includes('Height')&&payload.failure_reason.includes('Weight'));
get('metric-height_cm').value='160';
get('metric-weight_kg').value='60';
payload=vm.runInContext('buildMeasurementSubmission(task)',context);
assert.equal(payload.outcome,'completed');
assert.equal(payload.failure_reason,null);
assert.equal(payload.measurements.length,2);
get('metric-height_cm').value='not-a-number';
assert.throws(()=>vm.runInContext('buildMeasurementSubmission(task)',context),/finite/);
get('metric-height_cm').value='';
get('metric-weight_kg').value='60';
task.repeat_of_request_id='previous-task';
assert.throws(()=>vm.runInContext('buildMeasurementSubmission(task)',context),/previous reading ID/);
get('previous-weight_kg').value='old-weight-reading';
payload=vm.runInContext('buildMeasurementSubmission(task)',context);
assert.equal(payload.measurements[0].repeat_of_measurement_id,'old-weight-reading');
assert.equal(payload.measurements.length,1);
get('outcome').value='declined';
assert.throws(()=>vm.runInContext('buildMeasurementSubmission(task)',context),/reason/);
get('failure-reason').value='Patient explicitly declined the remaining measurement.';
payload=vm.runInContext('buildMeasurementSubmission(task)',context);
assert.equal(payload.outcome,'declined');
assert.equal(payload.failure_reason,get('failure-reason').value);
"""
    result = subprocess.run([node, '-e', program, str(script)], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr
