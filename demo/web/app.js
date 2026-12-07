'use strict';

// 功能：按控件编号取得页面元素，供下方显式事件处理流程复用。
const $ = (id) => document.getElementById(id);
const openingMessage = 'Please tell me what health problem you have today.';
const confirmationMessage = "Yes, that's correct.";
const initialMeasurementMetrics = ['bp_systolic','bp_diastolic','spo2','heart_rate','temperature_c','height_cm','weight_kg'];
const units = {bp_systolic:'mmHg',bp_diastolic:'mmHg',heart_rate:'beats/min',temperature_c:'°C',spo2:'%',height_cm:'cm',weight_kg:'kg',stethoscope_finding:'text',stethoscope_capture_status:'text',spirometry:'text',otoscope_capture_status:'text',otoscope_finding:'text'};
const metricNames = {bp_systolic:'Systolic blood pressure',bp_diastolic:'Diastolic blood pressure',heart_rate:'Heart rate',temperature_c:'Temperature',spo2:'Oxygen saturation',height_cm:'Height',weight_kg:'Weight',stethoscope_finding:'Stethoscope finding',stethoscope_capture_status:'Stethoscope recording status',spirometry:'Spirometry report',otoscope_capture_status:'Otoscope capture status',otoscope_finding:'Recorded otoscopy finding'};

// 功能：统一弯引号、直引号及空白，用语义文本识别唯一开场白。
function normalizedMessage(text) {
  return String(text || '').replaceAll('’',"'").replace(/\s+/g,' ').trim();
}

function isOpeningMessage(role, text) {
  return role === 'ai' && normalizedMessage(text).endsWith(normalizedMessage(openingMessage));
}

// 功能：所有消息入口共用唯一性检查，开场白无论来源如何都只能加入一次。
function appendVisibleMessage(role, text, sourceId = null) {
  if (isOpeningMessage(role,text) && state.messages.some(item => isOpeningMessage(item.role,item.text))) return false;
  state.messages.push({role,text,...(sourceId ? {sourceId} : {})});
  return true;
}
// 功能：生成第四版 UUID，兼容通过局域网 HTTP 访问时没有 randomUUID 的浏览器。
function newUUID() {
  if (typeof crypto.randomUUID === 'function') return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  const hex = Array.from(bytes, value => value.toString(16).padStart(2, '0')).join('');
  return `${hex.slice(0,8)}-${hex.slice(8,12)}-${hex.slice(12,16)}-${hex.slice(16,20)}-${hex.slice(20)}`;
}

// 功能：为新标签页或新问诊创建独立的初始界面状态。
const freshState = () => ({id:null,status:null,questionId:null,pending:null,summary:null,physicianSummary:null,version:null,sequence:0,messages:[],history:{},seen:[],displayedPatientMessageIds:[],revision:0});
let state = freshState();
try {
  const saved = JSON.parse(sessionStorage.getItem('jano-test-session') || '{}');
  for (const key of Object.keys(state)) if (Object.hasOwn(saved,key)) state[key] = saved[key];
} catch (_) { /* Ignore an invalid local snapshot. */ }

// 功能：迁移旧页面缓存，确保历史版本保存的重复开场白只显示一次。
let openingSeen = false;
state.messages = (state.messages || []).filter(message => {
  if (!isOpeningMessage(message.role,message.text)) return true;
  if (openingSeen) return false;
  openingSeen = true;
  return true;
});
let authenticationRequired = true;
let busy = false;
let polling = false;
let lastFailed = null;
let renderedMessages = -1;
// 功能：把当前标签页的测试状态保存到会话存储，不保存认证令牌。
function save() {
  sessionStorage.setItem('jano-test-session', JSON.stringify(state));
}

// 功能：追加可见对话消息，区分助手、患者与业务事件。
function addMessage(role, text) {
  appendVisibleMessage(role,text);
}

// 功能：显示英文错误提示，并根据是否可重试决定是否提供重试按钮。
function showError(text) {
  $('error-text').textContent = text;
  $('error').hidden = false;
  $('retry').hidden = !lastFailed;
}

