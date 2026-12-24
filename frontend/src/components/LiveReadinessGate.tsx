import type { DeploymentReadiness } from "@/lib/api";

export function LiveReadinessGate({ readiness }: { readiness: DeploymentReadiness }) {
  return (
    <section className="rounded border border-terminal-line bg-terminal-panel p-4">
      <h3 className="text-sm font-semibold">Live readiness gate</h3>
      <p className="mt-2 text-sm text-terminal-muted">{readiness.note}</p>
      <div className="mt-3 grid gap-3 md:grid-cols-4">
        <div>
          <p className="font-mono text-xs text-terminal-muted">Ready</p>
          <p className="mt-1 text-lg">{readiness.ready ? "yes" : "no"}</p>
        </div>
        <div>
          <p className="font-mono text-xs text-terminal-muted">Mode</p>
          <p className="mt-1 text-lg">{readiness.mode}</p>
        </div>
        <div>
          <p className="font-mono text-xs text-terminal-muted">Live broadcast</p>
          <p className="mt-1 text-lg">{readiness.live_broadcast_allowed ? "allowed" : "blocked"}</p>
        </div>
        <div>
          <p className="font-mono text-xs text-terminal-muted">Live capital</p>
          <p className="mt-1 text-lg">{readiness.live_capital_usd ?? "unconfigured"}</p>
        </div>
      </div>
      {readiness.blocked_reasons.length > 0 ? (
        <p className="mt-3 font-mono text-xs text-terminal-muted">
          blocked: {readiness.blocked_reasons.join(" · ")}
        </p>
      ) : null}
      <dl className="mt-4 grid gap-2 md:grid-cols-3">
        {Object.entries(readiness.checks).map(([name, check]) => (
          <div key={name}>
            <dt className="font-mono text-xs text-terminal-muted">{name}</dt>
            <dd className="text-sm">
              {check.ok ? "ok" : "blocked"} · {check.detail}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
