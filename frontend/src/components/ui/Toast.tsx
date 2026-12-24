"use client";

import { createContext, useCallback, useContext, useMemo, useState } from "react";

type Toast = { id: number; tone: "up" | "warn" | "danger"; text: string };

const ToastContext = createContext<{ push: (text: string, tone?: Toast["tone"]) => void }>({
  push: () => undefined,
});

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);

  const push = useCallback((text: string, tone: Toast["tone"] = "up") => {
    const id = Date.now() + Math.random();
    setToasts((current) => [...current, { id, tone, text }]);
    window.setTimeout(() => {
      setToasts((current) => current.filter((toast) => toast.id !== id));
    }, 4200);
  }, []);

  const value = useMemo(() => ({ push }), [push]);

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="fixed bottom-3 right-3 z-[60] flex w-80 max-w-[calc(100vw-1.5rem)] flex-col gap-2" aria-live="polite">
        {toasts.map((toast) => (
          <p
            key={toast.id}
            className={`rounded border bg-card px-3 py-2 text-sm ${
              toast.tone === "danger" ? "border-destructive text-destructive" : toast.tone === "warn" ? "border-warn text-warn" : "border-up text-up"
            }`}
          >
            {toast.text}
          </p>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  return useContext(ToastContext);
}