// 功能：发送正式接口请求，保留失败请求的业务编号以便安全重试。
async function api(method, path, body, kind, existingRequest = null, quiet = false) {
  const request = existingRequest || {method,path,body,kind,headers:method === 'POST' ? {'X-Request-ID':newUUID(),'Idempotency-Key':newUUID()} : {}};
  if (!quiet) {
    $('request-json').textContent = JSON.stringify({method,path,headers:request.headers,body},null,2);
    $('response-json').textContent = 'Waiting for response…';
  }
  try {
    const response = await fetch(path, {method,cache:'no-store',headers:{...request.headers,...(authenticationRequired ? {Authorization:'Bearer '+$('token').value} : {}),...(body ? {'Content-Type':'application/json'} : {})},body:body ? JSON.stringify(body) : undefined});
    const data = await response.json();
    if (!quiet) $('response-json').textContent = JSON.stringify({status:response.status,body:data},null,2);
    if (!response.ok) {
      const error = new Error(data.error?.message || data.detail || 'The request failed.');
      error.retryable = response.status === 429 || response.status === 503;
      throw error;
    }
    if (!quiet) lastFailed = null;
    return data;
  } catch (error) {
    if (!quiet && method === 'POST' && (error.retryable || error instanceof TypeError)) lastFailed = request;
    throw error;
  }
}

// 功能：防止界面重复提交，统一管理等待状态、异常提示和本地快照。
async function operate(operation) {
  if (busy) return;
  busy = true;
  $('error').hidden = true;
  lastFailed = null;
  render();
  try { await operation(); } catch (error) { showError(error.message); }
  finally { busy = false; save(); render(); }
}

// 功能：把接口返回动作转换为对话、测量、总结或停止状态。
async function handleResult(kind, data, body) {
  const previousPending = state.pending;
  state.revision += 1;
  if (kind === 'answer' || kind === 'summary-reply') {
    const alreadyDisplayed = state.displayedPatientMessageIds.includes(body.message_id);
    if (!alreadyDisplayed) addMessage('patient',body.text);
    state.displayedPatientMessageIds = state.displayedPatientMessageIds.filter(
      messageId => messageId !== body.message_id
    );
    $('answer').value = '';
  }
  if (kind === 'measurement') {
    state.history[body.mearsument_request_id] = Object.fromEntries(body.measurements.map(item => [item.metric,item.measurement_id]));
    addMessage('event','Measurement submitted · '+body.outcome.replaceAll('_',' '));
  }
  if (kind === 'confirmation') {
    addMessage('patient',body.text);
    if (data.decision === 'request_changes') state.summary = null;
    $('corrections').value = '';
  }
  state.status = data.status;
  if (!['completed','escalated'].includes(data.status)) state.physicianSummary = null;
  if (data.status === 'completed' && data.decision === 'confirm') {
    try {
      const summary = await api('GET',`/v1/consultations/${state.id}/physician_summary`,null,'physician-summary');
      state.physicianSummary = summary.physician_summary_text;
    } catch (_) {
      addMessage('event','The summary is confirmed, but the physician summary could not be loaded.');
    }
  }
  if (data.action === 'ask_question') {
    state.questionId = data.question_id;
    state.pending = null;
    addMessage('ai',data.question);
  } else if (data.action === 'request_measurement') {
    state.questionId = null;
    state.pending = data;
    const sameTask = previousPending && previousPending.mearsument_request_id === data.mearsument_request_id;
    if (data.reason && (!sameTask || kind === 'answer')) {
      addMessage('ai',data.reason);
    }
  } else if (data.action === 'generate_summary') {
    state.questionId = null;
    state.pending = null;
    if (data.message) addMessage('event',data.message);
    if (data.status === 'summary_revising') state.summary = null;
  } else if (data.action === 'clarify_summary') {
    if (data.message) addMessage('ai',data.message);
  } else if (data.action === 'enter_alert') {
    state.questionId = null;
    state.pending = null;
    $('alert').textContent = data.message+' · Alert ID: '+data.alert_id;
    $('alert').hidden = false;
    addMessage('event','Intake escalated. Review the independent alert notification.');
  } else if (data.action === 'close_conversation') {
    state.questionId = null;
    if (data.status !== 'paused') state.pending = null;
    if (data.reason_code === 'SAFETY_SCREEN_UNAVAILABLE') addMessage('event',data.message);
    else if (data.message) addMessage('ai',data.message);
    if (data.status === 'cancelled') addMessage('event','Intake has been stopped.');
  }
  save();
}

