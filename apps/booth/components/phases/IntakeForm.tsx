'use client';

import { useId, useRef, useState } from 'react';
import { Play } from 'lucide-react';
import { ErrorBanner } from '@/components/common/ErrorBanner';
import { PageHeading } from '@/components/layout/PageHeading';
import { SectionPanel } from '@/components/layout/SectionPanel';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import {
  AGE_MAX,
  AGE_MIN,
  CONSENT_AI,
  CONSENT_VOICE,
  DEFAULT_SPEECH_LANGUAGE,
  NUMERIC_METRICS,
  PREGNANCY_OPTIONS,
  SEX_OPTIONS,
  SPEECH_LANGUAGE_OPTIONS,
} from '@/constants';
import type { IntakeFormErrors, IntakeFormProps, IntakePregnancy, IntakeSex, StartInput } from '@/types';
import { isValidAgeString, validateIntakeForm } from '@/validations';

const fieldClass = 'min-h-11 focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2';
const selectTriggerClass = 'h-11 min-h-11 focus-visible:ring-2 focus-visible:ring-offset-2';

export function IntakeForm({ busy, error, onStart }: IntakeFormProps) {
  const baseId = useId();
  const [voice, setVoice] = useState(false);
  const [assistant, setAssistant] = useState(false);
  const [doctor, setDoctor] = useState('');
  const [age, setAge] = useState('');
  const [sex, setSex] = useState<IntakeSex>('');
  const [pregnancy, setPregnancy] = useState<IntakePregnancy>('');
  const [speechLanguage, setSpeechLanguage] = useState(DEFAULT_SPEECH_LANGUAGE);
  const [readings, setReadings] = useState<Record<string, string>>(() =>
    Object.fromEntries(NUMERIC_METRICS.map((item) => [item.id, ''])),
  );
  const [errors, setErrors] = useState<IntakeFormErrors>({});
  const submitLock = useRef(false);

  const pregnancyValue: IntakePregnancy = sex === 'M' ? 'not_applicable' : pregnancy;
  const ready = voice && assistant && doctor.trim() !== '' && isValidAgeString(age) && sex !== '' && pregnancyValue !== '';

  function collect(): IntakeFormErrors {
    return validateIntakeForm({ voice, assistant, doctor, age, sex, pregnancy, readings });
  }

  function reveal(key: keyof IntakeFormErrors) {
    const next = collect();
    setErrors((current) => {
      const copy = { ...current };
      if (next[key]) copy[key] = next[key];
      else delete copy[key];
      return copy;
    });
  }

  function syncConsentError(nextVoice: boolean, nextAssistant: boolean) {
    setErrors((current) => {
      if (!current.consent) return current;
      if (!nextVoice || !nextAssistant) return current;
      const copy = { ...current };
      delete copy.consent;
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
        readings: NUMERIC_METRICS.filter((item) => (readings[item.id] ?? '').trim() !== '').map((item) => ({
          metric: item.id,
          value: (readings[item.id] ?? '').trim(),
        })),
      });
    } finally {
      submitLock.current = false;
    }
  }

  function changeSex(value: string) {
    const next = value as IntakeSex;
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
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <PageHeading title="New session" description="Nothing is recorded until consent is confirmed." />
      {error ? <ErrorBanner id="session-error" message={error} retryable={false} /> : null}
      <div className="grid gap-6 lg:grid-cols-2">
        <SectionPanel title="Consent" className="flex flex-col gap-4 lg:min-h-[28rem]">
          <div className="flex items-start gap-3">
            <Checkbox
              id={`${baseId}-voice`}
              checked={voice}
              onCheckedChange={(checked) => {
                const nextVoice = checked === true;
                setVoice(nextVoice);
                syncConsentError(nextVoice, assistant);
              }}
              onBlur={() => reveal('consent')}
              className="mt-1 size-[1.375rem] shrink-0 focus-visible:ring-2 focus-visible:ring-offset-2"
              aria-describedby={errors.consent ? `${baseId}-consent-error` : undefined}
            />
            <Label htmlFor={`${baseId}-voice`} className="text-body font-normal leading-snug">
              {CONSENT_VOICE}
            </Label>
          </div>
          <div className="flex items-start gap-3">
            <Checkbox
              id={`${baseId}-assistant`}
              checked={assistant}
              onCheckedChange={(checked) => {
                const nextAssistant = checked === true;
                setAssistant(nextAssistant);
                syncConsentError(voice, nextAssistant);
              }}
              onBlur={() => reveal('consent')}
              className="mt-1 size-[1.375rem] shrink-0 focus-visible:ring-2 focus-visible:ring-offset-2"
              aria-describedby={errors.consent ? `${baseId}-consent-error` : undefined}
            />
            <Label htmlFor={`${baseId}-assistant`} className="text-body font-normal leading-snug">
              {CONSENT_AI}
            </Label>
          </div>
          {errors.consent ? (
            <p id={`${baseId}-consent-error`} role="alert" className="text-caption text-destructive">
              {errors.consent}
            </p>
          ) : null}
          <div className="flex flex-col gap-2">
            <Label htmlFor={`${baseId}-doctor`}>Doctor confirming consent</Label>
            <Input
              id={`${baseId}-doctor`}
              name="confirmed_by"
              type="text"
              value={doctor}
              onChange={(event) => {
                const value = event.target.value;
                setDoctor(value);
                if (value.trim()) {
                  setErrors((current) => {
                    if (!current.doctor) return current;
                    const copy = { ...current };
                    delete copy.doctor;
                    return copy;
                  });
                }
              }}
              onBlur={() => reveal('doctor')}
              className={fieldClass}
              aria-invalid={errors.doctor ? true : undefined}
              aria-describedby={errors.doctor ? `${baseId}-doctor-error` : undefined}
            />
            {errors.doctor ? (
              <p id={`${baseId}-doctor-error`} role="alert" className="text-caption text-destructive">
                {errors.doctor}
              </p>
            ) : null}
          </div>
          <p className="mt-auto rounded-md bg-background px-4 py-3.5 text-caption leading-relaxed text-muted-foreground">
            Consent, doctor&apos;s name and time are saved with the session.
          </p>
        </SectionPanel>

        <SectionPanel title="Patient details" description="Required by the AI">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="flex flex-col gap-2">
              <Label htmlFor={`${baseId}-age`}>Age</Label>
              <Input
                id={`${baseId}-age`}
                name="age"
                type="number"
                min={AGE_MIN}
                max={AGE_MAX}
                step={1}
                inputMode="numeric"
                value={age}
                onWheel={(event) => event.currentTarget.blur()}
                onChange={(event) => {
                  const value = event.target.value;
                  setAge(value);
                  if (isValidAgeString(value)) {
                    setErrors((current) => {
                      if (!current.age) return current;
                      const copy = { ...current };
                      delete copy.age;
                      return copy;
                    });
                  }
                }}
                onBlur={() => reveal('age')}
                className={fieldClass}
                aria-invalid={errors.age ? true : undefined}
                aria-describedby={errors.age ? `${baseId}-age-error` : undefined}
              />
              {errors.age ? (
                <p id={`${baseId}-age-error`} role="alert" className="text-caption text-destructive">
                  {errors.age}
                </p>
              ) : null}
            </div>
            <div className="flex flex-col gap-2">
              <Label htmlFor={`${baseId}-sex`}>Sex</Label>
              <Select value={sex} onValueChange={changeSex}>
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
                <p id={`${baseId}-sex-error`} role="alert" className="text-caption text-destructive">
                  {errors.sex}
                </p>
              ) : null}
            </div>
            <div className="flex flex-col gap-2">
              <Label htmlFor={`${baseId}-pregnancy`}>Pregnancy status</Label>
              <Select
                value={pregnancyValue}
                disabled={sex === 'M'}
                onValueChange={(value) => {
                  setPregnancy(value as IntakePregnancy);
                  setErrors((current) => {
                    if (!current.pregnancy) return current;
                    const copy = { ...current };
                    delete copy.pregnancy;
                    return copy;
                  });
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
                <p id={`${baseId}-pregnancy-error`} role="alert" className="text-caption text-destructive">
                  {errors.pregnancy}
                </p>
              ) : null}
            </div>
            <div className="flex flex-col gap-2">
              <Label htmlFor={`${baseId}-speech`}>Speech language</Label>
              <Select value={speechLanguage} onValueChange={setSpeechLanguage}>
                <SelectTrigger id={`${baseId}-speech`} className={selectTriggerClass}>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {SPEECH_LANGUAGE_OPTIONS.map((option) => (
                    <SelectItem key={option.value} value={option.value}>
                      {option.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>

          <div className="flex flex-col gap-3">
            <h3 className="text-heading">
              Readings already taken{' '}
              <span className="text-body font-normal text-muted-foreground">(optional; the AI asks for missing ones)</span>
            </h3>
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              {NUMERIC_METRICS.map((metric) => {
                const message = errors[metric.id];
                const described = [
                  message ? `${baseId}-${metric.id}-error` : null,
                  errors.bp && metric.id.startsWith('bp_') ? `${baseId}-bp-error` : null,
                ]
                  .filter(Boolean)
                  .join(' ');
                return (
                  <div key={metric.id} className="flex flex-col justify-between gap-1.5">
                    <Label htmlFor={`${baseId}-${metric.id}`} className="text-caption leading-snug">
                      {metric.label}
                      <span className="font-normal text-muted-foreground"> ({metric.unit})</span>
                    </Label>
                    <Input
                      id={`${baseId}-${metric.id}`}
                      name={metric.id}
                      type="number"
                      min={0.1}
                      step="any"
                      inputMode="decimal"
                      placeholder="Not taken"
                      value={readings[metric.id] ?? ''}
                      onWheel={(event) => event.currentTarget.blur()}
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
                      <p id={`${baseId}-${metric.id}-error`} role="alert" className="text-caption text-destructive">
                        {message}
                      </p>
                    ) : null}
                  </div>
                );
              })}
            </div>
            {errors.bp ? (
              <p id={`${baseId}-bp-error`} role="alert" className="text-caption text-destructive">
                {errors.bp}
              </p>
            ) : null}
          </div>

          <div className="mt-auto flex flex-col gap-4 pt-2 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-caption text-muted-foreground">Synthetic test patient</p>
            <Button
              type="submit"
              size="lg"
              className="min-h-14 min-w-[16rem] gap-2.5 rounded-xl text-[1.0625rem] font-semibold"
              disabled={!ready || busy}
              aria-busy={busy || undefined}
              onClick={(event) => {
                event.preventDefault();
                submit();
              }}
            >
              <Play className="size-4 fill-current" aria-hidden="true" />
              {busy ? 'Starting…' : 'Play: start session'}
            </Button>
          </div>
        </SectionPanel>
      </div>
    </form>
  );
}