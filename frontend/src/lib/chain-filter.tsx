"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { createContext, useContext, useEffect, useMemo, useState } from "react";

type ChainFilterValue = {
  chain: string;
  setChain: (chain: string) => void;
};

const ChainFilterContext = createContext<ChainFilterValue>({
  chain: "all",
  setChain: () => undefined,
});

export function ChainFilterProvider({ children }: { children: React.ReactNode }) {
  const searchParams = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const urlChain = searchParams.get("chain");
  const [stored, setStored] = useState("all");
  const chain = urlChain || stored || "all";

  useEffect(() => {
    const saved = window.sessionStorage.getItem("mtip-chain");
    if (saved) {
      setStored(saved);
    }
  }, []);

  useEffect(() => {
    if (urlChain) {
      window.sessionStorage.setItem("mtip-chain", urlChain);
      setStored(urlChain);
      return;
    }
    if (stored !== "all") {
      const params = new URLSearchParams(searchParams.toString());
      params.set("chain", stored);
      router.replace(`${pathname}?${params.toString()}`);
    }
  }, [pathname, router, searchParams, stored, urlChain]);

  const value = useMemo<ChainFilterValue>(
    () => ({
      chain,
      setChain: (next: string) => {
        const selected = !next || next === "all" ? "all" : next;
        window.sessionStorage.setItem("mtip-chain", selected);
        setStored(selected);
        const params = new URLSearchParams(searchParams.toString());
        if (selected === "all") {
          params.delete("chain");
        } else {
          params.set("chain", selected);
        }
        const query = params.toString();
        router.replace(query ? `${pathname}?${query}` : pathname);
      },
    }),
    [chain, pathname, router, searchParams],
  );

  return <ChainFilterContext.Provider value={value}>{children}</ChainFilterContext.Provider>;
}

export function useChainFilter(): ChainFilterValue {
  return useContext(ChainFilterContext);
}
