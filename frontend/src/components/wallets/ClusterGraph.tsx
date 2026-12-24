"use client";

import { useMemo, useState } from "react";
import { clientJson } from "@/lib/client-api";
import type { WieCluster, WieEdge, WieGraph } from "@/lib/api";
import { shortAddress } from "@/lib/api";

const FILTERS = ["verified", "probable", "weak"] as const;

export function ClusterGraph({ graph, clusters }: { graph: WieGraph; clusters: WieCluster[] }) {
  const [data, setData] = useState(graph);
  const [strength, setStrength] = useState<(typeof FILTERS)[number]>("weak");
  const [selected, setSelected] = useState<WieEdge | null>(null);
  const [error, setError] = useState<string | null>(null);

  const nodes = data.nodes.slice(0, 40);
  const positions = useMemo(() => {
    const map = new Map<string, { x: number; y: number }>();
    nodes.forEach((node, index) => {
      const angle = (index / Math.max(nodes.length, 1)) * Math.PI * 2;
      map.set(node.address, { x: 210 + Math.cos(angle) * 150, y: 180 + Math.sin(angle) * 120 });
    });
    return map;
  }, [nodes]);

  async function apply(next: (typeof FILTERS)[number]) {
    setStrength(next);
    try {
      const payload = await clientJson<WieGraph>(`/api/v1/wie/graph?min_strength=${next}&limit=180`);
      setData(payload);
      setError(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Graph filter failed");
    }
  }

  const color = (value: string) => (value === "verified" ? "var(--chart-2)" : value === "probable" ? "var(--chart-3)" : "var(--chart-5)");

  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_280px]">
      <div className="rounded border border-border bg-card p-3">
        <div className="mb-3 flex flex-wrap gap-2">
          {FILTERS.map((filter) => (
            <button
              key={filter}
              type="button"
              className={`rounded border px-2 py-1 font-mono text-xs ${strength === filter ? "border-primary text-primary" : "border-border"}`}
              onClick={() => void apply(filter)}
            >
              {filter}
            </button>
          ))}
        </div>
        {data.edges.length === 0 ? (
          <p className="text-sm text-muted-foreground">{data.empty_reason || "No wallet relationships persisted."}</p>
        ) : (
          <svg viewBox="0 0 420 360" className="h-auto w-full" role="img" aria-label="Wallet relationship graph">
            {data.edges.slice(0, 80).map((edge) => {
              const source = positions.get(edge.source);
              const target = positions.get(edge.target);
              if (!source || !target) {
                return null;
              }
              return (
                <line
                  key={edge.id}
                  x1={source.x}
                  y1={source.y}
                  x2={target.x}
                  y2={target.y}
                  stroke={color(edge.strength)}
                  strokeWidth={selected?.id === edge.id ? 2.5 : 1}
                  onClick={() => setSelected(edge)}
                />
              );
            })}
            {nodes.map((node) => {
              const point = positions.get(node.address);
              if (!point) {
                return null;
              }
              return <circle key={node.id} cx={point.x} cy={point.y} r="4" fill="var(--primary)" />;
            })}
          </svg>
        )}
        {error ? <p className="mt-2 text-sm text-destructive">{error}</p> : null}
      </div>
      <aside className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Inspector</h2>
        {selected ? (
          <div className="mt-3 space-y-2 text-sm">
            <p className="font-mono text-xs">
              {shortAddress(selected.source)} → {shortAddress(selected.target)}
            </p>
            <p>
              {selected.relationship_type} · {selected.strength}
            </p>
            <pre className="overflow-x-auto font-mono text-[11px] text-muted-foreground">{JSON.stringify(selected.evidence, null, 2)}</pre>
          </div>
        ) : (
          <p className="mt-2 text-sm text-muted-foreground">Select an edge to inspect provenance. Identity attribution remains false.</p>
        )}
        <h3 className="mt-4 text-sm font-medium">Clusters</h3>
        <ul className="mt-2 max-h-64 space-y-2 overflow-y-auto text-sm">
          {clusters.map((cluster) => (
            <li key={cluster.id}>
              {cluster.name} · {cluster.confidence} · {cluster.member_count}
            </li>
          ))}
        </ul>
      </aside>
    </div>
  );
}