// 功能：使用当前问诊编号发起创建请求，再展示返回的首个问题。
async function beginConsultation() {
  addMessage('event','Please wait while I check your initial measurements.');
  render();
  const result = await api('POST','/v1/consultations',{consultation_id:state.id},'start');
  await handleResult('start',result);
  const transcript = await api('GET',`/testing/api/consultations/${state.id}/transcript`,null,'transcript',null,true);
  const context = transcript.messages.find(message => message.turn_id === 'pre-intake-context');
  if (context) {
    state.messages = state.messages.filter(message => message.sourceId !== context.turn_id);
    state.messages.unshift({role:'event',text:context.text,sourceId:context.turn_id});
    // Keep the actual checking notice before the returned question/action.
    const checking = state.messages.findIndex(message => message.text === 'Please wait while I check your initial measurements.');
    if (checking > 1) state.messages.splice(1,0,state.messages.splice(checking,1)[0]);
    renderedMessages = -1;
  }
}

// 功能：模拟后台问诊前获取读数，只记录手动填写的原值，不制造默认值。
function buildInitialMeasurements() {
  const measurements = [];
  const missing = [];
  const measuredAt = new Date().toISOString();
  for (const metric of initialMeasurementMetrics) {
    const raw = $('initial-'+metric).value.trim();
    if (!raw) {
      missing.push(metric);
      continue;
    }
    const value = Number(raw);
    if (!Number.isFinite(value)) throw new Error('Initial measurement values must be finite numbers.');
    measurements.push({measurement_id:newUUID(),metric,value,unit:units[metric],measured_at:measuredAt,
      source:'manual',device_id:null,repeat_of_measurement_id:null});
  }
  return {collection_id:newUUID(),outcome:missing.length ? 'not_completed' : 'completed',
    failure_reason:missing.length ? 'No initial readings provided for: '+missing.map(metric=>metricNames[metric]).join(', ')+'.' : null,
    measurements};
}

// 功能：创建新的测试问诊并按需登记假后台资料。
$('start').addEventListener('click',() => operate(async () => {
  state = freshState();
  state.id = newUUID();
  $('alert').hidden = true;
  renderedMessages = -1;
  const interviewProfile = $('manual-interview-profile').value;
  if (!interviewProfile) throw new Error('Select an interview model first.');
  const initialMeasurements = $('register-context').checked ? buildInitialMeasurements() : null;
  await api('POST',`/testing/api/consultations/${state.id}/interview-profile`,
    {interview_profile:interviewProfile},'interview-profile');
  if ($('register-context').checked) {
    const ageText = $('age').value;
    const sex = $('sex').value;
    const pregnancyStatus = sex === 'M' ? 'not_applicable'
      : sex === 'F' ? $('pregnancy-status').value : 'prefer_not_to_say';
    const body = {consultation_id:state.id,age:ageText === '' ? null : Number(ageText),sex,pregnancy_status:pregnancyStatus,
      initial_measurements:initialMeasurements};
    await api('POST','/testing/api/consultations',body,'register');
  }
  await beginConsultation();
}));

// Pregnancy status belongs to basic context, not a later interview question.
$('sex').addEventListener('change',() => {
  if ($('sex').value !== 'F') $('pregnancy-status').value = 'prefer_not_to_say';
  render();
});
$('register-context').addEventListener('change',render);

