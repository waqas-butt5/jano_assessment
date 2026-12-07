const PAD = Buffer.alloc(220, 1).toString('base64');

export type BoothView = {
  phase: string;
  consultationId?: string;
  polling?: boolean;
  question?: { text: string };
  endState?: string;
};

type StartPayload = {
  confirmedBy: string;
  age: number;
  sex: string;
  pregnancyStatus: string;
  speechLanguage: string;
  readings: { metric: string; value: string }[];
};

export function apiBase() {
  return process.env.PLAYWRIGHT_BASE_URL ?? 'http://127.0.0.1:3000';
}

async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${apiBase()}${path}`, {
    ...init,
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
      ...(init.headers ?? {}),
    },
  });
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new Error(`${path} ${res.status}: ${JSON.stringify(body)}`);
  return body as T;
}

function answer(text: string, voice = false) {
  return {
    text,
    mode: voice ? 'voice' : 'typed',
    sttRaw: voice ? text : null,
    speechLanguage: voice ? 'en-US' : null,
    audioBase64: voice ? PAD : null,
  };
}

export async function untilStable(id: string, view: BoothView): Promise<BoothView> {
  let current = view;
  for (let i = 0; i < 60; i++) {
    if (current.polling) {
      await sleep(1000);
      current = await api<BoothView>(`/api/sessions/${id}/tick`, { method: 'POST', body: '{}' });
      continue;
    }
    if (current.phase === 'waiting') {
      await sleep(500);
      current = await api<BoothView>(`/api/sessions/${id}/tick`, { method: 'POST', body: '{}' });
      continue;
    }
    break;
  }
  return current;
}

function sleep(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

const skipFinishBody = {
  accuracy: null,
  missing: '',
  wrong: '',
  notes: '',
  ratedBy: 'Dr. E2E',
  skip: true,
};

async function finishWithOptionalSkip(id: string) {
  try {
    await api(`/api/sessions/${id}/finish`, { method: 'POST', body: JSON.stringify(skipFinishBody) });
  } catch {
    await api(`/api/sessions/${id}/finish`, { method: 'POST', body: JSON.stringify(skipFinishBody) });
  }
}

export async function resetToIntake() {
  for (let attempt = 0; attempt < 30; attempt++) {
    let view = await api<BoothView>('/api/sessions/current');
    if (view.phase === 'intake') return;
    const id = view.consultationId;
    if (!id) return;

    if (view.polling || view.phase === 'waiting' || view.phase === 'alert') {
      view = await untilStable(id, view);
    }

    if (view.phase === 'doctor_review') {
      if (view.polling) view = await untilStable(id, view);
      try {
        await finishWithOptionalSkip(id);
        continue;
      } catch {
        // fall through to close
      }
    }

    const stuckId = view.consultationId ?? id;
    await api(`/api/sessions/${stuckId}/close`, {
      method: 'POST',
      body: JSON.stringify({ reason: 'patient_exit' }),
    });
    const after = await api<BoothView>('/api/sessions/current');
    if (after.phase === 'intake' || after.consultationId !== stuckId) continue;
  }
  throw new Error('Could not return booth to intake state');
}

export async function startDemoSession(overrides: Partial<StartPayload> = {}): Promise<{ id: string; view: BoothView }> {
  const payload: StartPayload = {
    confirmedBy: 'Dr. E2E',
    age: 34,
    sex: 'F',
    pregnancyStatus: 'not_pregnant',
    speechLanguage: 'en-US',
    readings: [
      { metric: 'temperature_c', value: '37.8' },
      { metric: 'spo2', value: '97' },
      { metric: 'heart_rate', value: '88' },
    ],
    ...overrides,
  };
  const view = await api<BoothView>('/api/sessions', { method: 'POST', body: JSON.stringify(payload) });
  const id = view.consultationId;
  if (!id) throw new Error('start session missing consultationId');
  return { id, view: await untilStable(id, view) };
}

export async function reachConversation(): Promise<{ id: string }> {
  const { id } = await startDemoSession();
  return { id };
}

export async function reachMeasurement(): Promise<{ id: string }> {
  let { id, view } = await startDemoSession({
    age: 29,
    sex: 'F',
    pregnancyStatus: 'pregnant',
    readings: [],
  });
  view = await api<BoothView>(`/api/sessions/${id}/answers`, {
    method: 'POST',
    body: JSON.stringify(answer('Headache for two days.', true)),
  });
  view = await untilStable(id, view);
  view = await api<BoothView>(`/api/sessions/${id}/answers`, {
    method: 'POST',
    body: JSON.stringify(answer('/measure', true)),
  });
  view = await untilStable(id, view);
  if (view.phase !== 'measurement') throw new Error(`expected measurement, got ${view.phase}`);
  return { id };
}

export async function reachAlert(): Promise<{ id: string }> {
  let { id, view } = await startDemoSession({
    age: 58,
    sex: 'M',
    pregnancyStatus: 'not_applicable',
    readings: [
      { metric: 'bp_systolic', value: '150' },
      { metric: 'bp_diastolic', value: '95' },
      { metric: 'heart_rate', value: '104' },
    ],
  });
  view = await api<BoothView>(`/api/sessions/${id}/answers`, {
    method: 'POST',
    body: JSON.stringify(answer('Chest feels tight.', true)),
  });
  view = await untilStable(id, view);
  view = await api<BoothView>(`/api/sessions/${id}/answers`, {
    method: 'POST',
    body: JSON.stringify(answer('/alert', true)),
  });
  if (view.phase === 'alert') return { id };
  for (let i = 0; i < 8; i++) {
    view = await untilStable(id, view);
    if (view.phase === 'alert') return { id };
    if (view.phase === 'doctor_review') return { id };
    await sleep(150);
  }
  throw new Error(`expected alert or doctor_review after /alert, got ${view.phase}`);
}

export async function reachPatientSummary(): Promise<{ id: string }> {
  let { id, view } = await startDemoSession();
  const replies = [
    'Cough for three days and fever since yesterday.',
    'Worse at night.',
    'Yellow phlegm in the morning.',
  ];
  for (const text of replies) {
    view = await api<BoothView>(`/api/sessions/${id}/answers`, {
      method: 'POST',
      body: JSON.stringify(answer(text, true)),
    });
    view = await untilStable(id, view);
  }
  while (view.phase !== 'patient_summary') {
    view = await untilStable(id, view);
    if (view.phase === 'conversation' && view.question) {
      view = await api<BoothView>(`/api/sessions/${id}/answers`, {
        method: 'POST',
        body: JSON.stringify(answer('ok', true)),
      });
      view = await untilStable(id, view);
    }
  }
  return { id };
}

export async function reachDoctorReview(): Promise<{ id: string }> {
  let { id, view } = await reachPatientSummary();
  view = await api<BoothView>(`/api/sessions/${id}/summary-replies`, {
    method: 'POST',
    body: JSON.stringify(answer("Yes, that's correct", true)),
  });
  view = await untilStable(id, view);
  while (view.phase === 'doctor_review' && view.polling) {
    view = await untilStable(id, view);
  }
  if (view.phase !== 'doctor_review') throw new Error(`expected doctor_review, got ${view.phase}`);
  return { id };
}

export async function reachStopped(): Promise<{ id: string }> {
  let { id, view } = await startDemoSession({ age: 23, readings: [{ metric: 'heart_rate', value: '92' }] });
  for (const text of ['Stomach pain since last night.', 'Some nausea too.']) {
    view = await api<BoothView>(`/api/sessions/${id}/answers`, {
      method: 'POST',
      body: JSON.stringify(answer(text, true)),
    });
    view = await untilStable(id, view);
  }
  view = await api<BoothView>(`/api/sessions/${id}/close`, {
    method: 'POST',
    body: JSON.stringify({ reason: 'patient_exit' }),
  });
  if (view.phase !== 'stopped') throw new Error(`expected stopped, got ${view.phase}`);
  return { id };
}