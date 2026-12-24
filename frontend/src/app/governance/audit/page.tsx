import { PageHeader } from "@/components/ui/states";
import { AuditLedger } from "@/components/audit/AuditLedger";

export const dynamic = "force-dynamic";

export default function AuditPage() {
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Infrastructure & Governance"
        title="Audit Logs"
        detail="SHA-256 audit trail with chain verification. Events require audit:read. Secrets and private keys are never returned."
      />
      <AuditLedger />
    </div>
  );
}
