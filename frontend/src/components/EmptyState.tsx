type Props = {
  title: string;
  detail: string;
};

export function EmptyState({ title, detail }: Props) {
  return (
    <div className="rounded border border-dashed border-terminal-line bg-terminal-panel px-6 py-10">
      <p className="font-mono text-xs uppercase tracking-[0.2em] text-terminal-accent">No live data</p>
      <h2 className="mt-3 text-xl text-terminal-text">{title}</h2>
      <p className="mt-2 max-w-2xl text-sm leading-6 text-terminal-muted">{detail}</p>
    </div>
  );
}
