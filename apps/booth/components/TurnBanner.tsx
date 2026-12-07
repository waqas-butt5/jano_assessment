const TURN_TEXT = {
  patient: "Patient's turn",
  doctor: "Doctor's turn",
  ai: 'AI is working',
  urgent: 'Stop and attend to the patient',
} as const;

export function TurnBanner({ turn }: { turn: keyof typeof TURN_TEXT }) {
  return (
    <p aria-live="polite" className="text-sm font-medium text-primary">
      {TURN_TEXT[turn]}
    </p>
  );
}
