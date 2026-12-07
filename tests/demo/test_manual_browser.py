"""Exercise actual browser script initialization and manual send with a fake DOM."""
from pathlib import Path
import shutil
import subprocess

import pytest


def test_manual_page_boots_and_sends_without_any_simulation_elements_or_requests():
    node = shutil.which('node')
    if not node:
        pytest.skip('Node is optional; required only for this browser-script smoke test.')
    root = Path(__file__).resolve().parents[2] / 'demo' / 'web'
    program = r'''
const fs=require('fs'), vm=require('vm'), assert=require('assert');
const html=fs.readFileSync(process.argv[1]+'/index.html','utf8');
function element(){return {value:'',checked:false,hidden:false,dataset:{},children:[],events:{},
 addEventListener(name,fn){this.events[name]=fn;}, append(...items){this.children.push(...items);for(const item of items)if(item.selected)this.value=item.value;},
 replaceChildren(...items){this.children=items;},textContent:'',scrollHeight:0};}
const controls=Object.fromEntries([...html.matchAll(/ id="([^"]+)"/g)].map(m=>[m[1],element()]));
controls.age.value='42';controls.sex.value='F';controls['register-context'].checked=true;
controls['pregnancy-status'].value='prefer_not_to_say';
let release, sentBody, registeredBody, requests=[];
const response=data=>({ok:true,status:200,json:async()=>data});
async function fetch(path,options={}){
 requests.push(path);
 assert(!path.includes('/simulations')&&!path.includes('/cases'));
 if(path==='/testing/config')return response({authentication_required:false});
 if(path==='/testing/api/interview-profiles')return response([{id:'current',model:'fake',default:true}]);
 if(path==='/health')return response({engine:'fake'});
 if(path.endsWith('/interview-profile'))return response({});
 if(path==='/testing/api/consultations'){registeredBody=JSON.parse(options.body);return response({});}
 if(path==='/v1/consultations')return response({status:'interviewing',action:'ask_question',question_id:'q1',question:'What health problem do you have today?'});
 if(path.endsWith('/transcript'))return response({status:'interviewing',current_question_id:'q1',messages:[{role:'event',text:'Age: 42',turn_id:'pre-intake-context'}]});
 if(path.endsWith('/messages')){sentBody=JSON.parse(options.body);return new Promise(resolve=>{release=()=>resolve(response({status:'interviewing',action:'ask_question',question_id:'q2',question:'When did it start?'}));});}
 if(path.endsWith('/summary-confirmations')){
  const feedback=JSON.parse(options.body);
  assert(feedback.message_id&&feedback.summary_id&&feedback.summary_version&&feedback.occurred_at);
  assert.equal(feedback.text,"Yes, that's correct.");
  assert(!('decision' in feedback)&&!('confirmation_id' in feedback)&&!('confirmed_at' in feedback));
  return response({status:'completed',decision:'confirm',action:'close_conversation',message:'Thank you. Please wait for the clinician to join.'});
 }
 if(path.endsWith('/physician_summary'))return response({physician_summary_text:'Reported cough since yesterday.'});
 throw new Error('Unexpected request: '+path);
}
const memory={};const context=vm.createContext({console,fetch,URLSearchParams,crypto:require('crypto').webcrypto,
 document:{getElementById(id){assert(controls[id],'Missing manual-page element: '+id);return controls[id];},createElement:element},
 window:{location:{search:''}},sessionStorage:{getItem(k){return memory[k]||null;},setItem(k,v){memory[k]=v;},removeItem(k){delete memory[k];}},
 setInterval(){},setTimeout(){},clearTimeout(){}});
vm.runInContext(fs.readFileSync(process.argv[1]+'/app.js','utf8'),context);
(async()=>{
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(controls['manual-interview-profile'].value,'current');
 assert.equal(controls['pregnancy-status-field'].hidden,false);
 controls['pregnancy-status'].value='pregnant';
 controls['initial-temperature_c'].value='36.7';
 await controls.start.events.click();
 assert.equal(registeredBody.pregnancy_status,'pregnant');
 assert.equal(registeredBody.initial_measurements.outcome,'not_completed');
 assert.equal(registeredBody.initial_measurements.measurements.length,1);
 assert.equal(registeredBody.initial_measurements.measurements[0].metric,'temperature_c');
 assert.equal(registeredBody.initial_measurements.measurements[0].value,36.7);
 assert(requests.indexOf('/testing/api/consultations')<requests.indexOf('/v1/consultations'));
 controls.answer.value='I have a cough.';
 const pending=controls['answer-form'].events.submit({preventDefault(){}});
 assert(vm.runInContext("state.messages.some(m=>m.role==='patient'&&m.text==='I have a cough.')",context));
 assert.equal(sentBody.reply_to_question_id,'q1');
 assert.equal(sentBody.text,'I have a cough.');
 release();await new Promise(resolve=>setImmediate(resolve));
 assert.equal(vm.runInContext('state.questionId',context),'q2');
 assert.equal(vm.runInContext("state.messages.filter(m=>m.role==='patient'&&m.text==='I have a cough.').length",context),1);
 vm.runInContext("state.status='summary_pending_confirmation';state.summary={summary_id:'s1',summary_version:1};",context);
 await controls.confirm.events.click();
 assert.equal(vm.runInContext('state.status',context),'completed');
 assert.equal(vm.runInContext('state.physicianSummary',context),'Reported cough since yesterday.');
 assert(vm.runInContext("state.messages.some(m=>m.role==='ai'&&m.text==='Thank you. Please wait for the clinician to join.')",context));
 controls.sex.value='M';controls.sex.events.change();
 assert.equal(controls['pregnancy-status-field'].hidden,true);
 await controls.start.events.click();
 assert.equal(registeredBody.pregnancy_status,'not_applicable');
 controls.sex.value='F';controls.sex.events.change();
 assert.equal(controls['pregnancy-status-field'].hidden,false);
 assert.equal(controls['pregnancy-status'].value,'prefer_not_to_say');
 controls['register-context'].checked=false;
 controls['register-context'].events.change();
 assert.equal(controls['initial-temperature_c'].disabled,true);
 registeredBody=null;
 await controls.start.events.click();
 assert.equal(registeredBody,null);
 assert(!html.includes('simulate-patient'));assert(!html.includes('pause-simulation'));
})().catch(error=>{console.error(error);process.exitCode=1;});
'''
    result = subprocess.run([node, '-e', program, str(root)], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr
