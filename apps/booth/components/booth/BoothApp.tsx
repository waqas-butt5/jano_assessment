'use client';

import { useEffect, useState } from 'react';
import { TurnBanner } from '@/components/booth/TurnBanner';
import { WaitingPanel } from '@/components/booth/WaitingPanel';
import { ErrorBanner } from '@/components/common/ErrorBanner';
import { Header } from '@/components/layout/Header';
import { TranscriptList } from '@/components/layout/TranscriptList';
import { AlertScreen } from '@/components/phases/AlertScreen';
import { Conversation } from '@/components/phases/Conversation';
import { DoctorReview } from '@/components/phases/DoctorReview';
import { IntakeForm } from '@/components/phases/IntakeForm';
import { MeasurementCard } from '@/components/phases/MeasurementCard';
import { PatientSummary } from '@/components/phases/PatientSummary';
import { StoppedScreen } from '@/components/phases/StoppedScreen';
import { useSession } from '@/lib/client/useSession';

export function BoothApp() {
  const {
    view,
    health,
    sessionReady,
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
  const [acknowledgedAlertId, setAcknowledgedAlertId] = useState<string | null>(null);
  useEffect(() => {
    setAcknowledgedAlertId(null);
  }, [view.consultationId]);
  const showAlertScreen =
    Boolean(view.alert) &&
    (view.phase === 'alert' || (view.phase === 'doctor_review' && acknowledgedAlertId !== view.consultationId));
  const showStopSession = view.phase !== 'intake' && view.phase !== 'stopped';

  return (
    <>
      <Header
        phase={sessionReady ? view.phase : undefined}
        mode={health?.mode ?? view.mode}
        aiDown={health?.ai === 'down'}
        savedNotice={savedNotice}
        showStopSession={sessionReady && showStopSession}
        stopDisabled={busy}
        onStop={(reason) => void stopSession(reason)}
      />
      <main className="page-main">
        {!sessionReady ? (
          <WaitingPanel message="Loading session…" slow={false} />
        ) : (
          <>
            {view.phase !== 'alert' && !showAlertScreen ? <TurnBanner turn={view.turn} /> : null}
            {view.phase === 'intake' ? (
              <>
                {view.error?.retryable ? (
                  <ErrorBanner
                    id="session-error"
                    message={view.error.message}
                    retryable
                    busy={busy}
                    onRetry={() => void retry()}
                  />
                ) : null}
                <IntakeForm
                  busy={busy}
                  error={view.error && !view.error.retryable ? view.error.message : null}
                  onStart={(input) => void start(input)}
                />
              </>
            ) : view.phase === 'stopped' ? (
              <StoppedScreen onNextPatient={acknowledgeStop} />
            ) : view.phase === 'measurement' && view.measurement ? (
              <div className="flex flex-col gap-4">
                {view.error?.retryable ? (
                  <ErrorBanner
                    id="session-error"
                    message={view.error.message}
                    retryable
                    busy={busy}
                    onRetry={() => void retry()}
                  />
                ) : null}
                <div className="split">
                  <MeasurementCard
                    reason={view.measurement.reason}
                    metrics={view.measurement.metrics}
                    error={view.error && !view.error.retryable ? view.error.message : null}
                    busy={busy}
                    onSubmit={(readings, failureReason) => void submitReadings(readings, failureReason)}
                  />
                  <section aria-label="Conversation so far" className="panel panel-padding flex flex-col gap-5">
                    <h2 className="text-heading">Conversation so far</h2>
                    <TranscriptList transcript={view.transcript} />
                  </section>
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
            ) : showAlertScreen && view.alert ? (
              <AlertScreen
                alert={view.alert}
                physicianSummaryText={view.physicianSummaryText}
                statusMessage={view.statusMessage}
                polling={view.polling}
                error={view.error}
                busy={busy}
                onRetry={() => void retry()}
                onOpenSummary={() => setAcknowledgedAlertId(view.consultationId)}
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
                aiMode={health?.mode ?? view.mode}
                error={view.error}
                onSend={(input) => sendSummary(input)}
                onRetry={() => void retry()}
              />
            ) : view.phase === 'doctor_review' && view.physicianSummaryText ? (
              <DoctorReview
                text={view.physicianSummaryText}
                alert={view.alert}
                reminderShown={view.reminderShown}
                busy={busy}
                error={view.error?.message ?? null}
                retryable={view.error?.retryable ?? false}
                onFinish={(input) => void finish(input)}
                onRetry={() => void retry()}
              />
            ) : (
              <p>Session in progress</p>
            )}
          </>
        )}
      </main>
    </>
  );
}
