export function clientHistory(performance: { realized_pnl_usd?: string | null; unrealized_pnl_usd?: string | null } | null | undefined): string {
  const realized = Number(performance?.realized_pnl_usd ?? "");
  const unrealized = Number(performance?.unrealized_pnl_usd ?? "");
  const a = Number.isFinite(realized) ? realized : 0;
  const b = Number.isFinite(unrealized) ? unrealized : 0;
  const max = Math.max(Math.abs(a), Math.abs(b), 1);
  const y = (value: number) => 70 - ((value + max) / (2 * max)) * 60;
  return `10,${y(0)} 160,${y(a)} 310,${y(a + b)}`;
}
