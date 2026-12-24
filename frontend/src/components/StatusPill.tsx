type Props = {
  label: string;
  status: string;
};

export function StatusPill({ label, status }: Props) {
  const normalized = status.toLowerCase();
  const tone =
    normalized === "up" ||
    normalized === "ok" ||
    normalized === "ready" ||
    normalized === "reliable"
      ? "text-terminal-up border-terminal-up/40"
      : normalized === "not_configured" || normalized === "disabled" || normalized === "not_started"
        ? "text-terminal-muted border-terminal-line"
        : "text-terminal-down border-terminal-down/40";

  return (
    <span className={`inline-flex items-center gap-2 rounded border px-2 py-1 font-mono text-xs ${tone}`}>
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      {label}: {status}
    </span>
  );
}
