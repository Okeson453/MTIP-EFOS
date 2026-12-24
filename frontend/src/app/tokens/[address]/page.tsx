import { redirect } from "next/navigation";
import { fetchTokenDetail } from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function LegacyTokenPage({ params }: { params: Promise<{ address: string }> }) {
  const { address } = await params;
  const token = await fetchTokenDetail(address);
  redirect(`/market/tokens/${token?.chain || "solana"}/${address}`);
}
