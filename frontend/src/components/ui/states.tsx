import Link from "next/link";

export function EmptyState({ title, detail }: { title: string; detail: string }) {
  return (
    <div className="rounded border border-dashed border-border bg-card px-5 py-8">
      <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-primary">No live data</p>
      <h2 className="mt-2 text-lg font-medium">{title}</h2>
      <p className="mt-2 max-w-2xl text-sm leading-6 text-muted-foreground">{detail}</p>
    </div>
  );
}

export function ErrorState({
  title,
  detail,
  retryHref,
}: {
  title: string;
  detail: string;
  retryHref?: string;
}) {
  return (
    <div className="rounded border border-destructive/40 bg-card px-5 py-8" role="alert">
      <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-destructive">API or WebSocket degraded</p>
      <h2 className="mt-2 text-lg font-medium">{title}</h2>
      <p className="mt-2 max-w-2xl text-sm leading-6 text-muted-foreground">{detail}</p>
      {retryHref ? (
        <Link href={retryHref} className="mt-4 inline-flex rounded border border-border px-3 py-2 text-sm">
          Retry
        </Link>
      ) : null}
    </div>
  );
}

export function ForbiddenState({ detail }: { detail: string }) {
  return (
    <div className="rounded border border-border bg-card px-5 py-8" role="alert">
      <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-warn">403 permission restricted</p>
      <h2 className="mt-2 text-lg font-medium">This action is not permitted for the current role</h2>
      <p className="mt-2 max-w-2xl text-sm leading-6 text-muted-foreground">{detail}</p>
    </div>
  );
}

export function SkeletonState({ rows = 4 }: { rows?: number }) {
  return (
    <div className="space-y-2" aria-busy="true" aria-label="Loading">
      {Array.from({ length: rows }).map((_, index) => (
        <div key={index} className="h-10 animate-pulse rounded bg-muted" />
      ))}
    </div>
  );
}

export function PageHeader({
  kicker,
  title,
  detail,
}: {
  kicker: string;
  title: string;
  detail: string;
}) {
  return (
    <header className="space-y-2">
      <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-primary">{kicker}</p>
      <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
      <p className="max-w-3xl text-sm leading-6 text-muted-foreground">{detail}</p>
    </header>
  );
}

export function Banner({
  tone,
  children,
}: {
  tone: "warn" | "danger" | "info" | "up";
  children: React.ReactNode;
}) {
  const color =
    tone === "danger"
      ? "border-destructive/50 text-destructive"
      : tone === "warn"
        ? "border-warn/50 text-warn"
        : tone === "up"
          ? "border-up/50 text-up"
          : "border-primary/40 text-primary";
  return <div className={`rounded border bg-card px-4 py-3 text-sm ${color}`}>{children}</div>;
}

export function Kpi({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded border border-border bg-card p-4">
      <p className="font-mono text-[11px] uppercase tracking-[0.12em] text-muted-foreground">{label}</p>
      <p className="mt-2 font-mono text-lg tabular-nums">{value}</p>
      {hint ? <p className="mt-1 text-xs text-muted-foreground">{hint}</p> : null}
    </div>
  );
}

export function StatusBadge({ label }: { label: string }) {
  const normalized = label.toLowerCase();
  const tone =
    ["up", "ok", "ready", "pass", "paper", "connected", "intact", "fresh"].includes(normalized)
      ? "text-up border-up/40"
      : ["reject", "blocked", "failed", "disconnected", "suspended", "emergency_suspension"].includes(normalized)
        ? "text-destructive border-destructive/40"
        : "text-muted-foreground border-border";
  return (
    <span className={`inline-flex rounded border px-2 py-0.5 font-mono text-[11px] uppercase ${tone}`}>
      {label}
    </span>
  );
}
