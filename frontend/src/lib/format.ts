export function formatUsd(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") {
    return "unavailable";
  }
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) {
    return value;
  }
  return numeric.toLocaleString("en-US", { maximumFractionDigits: 8 });
}

export function tokenLabel(symbol: string | null, name: string | null, address: string): string {
  return symbol || name || address.slice(0, 8);
}

export function shortAddress(address: string): string {
  if (address.length <= 12) {
    return address;
  }
  return `${address.slice(0, 4)}…${address.slice(-4)}`;
}
