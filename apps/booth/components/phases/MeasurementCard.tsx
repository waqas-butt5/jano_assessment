'use client';

import { useState } from 'react';
import { Activity } from 'lucide-react';
import { ErrorBanner } from '@/components/common/ErrorBanner';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { metricById } from '@/lib/metrics';
import type { MeasurementCardProps } from '@/types';
import { validateMeasurementCard } from '@/validations';

const fieldClass = 'min-h-11 bg-card focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2';

export function MeasurementCard({
  reason,
  metrics,
  error,
  busy,
  onSubmit,
}: MeasurementCardProps) {
  const [values, setValues] = useState<Record<string, string>>(() => Object.fromEntries(metrics.map((id) => [id, ''])));
  const [failureReason, setFailureReason] = useState('');
  const [validation, setValidation] = useState<string | null>(null);

  const anyBlank = metrics.some((id) => (values[id] ?? '').trim() === '');

  function submit() {
    const readings = metrics.map((metric) => ({ metric, value: values[metric] ?? '' }));
    const result = validateMeasurementCard(readings, failureReason);
    if (result.error) {
      setValidation(result.error);
      return;
    }
    setValidation(null);
    onSubmit(
      readings.map((item) => ({ metric: item.metric, value: item.value.trim() === '' ? '' : item.value.trim() })),
      result.normalizedReason,
    );
  }

  return (
    <Card className="panel-padding space-y-5 rounded-xl border border-highlight bg-highlight-surface shadow-sm">
      <div className="space-y-1.5">
        <div className="flex items-center gap-2 text-caption font-semibold text-highlight-foreground">
          <Activity className="size-4 shrink-0" aria-hidden="true" />
          <span>AI requests readings</span>
        </div>
        <p className="text-body leading-relaxed text-foreground">{reason}</p>
      </div>
      {error || validation ? <ErrorBanner message={validation ?? error ?? ''} retryable={false} /> : null}
      <form
        className="flex flex-col gap-4"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          if (!busy) submit();
        }}
      >
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          {metrics.map((id) => {
            const spec = metricById(id);
            return (
              <div key={id} className="flex flex-col gap-2">
                <Label htmlFor={`reading-${id}`} className="text-caption font-medium text-secondary-ink">
                  {spec.label}
                  {spec.unit ? <span className="font-normal text-muted-foreground"> ({spec.unit})</span> : null}
                </Label>
                <Input
                  id={`reading-${id}`}
                  name={id}
                  type={spec.numeric ? 'number' : 'text'}
                  min={spec.numeric ? 0.1 : undefined}
                  step={spec.numeric ? 'any' : undefined}
                  inputMode={spec.numeric ? 'decimal' : undefined}
                  placeholder="Not taken"
                  className={fieldClass}
                  value={values[id] ?? ''}
                  disabled={busy}
                  onWheel={spec.numeric ? (event) => event.currentTarget.blur() : undefined}
                  onChange={(event) => {
                    setValues((prev) => ({ ...prev, [id]: event.target.value }));
                    if (validation) setValidation(null);
                  }}
                />
              </div>
            );
          })}
        </div>
        {anyBlank ? (
          <div className="flex flex-col gap-2">
            <Label htmlFor="reading-failure-reason" className="text-caption font-medium text-secondary-ink">
              Reason a reading was not taken
            </Label>
            <Textarea
              id="reading-failure-reason"
              className="min-h-[96px] resize-none bg-card focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
              value={failureReason}
              disabled={busy}
              onChange={(event) => {
                setFailureReason(event.target.value);
                if (validation) setValidation(null);
              }}
            />
          </div>
        ) : null}
        <div className="flex justify-end pt-1">
          <Button type="submit" className="min-h-11 rounded-[10px] px-5 font-semibold" disabled={busy} aria-busy={busy || undefined}>
            {busy ? 'Saving…' : 'Save readings'}
          </Button>
        </div>
      </form>
    </Card>
  );
}
