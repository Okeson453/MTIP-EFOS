"use client";

import { useEffect, useState } from "react";

function apiBase(): string {
  return process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
}

export function AlertBadge({ initial }: { initial: number }) {
  const [count, setCount] = useState(initial);

  useEffect(() => {
    let closed = false;
    const load = async () => {
      try {
        const response = await fetch(`${apiBase()}/api/v1/aal/status`, { cache: "no-store" });
        if (!response.ok) {
          return;
        }
        const payload = (await response.json()) as { counts?: { unacknowledged?: number } };
        if (!closed && typeof payload.counts?.unacknowledged === "number") {
          setCount(payload.counts.unacknowledged);
        }
      } catch {
        return;
      }
    };
    const timer = window.setInterval(load, 5000);
    void load();
    return () => {
      closed = true;
      window.clearInterval(timer);
    };
  }, []);

  return <p className="mt-1 font-mono text-xs text-terminal-accent">alerts {count}</p>;
}