// Reload a manually operated consultation with real server question IDs.
async function syncConversation(id) {
  const transcript = await api('GET',`/testing/api/consultations/${encodeURIComponent(id)}/transcript`,null,'transcript',null,true);
  if (state.id !== id) return;
  state.status = transcript.status;
  state.questionId = transcript.current_question_id || null;
  state.physicianSummary = transcript.physician_summary_text || null;
  state.messages = transcript.messages.map(message => ({role:message.role,text:message.text,sourceId:message.turn_id}));
  renderedMessages = -1;
}

async function loadConsultation(id) {
  const snapshot = await api('GET',`/v1/consultations/${encodeURIComponent(id)}/status`,null,'status');
  state = freshState();
  state.id = id;
  state.status = snapshot.status;
  state.pending = snapshot.pending_measurement;
  state.version = snapshot.latest_summary_version;
  state.sequence = snapshot.last_event_sequence;
  state.revision += 1;
  await syncConversation(id);
  save();
  render();
  await poll();
}

// 功能：提交患者回答，保留问题关联和原始输入时间。
$('answer-form').addEventListener('submit',event => {
  event.preventDefault();
  operate(async () => {
    const text = $('answer').value.trim();
    if (!text) throw new Error('Enter a patient answer.');
    const reviewing = state.status === 'summary_pending_confirmation' && !!state.summary;
    const body = reviewing
      ? {message_id:newUUID(),summary_id:state.summary.summary_id,summary_version:state.summary.summary_version,text,occurred_at:new Date().toISOString()}
      : {message_id:newUUID(),reply_to_question_id:state.questionId,text,occurred_at:new Date().toISOString()};
    addMessage('patient',text);
    state.displayedPatientMessageIds.push(body.message_id);
    $('answer').value = '';
    save();
    render();
    try {
      const kind = reviewing ? 'summary-reply' : 'answer';
      const result = await api('POST',`/v1/consultations/${state.id}/${reviewing ? 'summary-confirmations' : 'messages'}`,body,kind);
      await handleResult(kind,result,body);
    } catch (error) {
      addMessage('event','Message delivery failed. You can retry the same request.');
      throw error;
    }
  });
});
// 功能：提供键盘快捷提交操作。
$('answer').addEventListener('keydown',event => {
  if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) $('answer-form').requestSubmit();
});

// 功能：加载已有问诊的最新状态。
$('load').addEventListener('click',() => {
  const id = $('consultation-id').value.trim();
  operate(async () => {
    if (!id) throw new Error('Enter a consultation ID.');
    await loadConsultation(id);
  });
});

// 功能：只提交实际填写的读数；留空不代表零、拒绝或测量失败。
function buildMeasurementSubmission(task) {
  if (!task) throw new Error('There is no active measurement task.');
  let outcome = $('outcome').value;
  const measurements = [];
  const missing = [];
  const measuredAt = new Date().toISOString();
  for (const metric of task.metrics) {
    const raw = $('metric-'+metric).value.trim();
    if (raw === '') {
      missing.push(metric);
      continue;
    }
    const isText = metric === 'stethoscope_finding' || metric === 'stethoscope_capture_status' || metric === 'spirometry' || metric === 'otoscope_capture_status' || metric === 'otoscope_finding';
    const value = isText ? raw : Number(raw);
    if (!isText && !Number.isFinite(value)) throw new Error('Measurement values must be finite numbers.');
    const repeated = task.repeat_measurement_ids !== undefined
      ? Object.prototype.hasOwnProperty.call(task.repeat_measurement_ids,metric) : !!task.repeat_of_request_id;
    const previous = repeated ? $('previous-'+metric).value.trim() : null;
    if (repeated && !previous) throw new Error('Provide the previous reading ID for each repeated metric.');
    measurements.push({measurement_id:newUUID(),metric,value,unit:units[metric],measured_at:measuredAt,
      device_id:$('device-id').value.trim() || null,repeat_of_measurement_id:previous,source:$('source').value});
  }
  if (outcome === 'completed' && missing.length) outcome = 'not_completed';
  let reason = $('failure-reason').value.trim();
  if (outcome === 'not_completed' && missing.length && !reason) {
    reason = 'No readings provided for: '+missing.map(metric=>metricNames[metric] || metric).join(', ')+'.';
  }
  if (outcome !== 'completed' && !reason) throw new Error('Provide a reason for an incomplete measurement.');
  return {mearsument_request_id:task.mearsument_request_id,outcome,failure_reason:outcome === 'completed' ? null : reason,measurements};
}

