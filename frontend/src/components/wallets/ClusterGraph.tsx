"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { clientJson } from "@/lib/client-api";
import type { WieCluster, WieEdge, WieGraph, WieNode } from "@/lib/api";
import { shortAddress } from "@/lib/format";

const FILTERS = ["verified", "probable", "weak"] as const;

type TokenLink = { wallet: string; mint: string; symbol: string | null; role: string; strength: string };

export function ClusterGraph({
  graph,
  clusters,
  tokenLinks,
  focusedCluster,
}: {
  graph: WieGraph;
  clusters: WieCluster[];
  tokenLinks: TokenLink[];
  focusedCluster: Record<string, unknown> | null;
}) {
  const [data, setData] = useState(graph);
  const [strength, setStrength] = useState<(typeof FILTERS)[number]>("weak");
  const [selected, setSelected] = useState<WieEdge | null>(null);
  const [selectedNode, setSelectedNode] = useState<WieNode | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [drag, setDrag] = useState<{ x: number; y: number } | null>(null);

  const focusedMembers = useMemo(() => {
    const members = Array.isArray(focusedCluster?.members) ? (focusedCluster?.members as { address: string }[]) : [];
    return new Set(members.map((member) => member.address));
  }, [focusedCluster]);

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
          <button type="button" className="rounded border border-border px-2 py-1 text-xs" onClick={() => setZoom((value) => Math.min(2.4, value + 0.2))}>
            Zoom in
          </button>
          <button type="button" className="rounded border border-border px-2 py-1 text-xs" onClick={() => setZoom((value) => Math.max(0.6, value - 0.2))}>
            Zoom out
          </button>
          <button
            type="button"
            className="rounded border border-border px-2 py-1 text-xs"
            onClick={() => {
              setZoom(1);
              setPan({ x: 0, y: 0 });
            }}
          >
            Reset view
          </button>
        </div>
        {focusedCluster ? (
          <p className="mb-2 text-sm text-muted-foreground">
            Focused cluster {String(focusedCluster.name ?? focusedCluster.id)} ·{" "}
            <Link href={`/wallets/clusters/${String(focusedCluster.id)}`} className="text-primary">
              Open cluster detail
            </Link>
          </p>
        ) : null}
        {data.edges.length === 0 ? (
          <p className="text-sm text-muted-foreground">{data.empty_reason || "No wallet relationships persisted."}</p>
        ) : (
          <svg
            viewBox="0 0 420 360"
            className="h-auto w-full cursor-grab"
            role="img"
            aria-label="Wallet relationship graph"
            onMouseDown={(event) => setDrag({ x: event.clientX - pan.x, y: event.clientY - pan.y })}
            onMouseMove={(event) => {
              if (!drag) {
                return;
              }
              setPan({ x: event.clientX - drag.x, y: event.clientY - drag.y });
            }}
            onMouseUp={() => setDrag(null)}
            onMouseLeave={() => setDrag(null)}
          >
            <g transform={`translate(${pan.x} ${pan.y}) scale(${zoom})`}>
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
                    onClick={() => {
                      setSelected(edge);
                      setSelectedNode(null);
                    }}
                  />
                );
              })}
              {nodes.map((node) => {
                const point = positions.get(node.address);
                if (!point) {
                  return null;
                }
                const focused = focusedMembers.has(node.address);
                return (
                  <circle
                    key={node.id}
                    cx={point.x}
                    cy={point.y}
                    r={focused ? 7 : 5}
                    fill={focused ? "var(--chart-2)" : "var(--primary)"}
                    className="cursor-pointer"
                    onClick={(event) => {
                      event.stopPropagation();
                      setSelectedNode(node);
                      setSelected(null);
                    }}
                  />
                );
              })}
            </g>
          </svg>
        )}
        {error ? <p className="mt-2 text-sm text-destructive">{error}</p> : null}
      </div>
      <aside className="rounded border border-border bg-card p-4">
        <h2 className="text-sm font-medium">Inspector</h2>
        {selectedNode ? (
          <div className="mt-3 space-y-2 text-sm">
            <Link href={`/wallets/${selectedNode.chain}/${selectedNode.address}`} className="font-mono text-xs text-primary">
              {selectedNode.address}
            </Link>
            <p>{selectedNode.label || "unlabelled"} · reputation {selectedNode.reputation_score ?? "unavailable"}</p>
          </div>
        ) : selected ? (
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
          <p className="mt-2 text-sm text-muted-foreground">Select a node or edge to inspect provenance. Identity attribution remains false.</p>
        )}
        <h3 className="mt-4 text-sm font-medium">Clusters</h3>
        <ul className="mt-2 max-h-40 space-y-2 overflow-y-auto text-sm">
          {clusters.map((cluster) => (
            <li key={cluster.id}>
              <Link href={`/wallets/clusters?cluster=${cluster.id}`} className="text-primary">
                {cluster.name}
              </Link>{" "}
              · {cluster.confidence} · {cluster.member_count}
            </li>
          ))}
        </ul>
        <h3 className="mt-4 text-sm font-medium">Token links</h3>
        {tokenLinks.length === 0 ? (
          <p className="mt-2 text-sm text-muted-foreground">No persisted wallet-token links.</p>
        ) : (
          <ul className="mt-2 max-h-40 space-y-2 overflow-y-auto font-mono text-xs">
            {tokenLinks.slice(0, 20).map((link) => (
              <li key={`${link.wallet}-${link.mint}-${link.role}`}>
                <Link href={`/wallets/solana/${link.wallet}`} className="text-primary">
                  {shortAddress(link.wallet)}
                </Link>{" "}
                · {link.symbol || shortAddress(link.mint)} · {link.role} · {link.strength}
              </li>
            ))}
          </ul>
        )}
      </aside>
    </div>
  );
}
