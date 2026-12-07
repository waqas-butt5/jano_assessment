'use client';

import { TurnBanner } from '@/components/TurnBanner';
import { Header } from '@/components/Header';
import { AlertScreen } from '@/components/phases/AlertScreen';
import { Conversation } from '@/components/phases/Conversation';
import { IntakeForm } from '@/components/phases/IntakeForm';
import { MeasurementCard } from '@/components/phases/MeasurementCard';
import { DoctorReview } from '@/components/phases/DoctorReview';
import { PatientSummary } from '@/components/phases/PatientSummary';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { useSession } from '@/lib/client/useSession';

export function BoothApp() {
  const {
    view,
    health,
    busy,
    start,
    retry,
    sendAnswer,
    sendSummary,
    submitReadings,
    stopSession,
    acknowledgeStop,
    finish,
    savedNotice,
    speechLanguage,
  } = useSession();
  const showStopSession = view.phase !== 'intake' && view.phase !== 'stopped';

  return (
    <>
      <Header
        mode={health?.mode ?? view.mode}
        aiUp={health?.ai === 'up'}
        savedNotice={savedNotice}
        showStopSession={showStopSession}
        stopDisabled={busy}
        onStop={(reason) => void stopSession(reason)}
      />
      <main className="mx-auto flex w-full max-w-6xl flex-col gap-4 px-4 py-6 sm:px-8">
        <TurnBanner turn={view.turn} />
        {view.phase === 'intake' ? (
          <>
            <IntakeForm busy={busy} error={view.error?.message ?? null} onStart={(input) => void start(input)} />
            {view.error?.retryable ? (
              <Button
                type="button"
                variant="outline"
                className="min-h-11 self-start"
                disabled={busy}
                aria-describedby="session-error"
                onClick={() => void retry()}
              >
                Retry
              </Button>
            ) : null}
          </>
        ) : view.phase === 'stopped' ? (
          <Card className="space-y-4 p-6">
            <h1 className="text-2xl font-semibold">Session stopped</h1>
            <p>What was said so far has been saved.</p>
            <Button type="button" className="min-h-11" onClick={acknowledgeStop}>
              Next patient
            </Button>
          </Card>
        ) : view.phase === 'measurement' && view.measurement ? (
          <div className="flex flex-col gap-4">
            {view.error?.retryable ? (
              <div id="session-error" role="alert" className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm">
                <p>{view.error.message}</p>
                <Button
                  type="button"
                  variant="outline"
                  className="mt-3 min-h-11"
                  disabled={busy}
                  onClick={() => void retry()}
                >
                  Retry
                </Button>
              </div>
            ) : null}
            <div className="split">
              <MeasurementCard
                reason={view.measurement.reason}
                metrics={view.measurement.metrics}
                error={view.error && !view.error.retryable ? view.error.message : null}
                busy={busy}
                onSubmit={(readings, failureReason) => void submitReadings(readings, failureReason)}
              />
              <Card className="p-6">
                <h2 className="mb-4 text-base font-semibold">Conversation so far</h2>
                <ol className="flex list-decimal flex-col gap-4 pl-5 text-sm leading-relaxed">
                  {view.transcript.map((turn, index) => (
                    <li key={`${turn.question}-${index}`}>
                      <p className="font-medium text-primary">{turn.question}</p>
                      {turn.answer ? <p className="text-muted-foreground">{turn.answer}</p> : null}
                    </li>
                  ))}
                </ol>
              </Card>
            </div>
          </div>
        ) : view.phase === 'conversation' || view.phase === 'waiting' ? (
          <Conversation
            question={view.question}
            transcript={view.transcript}
            phase={view.phase}
            polling={view.polling}
            statusMessage={view.statusMessage}
            error={view.error}
            busy={busy}
            language={speechLanguage}
            onSend={(input) => sendAnswer(input)}
            onRetry={() => void retry()}
          />
        ) : view.phase === 'alert' && view.alert ? (
          <AlertScreen
            alert={view.alert}
            physicianSummaryText={view.physicianSummaryText}
            statusMessage={view.statusMessage}
            polling={view.polling}
          />
        ) : view.phase === 'patient_summary' && view.patientSummary ? (
          <PatientSummary
            version={view.patientSummary.version}
            text={view.patientSummary.text}
            clarify={view.patientSummary.clarify}
            polling={view.polling}
            statusMessage={view.statusMessage}
            busy={busy}
            language={speechLanguage}
            onSend={(input) => sendSummary(input)}
          />
        ) : view.phase === 'doctor_review' && view.physicianSummaryText ? (
          <DoctorReview
            text={view.physicianSummaryText}
            alert={view.alert}
            reminderShown={view.reminderShown}
            busy={busy}
            error={view.error?.message ?? null}
            onFinish={(input) => void finish(input)}
          />
        ) : (
          <p>Session in progress</p>
        )}
      </main>
    </>
  );
}