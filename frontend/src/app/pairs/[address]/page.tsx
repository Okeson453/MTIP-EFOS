import { redirect } from "next/navigation";

export default async function LegacyPairPage({ params }: { params: Promise<{ address: string }> }) {
  const { address } = await params;
  redirect(`/market/pairs/${address}`);
}
