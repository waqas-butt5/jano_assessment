'use client';

import { useId, useRef, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Checkbox } from '@/components/ui/checkbox';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import type { StartInput } from '@/lib/client/types';
import { METRICS } from '@/lib/metrics';

const CONSENT_VOICE = 'The patient agrees to their voice being recorded and stored with this session.';
const CONSENT_AI =
  'The patient understands they will talk with an AI assistant before seeing the doctor, and can stop at any time.';
const AGE_MESSAGE = 'Enter age as a whole number from 0 to 130.';
const READING_MESSAGE = 'Enter a number, or leave the reading blank. Do not use 0.';
const BP_MESSAGE = 'Blood pressure needs both numbers, or leave both blank.';

const SEX_OPTIONS = [
  { value: 'F', label: 'Female' },
  { value: 'M', label: 'Male' },
  { value: 'other', label: 'Other' },
  { value: 'unknown', label: 'Not provided' },
] as const;

const PREGNANCY_OPTIONS = [
  { value: 'not_pregnant', label: 'Not pregnant' },
  { value: 'pregnant', label: 'Pregnant' },
  { value: 'not_applicable', label: 'Not applicable' },
  { value: 'prefer_not_to_say', label: 'Prefer not to say' },
] as const;

const NUMERIC = METRICS.filter((item) => item.numeric);

type Sex = (typeof SEX_OPTIONS)[number]['value'] | '';
type Pregnancy = (typeof PREGNANCY_OPTIONS)[number]['value'] | '';
type Errors = Partial<Record<'consent' | 'doctor' | 'age' | 'sex' | 'pregnancy' | 'bp' | (typeof NUMERIC)[number]['id'], string>>;

const fieldClass = 'min-h-11 focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2';
const selectTriggerClass = 'h-11 min-h-11 focus-visible:ring-2 focus-visible:ring-offset-2';

function wholeAge(value: string) {
  const trimmed = value.trim();
  if (!/^\d+$/.test(trimmed)) return false;
  const age = Number(trimmed);
  return age >= 0 && age <= 130;
}

function readingProblem(value: string) {
  const trimmed = value.trim();
  if (!trimmed) return false;
  if (!/^\d+(\.\d+)?$/.test(trimmed) || Number(trimmed) === 0) return true;
  return false;
}

