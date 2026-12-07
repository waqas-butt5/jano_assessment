'use client';

import { useRef, useState } from 'react';
import * as RadioGroupPrimitive from '@radix-ui/react-radio-group';
import { AlertTriangle } from 'lucide-react';
import { PhysicianText } from '@/components/booth/PhysicianText';
import { ErrorBanner } from '@/components/common/ErrorBanner';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { ACCURACY_OPTIONS } from '@/constants';
import type { DoctorReviewProps, FinishInput } from '@/types';

export function DoctorReview({
  text,
  alert,
  reminderShown,
  busy,
  error,
  retryable = false,
  onFinish,
  onRetry,
}: DoctorReviewProps) {
  const [accuracy, setAccuracy] = useState<string>('');
  const [missing, setMissing] = useState('');
  const [wrong, setWrong] = useState('');
  const [notes, setNotes] = useState('');
  const [ratedBy, setRatedBy] = useState('');
  const [dialogOpen, setDialogOpen] = useState(false);
  const nextRef = useRef<HTMLButtonElement>(null);

  const payload = (skip: boolean): FinishInput => ({
    accuracy: accuracy ? Number(accuracy) : null,
    missing,
    wrong,
    notes,
    ratedBy,
    skip,
  });

  const submit = () => {
    if (accuracy) {
      onFinish(payload(false));
      return;
    }
    if (!reminderShown) {
      setDialogOpen(true);
      return;
    }
    onFinish(payload(true));
  };

  const handleDialogOpenChange = (open: boolean) => {
    setDialogOpen(open);
    if (!open) {
      window.requestAnimationFrame(() => nextRef.current?.focus());
    }
  };

  return (
    <div className="flex flex-col gap-6">
      {alert ? (
        <Alert variant="destructive" className="rounded-xl border-destructive/30 bg-danger-tint text-danger-surface">
          <AlertTitle className="flex items-center gap-2 font-semibold text-danger-surface">
            <AlertTriangle className="size-4 shrink-0" aria-hidden="true" />
            <span>Level {alert.level}</span>
          </AlertTitle>
          <AlertDescription className="text-body text-danger-surface">{alert.message}</AlertDescription>
        </Alert>
      ) : null}
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1.55fr)_minmax(0,1fr)]">
        <Card className="panel panel-padding flex flex-col gap-4 shadow-none">
          <h1 className="text-title font-bold text-foreground">Physician summary</h1>
          <PhysicianText text={text} />
        </Card>
        <Card className="panel panel-padding flex flex-col gap-4 shadow-none">
          <h2 className="text-heading font-bold text-foreground">Rate this summary</h2>
          <fieldset className="space-y-2.5">
            <legend className="text-caption font-semibold text-secondary-ink">
              Accuracy, 1 poor to 5 fully accurate
            </legend>
            <RadioGroupPrimitive.Root
              value={accuracy}
              onValueChange={setAccuracy}
              className="grid grid-cols-5 gap-2"
            >
              {ACCURACY_OPTIONS.map((value) => (
                <RadioGroupPrimitive.Item
                  key={value}
                  value={value}
                  aria-label={value}
                  id={`accuracy-${value}`}
                  className="flex h-12 w-full items-center justify-center rounded-lg border border-input bg-card text-body font-medium text-foreground transition-colors hover:bg-muted focus:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 data-[state=checked]:border-2 data-[state=checked]:border-primary data-[state=checked]:bg-secondary data-[state=checked]:font-bold data-[state=checked]:text-primary"
                >
                  {value}
                </RadioGroupPrimitive.Item>
              ))}
            </RadioGroupPrimitive.Root>
          </fieldset>
          <div className="flex flex-col gap-3.5">
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="rating-missing" className="text-caption font-semibold text-secondary-ink">
                What&apos;s missing
              </Label>
              <Textarea
                id="rating-missing"
                className="min-h-16 resize-none"
                value={missing}
                onChange={(event) => setMissing(event.target.value)}
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="rating-wrong" className="text-caption font-semibold text-secondary-ink">
                What&apos;s wrong
              </Label>
              <Textarea
                id="rating-wrong"
                className="min-h-16 resize-none"
                value={wrong}
                onChange={(event) => setWrong(event.target.value)}
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="rating-notes" className="text-caption font-semibold text-secondary-ink">
                Notes
              </Label>
              <Textarea
                id="rating-notes"
                className="min-h-16 resize-none"
                value={notes}
                onChange={(event) => setNotes(event.target.value)}
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="rating-by" className="text-caption font-semibold text-secondary-ink">
                Who is rating
              </Label>
              <Input
                id="rating-by"
                className="min-h-11"
                placeholder="e.g. Dr. Reyes"
                value={ratedBy}
                onChange={(event) => setRatedBy(event.target.value)}
              />
            </div>
          </div>
          {error ? (
            <ErrorBanner
              id="session-error"
              message={error}
              retryable={retryable}
              busy={busy}
              onRetry={onRetry}
            />
          ) : null}
          <Button
            ref={nextRef}
            type="button"
            size="lg"
            className="mt-auto min-h-[3.25rem] w-full rounded-xl font-semibold"
            disabled={busy}
            aria-busy={busy || undefined}
            onClick={submit}
          >
            {busy ? 'Saving…' : 'Start next patient'}
          </Button>
        </Card>
      </div>
      <Dialog open={dialogOpen} onOpenChange={handleDialogOpenChange}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Rate this summary before the next patient</DialogTitle>
            <DialogDescription>
              If you continue, the session is saved with no rating. You can still add a score on the review screen first.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter className="gap-2 sm:gap-0">
            <Button type="button" variant="outline" className="min-h-11" onClick={() => handleDialogOpenChange(false)}>
              Cancel
            </Button>
            <Button
              type="button"
              className="min-h-11"
              onClick={() => {
                onFinish(payload(true));
                handleDialogOpenChange(false);
              }}
            >
              Continue without rating
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
