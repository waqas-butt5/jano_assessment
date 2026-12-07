import type { FlowScenario, IntakeData } from './types';

const DR = 'Dr. Flow QA';

const coughStory = [
  "I've had a cough for three days and since yesterday I feel feverish.",
  "It's worse at night and keeps me awake.",
  'Some yellow phlegm in the morning.',
] as const;

const P1: IntakeData = {
  confirmedBy: DR,
  age: 34,
  sex: 'F',
  pregnancyStatus: 'not_pregnant',
  speechLanguage: 'en-US',
  readings: [
    { metric: 'temperature_c', value: '37.8' },
    { metric: 'spo2', value: '97' },
    { metric: 'heart_rate', value: '88' },
  ],
};

const P2: IntakeData = {
  confirmedBy: DR,
  age: 58,
  sex: 'M',
  pregnancyStatus: 'not_applicable',
  speechLanguage: 'en-US',
  readings: [
    { metric: 'bp_systolic', value: '150' },
    { metric: 'bp_diastolic', value: '95' },
    { metric: 'heart_rate', value: '104' },
  ],
};

const P3: IntakeData = {
  confirmedBy: DR,
  age: 29,
  sex: 'F',
  pregnancyStatus: 'pregnant',
  speechLanguage: 'en-US',
  readings: [],
};

const P4: IntakeData = {
  confirmedBy: DR,
  age: 41,
  sex: 'M',
  pregnancyStatus: 'not_applicable',
  speechLanguage: 'en-US',
  readings: [{ metric: 'temperature_c', value: '38.1' }],
};

const P5: IntakeData = {
  confirmedBy: DR,
  age: 23,
  sex: 'F',
  pregnancyStatus: 'prefer_not_to_say',
  speechLanguage: 'en-US',
  readings: [{ metric: 'heart_rate', value: '92' }],
};

const rating5 = { mode: 'full' as const, accuracy: 5 as const, ratedBy: DR };

