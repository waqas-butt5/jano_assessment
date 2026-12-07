export function PhysicianText({ text }: { text: string }) {
  const lines = text.split('\n');
  const blocks: React.ReactNode[] = [];

  for (let index = 0; index < lines.length; index += 1) {
    const line = lines[index];
    if (!line.trim()) continue;
    if (line.startsWith('### ')) {
      blocks.push(
        <h3 key={index} className="text-base font-semibold">
          {line.slice(4)}
        </h3>,
      );
    } else if (line.startsWith('## ')) {
      blocks.push(
        <h2 key={index} className="text-lg font-semibold">
          {line.slice(3)}
        </h2>,
      );
    } else {
      blocks.push(
        <p key={index} className="leading-relaxed">
          {line}
        </p>,
      );
    }
  }

  return <article className="flex flex-col gap-3">{blocks}</article>;
}