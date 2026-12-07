import { Card } from '@/components/ui/card';

export function WaitingPanel({ message, slow }: { message: string | null; slow: boolean }) {
  return (
    <Card>
      <div role="status" className="space-y-2 p-6">
        <p>{message ?? 'The AI is working.'}</p>
        {slow ? <p>This can take up to a couple of minutes.</p> : null}
      </div>
    </Card>
  );
}