// 功能：提交已有读数，部分/全部留空时使用接口已有的 not_completed 状态。
$('submit-measurement').addEventListener('click',() => operate(async () => {
  const body = buildMeasurementSubmission(state.pending);
  $('outcome').value = body.outcome;
  await handleResult('measurement',await api('POST',`/v1/consultations/${state.id}/measurements`,body,'measurement'),body);
}));

// 功能：提交患者原话，由模型判断确认、修改或需要澄清。
async function submitConfirmation(decision) {
  const text = decision === 'confirm' ? confirmationMessage : ($('corrections').value.trim() || 'I want to change something.');
  const body = {message_id:newUUID(),summary_id:state.summary.summary_id,summary_version:state.summary.summary_version,
    text,occurred_at:new Date().toISOString()};
  await handleResult('confirmation',await api('POST',`/v1/consultations/${state.id}/summary-confirmations`,body,'confirmation'),body);
}
// 功能：确认当前显示的总结版本。
$('confirm').addEventListener('click',() => operate(() => submitConfirmation('confirm')));
// 功能：提交患者修改意见并等待新版总结。
$('revise').addEventListener('click',() => operate(() => submitConfirmation('request_changes')));
// 功能：请求服务端停止当前问诊。
$('close').addEventListener('click',() => operate(async () => {
  const body = {reason:'staff_terminated'};
  await handleResult('close',await api('POST',`/v1/consultations/${state.id}/close`,body,'close'),body);
}));
// 功能：重放失败请求的原始内容和幂等标识。
$('retry').addEventListener('click',() => {
  const request = lastFailed;
  if (!request) return;
  operate(async () => {
    const data = await api(request.method,request.path,request.body,request.kind,request);
    if (request.kind === 'register') await beginConsultation();
    else await handleResult(request.kind,data,request.body);
  });
});
// 功能：只清理本地界面，不删除或关闭后台问诊。
$('clear').addEventListener('click',() => {
  if (busy) return;
  state = freshState();
  sessionStorage.removeItem('jano-test-session');
  $('alert').hidden = true;
  $('error').hidden = true;
  lastFailed = null;
  renderedMessages = -1;
  render();
});

// 功能：仅在测量任务变化时创建输入项，避免轮询清空用户填写的读数。
function renderMeasurements() {
  const task = state.pending;
  $('measurement-panel').hidden = !task;
  if (!task || $('measurement-panel').dataset.taskId === task.mearsument_request_id) return;
  $('measurement-panel').dataset.taskId = task.mearsument_request_id;
  const mixed = task.repeat_measurement_ids !== undefined && Object.keys(task.repeat_measurement_ids).length < task.metrics.length;
  $('measurement-reason').textContent = task.reason+(task.repeat_of_request_id
    ? (mixed ? ' This task includes repeat and first-time readings.' : ' This is a repeat measurement.') : '');
  $('measurement-fields').replaceChildren();
  for (const metric of task.metrics) {
    const group = document.createElement('div');
    const label = document.createElement('label');
    label.htmlFor = 'metric-'+metric;
    const repeated = task.repeat_measurement_ids !== undefined
      ? Object.prototype.hasOwnProperty.call(task.repeat_measurement_ids,metric) : !!task.repeat_of_request_id;
    label.textContent = metricNames[metric]+' ('+units[metric]+')'+(repeated ? ' — repeat' : '');
    const isText = metric === 'stethoscope_finding' || metric === 'stethoscope_capture_status' || metric === 'spirometry' || metric === 'otoscope_capture_status' || metric === 'otoscope_finding';
    const input = document.createElement(isText ? 'textarea' : 'input');
    input.id = label.htmlFor;
    if (isText) input.rows = 3;
    else { input.type = 'number'; input.step = 'any'; }
    input.placeholder = isText ? 'Enter the original finding/report, or leave blank' : 'Enter a reading, or leave blank';
    group.append(label,input);
    if (repeated) {
      const repeatLabel = document.createElement('label'); repeatLabel.htmlFor = 'previous-'+metric; repeatLabel.textContent = 'Previous reading ID';
      const previous = document.createElement('input'); previous.id = repeatLabel.htmlFor; previous.className = 'repeat-id';
      previous.placeholder = 'UUID of the original reading';
      previous.value = task.repeat_measurement_ids?.[metric] || state.history[task.repeat_of_request_id]?.[metric] || '';
      previous.readOnly = !!task.repeat_measurement_ids?.[metric];
      group.append(repeatLabel,previous);
    }
    $('measurement-fields').append(group);
  }
  $('outcome').value = 'completed';
  $('failure-reason').value = '';
}

