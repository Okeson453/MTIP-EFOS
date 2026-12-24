import { Banner, EmptyState, ErrorState, PageHeader } from "@/components/ui/states";
import { fetchAalStatus } from "@/lib/api";
import { fetchAalEvents, fetchAalReports, fetchNotifications, fetchTelegram } from "@/lib/more-api";
import { loadPage } from "@/lib/page-load";
import { AlertsBoard } from "@/components/alerts/AlertsBoard";
import { AlertsPanels } from "@/components/alerts/AlertsPanels";

export const dynamic = "force-dynamic";

export default async function AlertsPage() {
  const loaded = await loadPage(async () => {
    const [status, telegram, notifications, events, reports] = await Promise.all([
      fetchAalStatus(),
      fetchTelegram(),
      fetchNotifications(),
      fetchAalEvents(),
      fetchAalReports(),
    ]);
    return { status, telegram, notifications, events, reports };
  });
  if (!loaded.data) {
    return <ErrorState title="Alerts Center" detail={loaded.error || "Backend unavailable"} retryHref="/alerts" />;
  }
  const { status, telegram, notifications, events, reports } = loaded.data;
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Command"
        title="Alerts Center"
        detail="Live alerts stream from WS /api/v1/aal/ws. Telegram stays unconfigured until bot credentials are set."
      />
      <Banner tone={telegram.configured ? "up" : "warn"}>
        Telegram {telegram.configured ? telegram.status : "unconfigured"} · webhook delivery is recorded only when the AAL payload reports it
      </Banner>
      <AlertsPanels notifications={notifications} events={events} reports={reports}>
        {status.alerts.length === 0 ? (
          <EmptyState title="Alerts Center" detail={status.empty_reason || "No alerts recorded."} />
        ) : (
          <AlertsBoard alerts={status.alerts} />
        )}
      </AlertsPanels>
      <section className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Delivery attempts</h2>
        <p className="mt-2 text-sm text-muted-foreground">{telegram.reason || `${telegram.attempts.length} Telegram attempts recorded.`}</p>
      </section>
    </div>
  );
}