export const FLOW_SCENARIOS: FlowScenario[] = [
  {
    id: 'flow-01-cough-complete',
    title: 'Cough fever complete',
    sourcePatient: '1',
    intake: P1,
    steps: coughStory.map((text) => ({ kind: 'answer', text })),
    rating: rating5,
    expect: { endState: 'completed', headerNotice: 'Session saved' },
    validateSession: true,
  },
  {
    id: 'flow-02-cough-skip-rating',
    title: 'Cough skip rating after reminder',
    sourcePatient: '1',
    intake: P1,
    steps: coughStory.map((text) => ({ kind: 'answer', text })),
    rating: { mode: 'skip_after_reminder', ratedBy: DR },
    expect: { endState: 'completed', headerNotice: 'Session saved' },
    validateSession: false,
  },
  {
    id: 'flow-03-cough-filipino',
    title: 'Cough with Filipino speech language',
    sourcePatient: '1',
    intake: { ...P1, speechLanguage: 'fil-PH' },
    steps: [
      { kind: 'answer', text: 'May ubo po ako tatlong araw na.' },
      { kind: 'answer', text: coughStory[1] },
      { kind: 'answer', text: coughStory[2] },
    ],
    rating: { mode: 'full', accuracy: 4, ratedBy: DR },
    expect: { endState: 'completed', headerNotice: 'Session saved' },
    validateSession: true,
  },
  {
    id: 'flow-04-cough-all-readings',
    title: 'Cough with all intake readings',
    sourcePatient: '1',
    intake: {
      ...P1,
      readings: [
        { metric: 'bp_systolic', value: '120' },
        { metric: 'bp_diastolic', value: '80' },
        { metric: 'spo2', value: '98' },
        { metric: 'heart_rate', value: '72' },
        { metric: 'temperature_c', value: '37.2' },
        { metric: 'height_cm', value: '165' },
        { metric: 'weight_kg', value: '62' },
      ],
    },
    steps: coughStory.map((text) => ({ kind: 'answer', text })),
    rating: rating5,
    expect: { endState: 'completed', headerNotice: 'Session saved' },
    validateSession: true,
  },
  {
    id: 'flow-05-chest-alert',
    title: 'Chest pain alert path',
    sourcePatient: '2',
    intake: P2,
    steps: [{ kind: 'answer', text: 'My chest feels tight.' }, { kind: 'command', text: '/alert' }],
    rating: rating5,
    expect: { endState: 'completed', headerNotice: 'Session saved' },
    validateSession: true,
  },
  {
    id: 'flow-06-chest-alert-rich-rating',
    title: 'Alert with detailed rating',
    sourcePatient: '2',
    intake: P2,
    steps: [{ kind: 'answer', text: 'My chest feels tight.' }, { kind: 'command', text: '/alert' }],
    rating: {
      mode: 'full',
      accuracy: 4,
      missing: 'ECG not mentioned',
      wrong: 'None',
      notes: 'Demo alert flow',
      ratedBy: DR,
    },
    expect: { endState: 'completed', headerNotice: 'Session saved' },
    validateSession: true,
  },
  {
    id: 'flow-07-pregnant-measure',
    title: 'Pregnant headache and measure',
    sourcePatient: '3',
    intake: P3,
    steps: [
      { kind: 'answer', text: "I've had a headache for two days." },
      { kind: 'command', text: '/measure' },
      {
        kind: 'measurement',
        readings: [
          { metric: 'bp_systolic', value: '148' },
          { metric: 'bp_diastolic', value: '96' },
        ],
      },
      { kind: 'answer', text: 'My ankles are more swollen than usual.' },
    ],
    rating: rating5,
    expect: { endState: 'completed', headerNotice: 'Session saved' },
    validateSession: true,
  },
  {
    id: 'flow-08-pregnant-partial',
    title: 'Partial measurement with reason',
    sourcePatient: '3',
    intake: P3,
    steps: [
      { kind: 'answer', text: "I've had a headache for two days." },
      { kind: 'command', text: '/measure' },
      {
        kind: 'measurement',
        readings: [{ metric: 'bp_systolic', value: '148' }, { metric: 'bp_diastolic', value: '' }],
        failureReason: 'Second cuff unavailable for demo.',
      },
      { kind: 'answer', text: 'My ankles are more swollen than usual.' },
    ],
    rating: { mode: 'full', accuracy: 4, ratedBy: DR },
    expect: { endState: 'completed', headerNotice: 'Session saved' },
    validateSession: true,
  },
  {
    id: 'flow-09-pregnant-summary-cmd',
    title: 'Pregnant /summary shortcut',
    sourcePatient: '3',
    intake: P3,
    steps: [
      { kind: 'answer', text: "I've had a headache for two days." },
      { kind: 'command', text: '/summary' },
    ],
    rating: rating5,
    expect: { endState: 'completed', headerNotice: 'Session saved' },
    validateSession: true,
  },
  {
    id: 'flow-10-summary-correction',
    title: 'Summary correction then confirm',
    sourcePatient: '4',
    intake: P4,
    steps: [
      { kind: 'answer', text: "I've had a fever and a sore throat." },
      { kind: 'answer', text: 'It hurts to swallow.' },
      { kind: 'answer', text: 'No cough.' },
      { kind: 'summary_reply', text: 'No, the fever started yesterday, not three days ago.' },
    ],
    rating: rating5,
    expect: { endState: 'completed', headerNotice: 'Session saved' },
    validateSession: true,
  },
  {
    id: 'flow-11-summary-low-score',
    title: 'Summary correction low accuracy',
    sourcePatient: '4',
    intake: P4,
    steps: [
      { kind: 'answer', text: "I've had a fever and a sore throat." },
      { kind: 'answer', text: 'It hurts to swallow.' },
      { kind: 'answer', text: 'No cough.' },
      { kind: 'summary_reply', text: 'No, the fever started yesterday, not three days ago.' },
    ],
    rating: { mode: 'full', accuracy: 2, ratedBy: DR },
    expect: { endState: 'completed', headerNotice: 'Session saved' },
    validateSession: true,
  },
  {
    id: 'flow-12-stop-patient-left',
    title: 'Stop patient left',
    sourcePatient: '5',
    intake: P5,
    steps: [
      { kind: 'answer', text: 'Masakit po ang tiyan ko since kagabi.' },
      { kind: 'answer', text: 'Medyo nasusuka rin ako.' },
      { kind: 'stop', reason: 'patient_exit' },
    ],
    expect: { endState: 'stopped' },
    validateSession: true,
  },
  {
    id: 'flow-13-stop-consent',
    title: 'Stop consent withdrawn',
    sourcePatient: '5',
    intake: P5,
    steps: [{ kind: 'answer', text: 'Masakit po ang tiyan ko since kagabi.' }, { kind: 'stop', reason: 'consent_withdrawn' }],
    expect: { endState: 'stopped' },
    validateSession: true,
  },
  {
    id: 'flow-14-stop-staff',
    title: 'Stop staff terminated',
    sourcePatient: '5',
    intake: P5,
    steps: [{ kind: 'answer', text: 'Medyo nasusuka rin ako.' }, { kind: 'stop', reason: 'staff_terminated' }],
    expect: { endState: 'stopped' },
    validateSession: true,
  },
  {
    id: 'flow-15-filipino-stop',
    title: 'Filipino language early stop',
    sourcePatient: '5',
    intake: { ...P5, speechLanguage: 'fil-PH' },
    steps: [
      { kind: 'answer', text: 'Masakit po ang tiyan ko since kagabi.' },
      { kind: 'answer', text: 'Medyo nasusuka rin ako.' },
      { kind: 'stop', reason: 'patient_exit' },
    ],
    expect: { endState: 'stopped' },
    validateSession: true,
  },
  {
    id: 'flow-16-other-sex',
    title: 'Other sex prefer not say pregnancy',
    sourcePatient: 'variant',
    intake: {
      confirmedBy: DR,
      age: 45,
      sex: 'other',
      pregnancyStatus: 'prefer_not_to_say',
      speechLanguage: 'en-US',
      readings: [{ metric: 'spo2', value: '96' }],
    },
    steps: [
      { kind: 'answer', text: 'Runny nose and mild headache for two days.' },
      { kind: 'answer', text: 'No fever that I noticed.' },
      { kind: 'answer', text: 'No medicines taken.' },
    ],
    rating: rating5,
    expect: { endState: 'completed', headerNotice: 'Session saved' },
    validateSession: true,
  },
  {
    id: 'flow-17-elderly-minimal',
    title: 'Elderly male minimal readings',
    sourcePatient: 'variant',
    intake: {
      confirmedBy: DR,
      age: 72,
      sex: 'M',
      pregnancyStatus: 'not_applicable',
      speechLanguage: 'en-US',
      readings: [
        { metric: 'bp_systolic', value: '138' },
        { metric: 'bp_diastolic', value: '84' },
      ],
    },
    steps: [
      { kind: 'answer', text: 'Knee pain when walking uphill.' },
      { kind: 'answer', text: 'Started weeks ago, slowly worse.' },
      { kind: 'answer', text: 'No chest pain or breathlessness.' },
    ],
    rating: rating5,
    expect: { endState: 'completed', headerNotice: 'Session saved' },
    validateSession: true,
  },
  {
    id: 'flow-18-young-spo2',
    title: 'Young adult spo2 only',
    sourcePatient: 'variant',
    intake: {
      confirmedBy: DR,
      age: 18,
      sex: 'F',
      pregnancyStatus: 'not_pregnant',
      speechLanguage: 'en-US',
      readings: [{ metric: 'spo2', value: '99' }],
    },
    steps: [
      { kind: 'answer', text: 'Dizziness after standing quickly.' },
      { kind: 'answer', text: 'Happened twice this week.' },
      { kind: 'answer', text: 'Drinking more water helped a little.' },
    ],
    rating: rating5,
    expect: { endState: 'completed', headerNotice: 'Session saved' },
    validateSession: true,
  },
  {
    id: 'flow-19-resume-refresh',
    title: 'Resume after refresh',
    sourcePatient: '1',
    intake: P1,
    steps: [
      { kind: 'answer', text: coughStory[0] },
      { kind: 'reload' },
      { kind: 'answer', text: coughStory[1] },
      { kind: 'answer', text: coughStory[2] },
    ],
    rating: rating5,
    expect: { endState: 'completed', headerNotice: 'Session saved' },
    validateSession: true,
  },
  {
    id: 'flow-20-measure-then-complete',
    title: 'Measure and short finish',
    sourcePatient: '3',
    intake: P3,
    steps: [
      { kind: 'answer', text: "I've had a headache for two days." },
      { kind: 'command', text: '/measure' },
      {
        kind: 'measurement',
        readings: [
          { metric: 'bp_systolic', value: '140' },
          { metric: 'bp_diastolic', value: '90' },
        ],
      },
      { kind: 'command', text: '/summary' },
    ],
    rating: rating5,
    expect: { endState: 'completed', headerNotice: 'Session saved' },
    validateSession: true,
  },
];

export function scenarioById(id: string): FlowScenario {
  const found = FLOW_SCENARIOS.find((s) => s.id === id);
  if (!found) throw new Error(`Unknown scenario: ${id}`);
  return found;
}