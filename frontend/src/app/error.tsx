"use client";

import { ErrorState } from "@/components/ui/states";

export default function ErrorBoundary({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <div className="space-y-3">
      <ErrorState title="This screen failed to render" detail={error.message || "The terminal hit an unexpected client error."} />
      <button type="button" className="rounded border border-border px-3 py-2 text-sm" onClick={reset}>
        Retry
      </button>
    </div>
  );
}
