'use client';

import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import type { StoppedScreenProps } from '@/types';

export function StoppedScreen({ onNextPatient }: StoppedScreenProps) {
  return (
    <Card className="panel panel-padding mx-auto w-full max-w-lg space-y-4">
      <h1 className="text-title">Session stopped</h1>
      <p className="text-body text-muted-foreground">What was said so far has been saved.</p>
      <Button type="button" className="min-h-11 w-full sm:w-auto" onClick={onNextPatient}>
        Next patient
      </Button>
    </Card>
  );
}
