'use client';

import { useEffect, useRef, useState } from 'react';
import { Button } from '@/components/ui/button';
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
import type { CloseReason } from '@/lib/client/types';

const REASONS: { value: CloseReason; label: string }[] = [
  { value: 'patient_exit', label: 'Patient left' },
  { value: 'consent_withdrawn', label: 'Consent withdrawn' },
  { value: 'staff_terminated', label: 'Staff stopped' },
];

export function StopDialog({ onStop, disabled }: { onStop: (reason: CloseReason) => void; disabled?: boolean }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState<CloseReason>('patient_exit');
  const triggerRef = useRef<HTMLButtonElement>(null);
  const firstRadioRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const id = window.requestAnimationFrame(() => firstRadioRef.current?.focus());
    return () => window.cancelAnimationFrame(id);
  }, [open]);

  const handleOpenChange = (next: boolean) => {
    setOpen(next);
    if (!next) {
      window.requestAnimationFrame(() => triggerRef.current?.focus());
    }
  };

  return (
    <>
      <Button
        ref={triggerRef}
        type="button"
        variant="outline"
        className="min-h-11"
        disabled={disabled}
        onClick={() => setOpen(true)}
      >
        Stop session
      </Button>
      <Dialog open={open} onOpenChange={handleOpenChange}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Stop session</DialogTitle>
            <DialogDescription>Choose why this session is ending. What was said so far will be saved.</DialogDescription>
          </DialogHeader>
          <RadioGroup value={reason} onValueChange={(value) => setReason(value as CloseReason)} className="gap-3">
            {REASONS.map((item, index) => (
              <div key={item.value} className="flex items-center gap-3">
                <RadioGroupItem
                  ref={index === 0 ? firstRadioRef : undefined}
                  value={item.value}
                  id={`stop-${item.value}`}
                />
                <Label htmlFor={`stop-${item.value}`}>{item.label}</Label>
              </div>
            ))}
          </RadioGroup>
          <DialogFooter className="gap-2 sm:gap-0">
            <Button type="button" variant="outline" className="min-h-11" onClick={() => handleOpenChange(false)}>
              Cancel
            </Button>
            <Button
              type="button"
              variant="destructive"
              className="min-h-11"
              onClick={() => {
                onStop(reason);
                handleOpenChange(false);
              }}
            >
              End session
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}