'use client';

import { useRef, useState } from 'react';
import { PhysicianText } from '@/components/PhysicianText';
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
import { Label } from '@/components/ui/label';
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group';
import { Textarea } from '@/components/ui/textarea';
import type { FinishInput } from '@/lib/client/types';

type DoctorReviewProps = {
  text: string;
  alert: { level: string; message: string } | null;
  reminderShown: boolean;
  busy: boolean;
  error: string | null;
  onFinish: (input: FinishInput) => void;
};

const ACCURACY = ['1', '2', '3', '4', '5'] as const;

export function DoctorReview({
  text,
  alert,
  reminderShown,
  busy,
  error,
  onFinish,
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
    <div className="flex flex-col gap-4">
      {alert ? (
        <Alert variant="destructive">
          <AlertTitle>Level {alert.level}</AlertTitle>
          <AlertDescription>{alert.message}</AlertDescription>
        </Alert>
      ) : null}
      <Card className="space-y-6 p-6">
        <PhysicianText text={text} />
        <fieldset className="space-y-3">
          <legend className="text-sm font-medium">Accuracy, 1 poor to 5 fully accurate</legend>
          <RadioGroup value={accuracy} onValueChange={setAccuracy} className="flex flex-wrap gap-4">
            {ACCURACY.map((value) => (
              <RadioGroupItem key={value} value={value} aria-label={value} id={`accuracy-${value}`} />
            ))}
          </RadioGroup>
        </fieldset>
        <div className="grid gap-4">
          <div className="grid gap-2">
            <Label htmlFor="rating-missing">What&apos;s missing</Label>
            <Textarea id="rating-missing" value={missing} onChange={(event) => setMissing(event.target.value)} />
          </div>
          <div className="grid gap-2">
            <Label htmlFor="rating-wrong">What&apos;s wrong</Label>
            <Textarea id="rating-wrong" value={wrong} onChange={(event) => setWrong(event.target.value)} />
          </div>
          <div className="grid gap-2">
            <Label htmlFor="rating-notes">Notes</Label>
            <Textarea id="rating-notes" value={notes} onChange={(event) => setNotes(event.target.value)} />
          </div>
          <div className="grid gap-2">
            <Label htmlFor="rating-by">Who is rating</Label>
            <Textarea id="rating-by" value={ratedBy} onChange={(event) => setRatedBy(event.target.value)} />
          </div>
        </div>
        {error ? (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        ) : null}
        <Button
          ref={nextRef}
          type="button"
          className="min-h-11"
          disabled={busy}
          aria-busy={busy || undefined}
          onClick={submit}
        >
          {busy ? 'Saving…' : 'Start next patient'}
        </Button>
      </Card>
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