// 功能：按最新状态更新控件、对话和总结展示，原始内容以文本形式呈现。
function render() {
  const isFemale = $('sex').value === 'F';
  $('pregnancy-status-field').hidden = !isFemale;
  $('pregnancy-status').disabled = busy || !isFemale || !$('register-context').checked;
  $('sex').disabled = busy;
  $('consultation-id').value = state.id || '';
  $('state-pill').textContent = state.status ? state.status.replaceAll('_',' ') : 'Not started';
  $('version').textContent = state.version || '—';
  $('sequence').textContent = state.sequence;
  $('activity').textContent = busy ? 'Waiting for the API…' : state.id ? 'Session connected' : 'Ready when you are';
  const canAnswer = !!state.id && (['interviewing','waiting_measurement','paused'].includes(state.status)
    || (state.status === 'summary_pending_confirmation' && !!state.summary));
  $('answer').disabled = busy || !canAnswer;
  $('send').disabled = busy || !canAnswer;
  $('composer-hint').textContent = !state.id ? 'Start a consultation to send an answer.' : canAnswer ? 'Ctrl / ⌘ + Enter to send · English responses' : 'Complete the pending workflow step below.';
  for (const id of ['start','load','clear','retry']) $(id).disabled = busy;
  $('manual-interview-profile').disabled = busy;
  for (const metric of initialMeasurementMetrics) {
    $('initial-'+metric).disabled = busy || !$('register-context').checked;
  }
  $('close').disabled = busy || !state.id || ['completed','cancelled','escalated'].includes(state.status);
  if (renderedMessages !== state.messages.length) {
    $('conversation').replaceChildren();
    if (!state.messages.length) {
      const empty = document.createElement('div'); empty.className = 'empty-state';
      const icon = document.createElement('div'); icon.className = 'chat-icon'; icon.textContent = '↗';
      const title = document.createElement('h3'); title.textContent = 'Start with a new patient';
      const help = document.createElement('p'); help.textContent = 'Your questions, answers, and workflow events will appear here.';
      const detail = document.createElement('span'); detail.textContent = 'One browser tab · One independent session';
      empty.append(icon,title,help,detail); $('conversation').append(empty);
    }
    for (const message of state.messages) {
      const element = document.createElement('div'); element.className = 'message '+message.role;
      if (message.role !== 'event') { const role = document.createElement('div'); role.className = 'message-role'; role.textContent = message.role === 'ai' ? 'Intake assistant' : 'Patient'; element.append(role); }
      const content = document.createElement('div'); content.className = 'message-content'; content.textContent = message.text; element.append(content);
      $('conversation').append(element);
    }
    renderedMessages = state.messages.length;
    $('conversation').scrollTop = $('conversation').scrollHeight;
  }
  renderMeasurements();
  $('submit-measurement').disabled = busy || !state.pending;
  $('summary-panel').hidden = !state.summary;
  $('physician-summary-panel').hidden = !state.physicianSummary;
  $('physician-summary-text').textContent = state.physicianSummary || '';
  if (state.summary) {
    $('summary-version').textContent = 'Version '+state.summary.summary_version;
    $('summary-text').textContent = state.summary.patient_confirmation_text;
  }
  const canConfirm = !busy && !!state.summary && state.status === 'summary_pending_confirmation';
  $('confirm').disabled = !canConfirm;
  $('revise').disabled = !canConfirm;
  $('corrections').disabled = !canConfirm;
}

