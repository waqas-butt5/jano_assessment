export type ReadingInput = { metric: string; value: string };

export type IntakeData = {
  confirmedBy: string;
  age: number;
  sex: 'F' | 'M' | 'other' | 'unknown';
  pregnancyStatus: 'not_pregnant' | 'pregnant' | 'not_applicable' | 'prefer_not_to_say';
  speechLanguage: 'en-US' | 'fil-PH';
  readings: ReadingInput[];
};

export type AnswerStep = { kind: 'answer'; text: string };
export type CommandStep = { kind: 'command'; text: '/measure' | '/alert' | '/summary' };
export type MeasurementStep = {
  kind: 'measurement';
  readings: ReadingInput[];
  failureReason?: string;
};
export type SummaryReplyStep = { kind: 'summary_reply'; text: string };
export type StopStep = { kind: 'stop'; reason: 'patient_exit' | 'consent_withdrawn' | 'staff_terminated' };
export type ReloadStep = { kind: 'reload' };

export type FlowStep =
  | AnswerStep
  | CommandStep
  | MeasurementStep
  | SummaryReplyStep
  | StopStep
  | ReloadStep;

export type RatingPlan =
  | {
      mode: 'full';
      accuracy: 1 | 2 | 3 | 4 | 5;
      missing?: string;
      wrong?: string;
      notes?: string;
      ratedBy: string;
    }
  | { mode: 'skip_after_reminder'; ratedBy: string };

export type ExpectedOutcome = {
  endState: 'completed' | 'alert' | 'stopped';
  headerNotice?: 'Session saved';
};

export type FlowScenario = {
  id: string;
  title: string;
  sourcePatient: string;
  intake: IntakeData;
  steps: FlowStep[];
  rating?: RatingPlan;
  expect: ExpectedOutcome;
  validateSession: boolean;
};