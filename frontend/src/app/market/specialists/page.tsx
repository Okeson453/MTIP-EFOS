import { EmptyState, ErrorState, PageHeader } from "@/components/ui/states";
import { fetchSpecialists } from "@/lib/api";
import { loadPage } from "@/lib/page-load";

export const dynamic = "force-dynamic";

export default async function SpecialistsPage() {
  const loaded = await loadPage(() => fetchSpecialists());
  if (!loaded.data) {
    return (
      <ErrorState
        title="Specialist Intelligence"
        detail={loaded.error || "Backend unavailable"}
        retryHref="/market/specialists"
      />
    );
  }
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Market Intelligence"
        title="Specialist Intelligence"
        detail="Fifteen coordinated capabilities emit versioned outputs. None of them can authorize a trade."
      />
      <p className="text-xs text-muted-foreground">
        Contract {loaded.data.contract_version}. {loaded.data.note}
      </p>
      {loaded.data.specialists.length === 0 ? (
        <EmptyState title="Specialist health" detail="No specialist health rows are persisted yet." />
      ) : (
        <section className="overflow-x-auto rounded border border-border bg-card p-4">
          <table className="terminal-table">
            <thead>
              <tr>
                <th>Component</th>
                <th>Status</th>
                <th>Suspended</th>
                <th>Latency ms</th>
                <th>Errors</th>
                <th>Freshness</th>
                <th>Last success</th>
              </tr>
            </thead>
            <tbody>
              {loaded.data.specialists.map((row) => (
                <tr key={row.component}>
                  <td>{row.component}</td>
                  <td>{row.status}</td>
                  <td>{row.suspended ? "yes" : "no"}</td>
                  <td>{row.latency_ms ?? "—"}</td>
                  <td>{row.error_count}</td>
                  <td>{row.data_freshness}</td>
                  <td>{row.last_success_at ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </div>
  );
}
