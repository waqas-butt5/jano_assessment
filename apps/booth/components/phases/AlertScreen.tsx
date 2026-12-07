'use client';

import { useEffect, useState } from 'react';
import { WaitingPanel } from '@/components/WaitingPanel';
import { Card } from '@/components/ui/card';

type AlertScreenProps = {
  alert: { level: string; message: string };
  physicianSummaryText: string | null;
  statusMessage: string | null;
  polling: boolean;
};

export function AlertScreen({ alert, physicianSummaryText, statusMessage, polling }: AlertScreenProps) {
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    if (!polling || physicianSummaryText) {
      setSlow(false);
      return;
    }
    const timer = window.setTimeout(() => setSlow(true), 5000);
    return () => window.clearTimeout(timer);
  }, [polling, physicianSummaryText]);

  return (
    <div className="flex flex-col gap-4">
      <Card className="space-y-4 border-destructive/30 bg-destructive/5 p-6">
        <h1 className="text-2xl font-semibold leading-snug">Stop and attend to the patient.</h1>
        <p className="text-sm font-medium text-muted-foreground">Level {alert.level}</p>
        <div role="alert" className="text-base leading-relaxed">
          {alert.message}
        </div>
      </Card>
      {physicianSummaryText === null ? <WaitingPanel message={statusMessage} slow={slow} /> : null}
    </div>
  );
}