export function IntakeForm({
  busy,
  error,
  onStart,
}: {
  busy: boolean;
  error: string | null;
  onStart: (input: StartInput) => void;
}) {
  const baseId = useId();
  const [voice, setVoice] = useState(false);
  const [assistant, setAssistant] = useState(false);
  const [doctor, setDoctor] = useState('');
  const [age, setAge] = useState('');
  const [sex, setSex] = useState<Sex>('');
  const [pregnancy, setPregnancy] = useState<Pregnancy>('');
  const [speechLanguage, setSpeechLanguage] = useState('en-US');
  const [readings, setReadings] = useState<Record<string, string>>(() =>
    Object.fromEntries(NUMERIC.map((item) => [item.id, ''])),
  );
  const [errors, setErrors] = useState<Errors>({});
  const submitLock = useRef(false);

  const pregnancyValue: Pregnancy = sex === 'M' ? 'not_applicable' : pregnancy;
  const ready = voice && assistant && doctor.trim() !== '' && wholeAge(age) && sex !== '' && pregnancyValue !== '';

  function collect(): Errors {
    const next: Errors = {};
    if (!voice || !assistant) next.consent = 'Confirm both consent statements to start.';
    if (!doctor.trim()) next.doctor = "Enter the doctor's name or role.";
    if (!wholeAge(age)) next.age = AGE_MESSAGE;
    if (!sex) next.sex = 'Choose sex.';
    if (sex !== 'M' && !pregnancy) next.pregnancy = 'Choose pregnancy status.';
    for (const metric of NUMERIC) {
      if (readingProblem(readings[metric.id] ?? '')) next[metric.id] = READING_MESSAGE;
    }
    const systolic = (readings.bp_systolic ?? '').trim();
    const diastolic = (readings.bp_diastolic ?? '').trim();
    if ((systolic === '') !== (diastolic === '')) next.bp = BP_MESSAGE;
    return next;
  }

  function reveal(key: keyof Errors) {
    const next = collect();
    setErrors((current) => {
      const copy = { ...current };
      if (next[key]) copy[key] = next[key];
      else delete copy[key];
      return copy;
    });
  }

  function submit() {
    if (submitLock.current) return;
    submitLock.current = true;
    try {
      const next = collect();
      setErrors(next);
      if (Object.keys(next).length > 0) return;
      const sexValue = sex as StartInput['sex'];
      onStart({
        confirmedBy: doctor.trim(),
        age: Number(age.trim()),
        sex: sexValue,
        pregnancyStatus: sexValue === 'M' ? 'not_applicable' : (pregnancy as StartInput['pregnancyStatus']),
        speechLanguage,
        readings: NUMERIC.filter((item) => (readings[item.id] ?? '').trim() !== '').map((item) => ({
          metric: item.id,
          value: (readings[item.id] ?? '').trim(),
        })),
      });
    } finally {
      submitLock.current = false;
    }
  }

  function changeSex(value: string) {
    const next = value as Sex;
    setSex(next);
    if (next === 'M') setPregnancy('not_applicable');
    else setPregnancy((current) => (current === 'not_applicable' ? '' : current));
    setErrors((current) => {
      const copy = { ...current };
      delete copy.sex;
      delete copy.pregnancy;
      return copy;
    });
  }

  return (
    <form
      aria-label="New session"
      className="flex flex-col gap-6"
      autoComplete="off"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <div className="flex flex-col gap-2">
        <h1 className="text-2xl font-semibold tracking-tight">New session</h1>
        <p className="text-muted-foreground">Nothing is recorded until consent is confirmed.</p>
      </div>
      {error ? (
        <p id="session-error" role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}
      <div className="grid gap-4 lg:grid-cols-2">
        <h2 className="text-base font-semibold lg:col-span-2">Consent</h2>
        <Card className="p-4 lg:col-span-2">
          <div className="flex items-start gap-3">
            <Checkbox
              id={`${baseId}-voice`}
              checked={voice}
              onCheckedChange={(checked) => setVoice(checked === true)}
              onBlur={() => reveal('consent')}
              className="mt-0.5 h-11 w-11 focus-visible:ring-2 focus-visible:ring-offset-2"
              aria-describedby={errors.consent ? `${baseId}-consent-error` : undefined}
            />
            <Label htmlFor={`${baseId}-voice`} className="text-base font-normal leading-snug">
              {CONSENT_VOICE}
            </Label>
          </div>
        </Card>
        <Card className="p-4 lg:col-span-2">
          <div className="flex items-start gap-3">
            <Checkbox
              id={`${baseId}-assistant`}
              checked={assistant}
              onCheckedChange={(checked) => setAssistant(checked === true)}
              onBlur={() => reveal('consent')}
              className="mt-0.5 h-11 w-11 focus-visible:ring-2 focus-visible:ring-offset-2"
              aria-describedby={errors.consent ? `${baseId}-consent-error` : undefined}
            />
            <Label htmlFor={`${baseId}-assistant`} className="text-base font-normal leading-snug">
              {CONSENT_AI}
            </Label>
          </div>
          {errors.consent ? (
            <p id={`${baseId}-consent-error`} role="alert" className="mt-3 text-sm text-destructive">
              {errors.consent}
            </p>
          ) : null}
        </Card>
        <Card className="flex flex-col gap-2 p-4">
          <Label htmlFor={`${baseId}-doctor`}>Doctor confirming consent</Label>
          <Input
            id={`${baseId}-doctor`}
            value={doctor}
            onChange={(event) => setDoctor(event.target.value)}
            onBlur={() => reveal('doctor')}
            className={fieldClass}
            aria-invalid={errors.doctor ? true : undefined}
            aria-describedby={errors.doctor ? `${baseId}-doctor-error` : undefined}
          />
          {errors.doctor ? (
            <p id={`${baseId}-doctor-error`} role="alert" className="text-sm text-destructive">
              {errors.doctor}
            </p>
          ) : null}
        </Card>
        <h2 className="text-base font-semibold lg:col-span-2">Patient details</h2>
        <Card className="flex flex-col gap-2 p-4">
          <Label htmlFor={`${baseId}-age`}>Age</Label>
          <Input
            id={`${baseId}-age`}
            inputMode="numeric"
            value={age}
            onChange={(event) => setAge(event.target.value)}
            onBlur={() => reveal('age')}
            className={fieldClass}
            aria-invalid={errors.age ? true : undefined}
            aria-describedby={errors.age ? `${baseId}-age-error` : undefined}
          />
          {errors.age ? (
            <p id={`${baseId}-age-error`} role="alert" className="text-sm text-destructive">
              {errors.age}
            </p>
          ) : null}
        </Card>
        <Card className="flex flex-col gap-2 p-4">
          <Label htmlFor={`${baseId}-sex`}>Sex</Label>
          <Select
            value={sex || undefined}
            onValueChange={(value) => {
              changeSex(value);
              reveal('sex');
            }}
          >
            <SelectTrigger
              id={`${baseId}-sex`}
              className={selectTriggerClass}
              aria-invalid={errors.sex ? true : undefined}
              aria-describedby={errors.sex ? `${baseId}-sex-error` : undefined}
            >
              <SelectValue placeholder="Choose" />
            </SelectTrigger>
            <SelectContent>
              {SEX_OPTIONS.map((option) => (
                <SelectItem key={option.value} value={option.value}>
                  {option.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {errors.sex ? (
            <p id={`${baseId}-sex-error`} role="alert" className="text-sm text-destructive">
              {errors.sex}
            </p>
          ) : null}
        </Card>
        <Card className="flex flex-col gap-2 p-4">
          <Label htmlFor={`${baseId}-pregnancy`}>Pregnancy status</Label>
          <Select
            value={pregnancyValue || undefined}
            disabled={sex === 'M'}
            onValueChange={(value) => {
              setPregnancy(value as Pregnancy);
              reveal('pregnancy');
            }}
          >
            <SelectTrigger
              id={`${baseId}-pregnancy`}
              className={selectTriggerClass}
              aria-invalid={errors.pregnancy ? true : undefined}
              aria-describedby={errors.pregnancy ? `${baseId}-pregnancy-error` : undefined}
            >
              <SelectValue placeholder="Choose" />
            </SelectTrigger>
            <SelectContent>
              {PREGNANCY_OPTIONS.map((option) => (
                <SelectItem key={option.value} value={option.value}>
                  {option.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {errors.pregnancy ? (
            <p id={`${baseId}-pregnancy-error`} role="alert" className="text-sm text-destructive">
              {errors.pregnancy}
            </p>
          ) : null}
        </Card>
        <Card className="flex flex-col gap-2 p-4">
          <Label htmlFor={`${baseId}-speech`}>Speech language</Label>
          <Select value={speechLanguage} onValueChange={setSpeechLanguage}>
            <SelectTrigger id={`${baseId}-speech`} className={selectTriggerClass}>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="en-US">English</SelectItem>
              <SelectItem value="fil-PH">Filipino</SelectItem>
            </SelectContent>
          </Select>
        </Card>
        <h2 className="text-base font-semibold lg:col-span-2">Readings already taken</h2>
        {NUMERIC.map((metric) => {
          const message = errors[metric.id];
          const described = [message ? `${baseId}-${metric.id}-error` : null, errors.bp && metric.id.startsWith('bp_') ? `${baseId}-bp-error` : null]
            .filter(Boolean)
            .join(' ');
          return (
            <Card key={metric.id} className="flex flex-col gap-2 p-4">
              <Label htmlFor={`${baseId}-${metric.id}`}>
                {metric.label}
                <span className="font-normal text-muted-foreground"> ({metric.unit})</span>
              </Label>
              <Input
                id={`${baseId}-${metric.id}`}
                inputMode="decimal"
                placeholder="Not taken"
                value={readings[metric.id] ?? ''}
                onChange={(event) => {
                  const value = event.target.value;
                  setReadings((current) => ({ ...current, [metric.id]: value }));
                  setErrors((current) => {
                    if (!current[metric.id] && !(current.bp && metric.id.startsWith('bp_'))) return current;
                    const copy = { ...current };
                    delete copy[metric.id];
                    if (metric.id.startsWith('bp_')) delete copy.bp;
                    return copy;
                  });
                }}
                className={fieldClass}
                aria-invalid={message || (errors.bp && metric.id.startsWith('bp_')) ? true : undefined}
                aria-describedby={described || undefined}
              />
              {message ? (
                <p id={`${baseId}-${metric.id}-error`} role="alert" className="text-sm text-destructive">
                  {message}
                </p>
              ) : null}
            </Card>
          );
        })}
        {errors.bp ? (
          <p id={`${baseId}-bp-error`} role="alert" className="text-sm text-destructive lg:col-span-2">
            {errors.bp}
          </p>
        ) : null}
      </div>
      <div className="flex justify-end">
        <Button
          type="submit"
          size="lg"
          className="min-h-14 min-w-64"
          disabled={!ready || busy}
          aria-busy={busy || undefined}
          onClick={(event) => {
            event.preventDefault();
            submit();
          }}
        >
          {busy ? 'Starting…' : 'Play: start session'}
        </Button>
      </div>
    </form>
  );
}
