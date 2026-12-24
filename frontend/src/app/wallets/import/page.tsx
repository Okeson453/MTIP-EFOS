import { PageHeader } from "@/components/ui/states";
import { WalletImportForm } from "@/components/wallets/WalletImportForm";

export const dynamic = "force-dynamic";

export default function WalletImportPage() {
  return (
    <div className="space-y-5">
      <PageHeader
        kicker="Wallet & Graph"
        title="Wallet import"
        detail="Bulk import uses POST /api/v1/htis/wallets/import. Only Solana addresses are accepted. Rejected rows stay rejected."
      />
      <WalletImportForm />
    </div>
  );
}
