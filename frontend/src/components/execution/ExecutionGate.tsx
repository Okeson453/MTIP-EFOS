"use client";

import { useState } from "react";
import { LiveActivationModal } from "@/components/shell/LiveActivationModal";

export function ExecutionGate({ ready }: { ready: boolean }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="flex flex-wrap gap-2">
      <button type="button" disabled={!ready} className="rounded bg-primary px-3 py-2 text-sm text-primary-foreground disabled:opacity-40">
        Broadcast live order
      </button>
      <button type="button" className="rounded border border-border px-3 py-2 text-sm" onClick={() => setOpen(true)}>
        Owner live activation ceremony
      </button>
      <LiveActivationModal open={open} onClose={() => setOpen(false)} />
    </div>
  );
}
