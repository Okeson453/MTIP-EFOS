export async function loadPage<T>(loader: () => Promise<T>): Promise<{ data: T | null; error: string | null }> {
  try {
    return { data: await loader(), error: null };
  } catch (error) {
    return { data: null, error: error instanceof Error ? error.message : "Unable to reach the API" };
  }
}

export function flag(value: boolean | null | undefined): string {
  if (value === null || value === undefined) {
    return "unverified";
  }
  return value ? "yes" : "no";
}