// 功能：轮询当前问诊与异步通知，丢弃过时结果并按事件编号去重。
async function poll() {
  if (busy || polling || !state.id || ['cancelled','completed'].includes(state.status)) return;
  polling = true;
  const id = state.id;
  const revision = state.revision;
  try {
    const snapshot = await api('GET',`/v1/consultations/${id}/status`,null,'status',null,true);
    if (state.id !== id || busy || state.revision !== revision) return;
    state.status = snapshot.status; state.pending = snapshot.pending_measurement;
    if (!['completed','escalated'].includes(snapshot.status)) state.physicianSummary = null;
    state.version = snapshot.latest_summary_version; state.sequence = snapshot.last_event_sequence;
    if (snapshot.last_event_sequence > 0) {
      const notices = await api('GET',`/testing/api/notifications?consultation_id=${id}`,null,'notifications',null,true);
      if (state.id !== id || busy || state.revision !== revision) return;
      for (const notice of notices.sort((a,b) => a.payload.sequence-b.payload.sequence)) {
        const payload = notice.payload;
        const eventId = payload.event_id || payload.alert_id;
        if (state.seen.includes(eventId)) continue;
        state.seen.push(eventId);
        if (notice.endpoint === 'summary-previews' && payload.summary_version === snapshot.latest_summary_version) {
          state.summary = payload;
          if (!state.messages.some(message => message.sourceId === 'summary-'+payload.summary_version)) {
            appendVisibleMessage('ai',payload.patient_confirmation_text,'summary-'+payload.summary_version);
          }
        }
        if (notice.endpoint === 'physician_summary' && payload.summary_version === snapshot.latest_summary_version) {
          state.physicianSummary = payload.physician_summary_text;
        }
        if (notice.endpoint === 'alerts') {
          $('alert').textContent = payload.level+' · '+payload.reason+' · Alert ID: '+payload.alert_id;
          $('alert').hidden = false;
        }
      }
    }
    save(); render();
  } catch (error) {
    if (!busy && state.id === id) showError(error.message);
  }
  finally { polling = false; }
}

// 功能：读取无凭据的测试配置，本机免验证模式隐藏认证栏并省略认证请求头。
fetch('/testing/config').then(response => {
  if (!response.ok) throw new Error('Unable to load test configuration.');
  return response.json();
}).then(data => {
  authenticationRequired = data.authentication_required !== false;
  $('authentication-settings').hidden = !authenticationRequired;
  const observedId = new URLSearchParams(window.location.search).get('consultation_id');
  if (observedId) {
    $('consultation-id').value = observedId;
    operate(() => loadConsultation(observedId));
  }
}).catch(() => { $('authentication-settings').hidden = false; });

// 功能：加载可用问诊模型；选择仅在手动创建新会话时生效。
fetch('/testing/api/interview-profiles',{cache:'no-store'}).then(response => {
  if (!response.ok) throw new Error('Unable to load interview models.');
  return response.json();
}).then(profiles => {
  for (const selectId of ['manual-interview-profile']) {
    $(selectId).replaceChildren();
    for (const profile of profiles) {
      const option = document.createElement('option'); option.value = profile.id;
      option.textContent = `${profile.id} · ${profile.model}`;
      option.selected = profile.default === true;
      $(selectId).append(option);
    }
  }
}).catch(error => {
  for (const selectId of ['manual-interview-profile']) {
    $(selectId).replaceChildren();
    const option = document.createElement('option'); option.textContent = 'Cannot reach service — restart it';
    $(selectId).append(option);
  }
  showError('Models could not be loaded. Restart the local test service, then refresh this page.');
});

fetch('/health').then(response => response.json()).then(data => { $('engine').textContent = data.engine; }).catch(() => { $('engine').textContent = 'Unavailable'; });
render();
setInterval(poll,1500);
