'use client';

import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { metricById } from '@/lib/metrics';

const fieldClass = 'min-h-11 focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2';
const REASON_REQUIRED = 'Add a reason for every reading you could not take';

export function MeasurementCard({
  reason,
  metrics,
  error,
  busy,
  onSubmit,
}: {
  reason: string;
  metrics: string[];
  error: string | null;
  busy: boolean;
  onSubmit: (readings: { metric: string; value: string }[], failureReason: string | null) => void;
}) {
  const [values, setValues] = useState<Record<string, string>>(() => Object.fromEntries(metrics.map((id) => [id, ''])));
  const [failureReason, setFailureReason] = useState('');
  const [validation, setValidation] = useState<string | null>(null);

  const anyBlank = metrics.some((id) => (values[id] ?? '').trim() === '');

  function submit() {
    const readings = metrics.map((metric) => ({ metric, value: values[metric] ?? '' }));
    const hasBlank = readings.some((item) => item.value.trim() === '');
    const reasonText = failureReason.trim();
    if (hasBlank && !reasonText) {
      setValidation(REASON_REQUIRED);
      return;
    }
    setValidation(null);
    onSubmit(
      readings.map((item) => ({ metric: item.metric, value: item.value.trim() === '' ? '' : item.value.trim() })),
      hasBlank ? reasonText : null,
    );
  }

  return (
    <Card className="space-y-4 p-6">
      <p className="text-base leading-relaxed">{reason}</p>
      {error || validation ? (
        <div role="alert" className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm">
          {validation ?? error}
        </div>
      ) : null}
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (!busy) submit(); }}>
        {metrics.map((id) => {
          const spec = metricById(id);
          return (
            <div key={id} className="flex flex-col gap-2">
              <Label htmlFor={`reading-${id}`}>{spec.label}</Label>
              {spec.numeric ? (
                <Input
                  id={`reading-${id}`}
                  inputMode="decimal"
                  className={fieldClass}
                  value={values[id] ?? ''}
                  disabled={busy}
                  onChange={(event) => {
                    setValues((prev) => ({ ...prev, [id]: event.target.value }));
                    if (validation) setValidation(null);
                  }}
                />
              ) : (
                <Input
                  id={`reading-${id}`}
                  type="text"
                  className={fieldClass}
                  value={values[id] ?? ''}
                  disabled={busy}
                  onChange={(event) => {
                    setValues((prev) => ({ ...prev, [id]: event.target.value }));
                    if (validation) setValidation(null);
                  }}
                />
              )}
            </div>
          );
        })}
        {anyBlank ? (
          <div className="flex flex-col gap-2">
            <Label htmlFor="reading-failure-reason">Reason a reading was not taken</Label>
            <Textarea
              id="reading-failure-reason"
              className="min-h-[96px] resize-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
              value={failureReason}
              disabled={busy}
              onChange={(event) => {
                setFailureReason(event.target.value);
                if (validation) setValidation(null);
              }}
            />
          </div>
        ) : null}
        <div className="flex justify-end">
          <Button type="submit" className="min-h-11" disabled={busy} aria-busy={busy || undefined}>
            {busy ? 'Saving…' : 'Save readings'}
          </Button>
        </div>
      </form>
    </Card>
  );
}