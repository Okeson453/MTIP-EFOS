"use client";

import { useMemo, useState } from "react";
import { shortAddress, type WieCluster, type WieEdge, type WieGraph, type WieNode } from "@/lib/api";

type Props = {
  initialGraph: WieGraph;
  clusters: WieCluster[];
};

const FILTERS = [
  { id: "verified", label: "Verified" },
  { id: "probable", label: "Probable+" },
  { id: "weak", label: "All tiers" },
] as const;

const STRENGTH_RANK: Record<string, number> = { verified: 3, probable: 2, weak: 1 };

function layout(
  nodes: WieNode[],
  edges: WieEdge[],
): Record<string, { x: number; y: number }> {
  const positions: Record<string, { x: number; y: number }> = {};
  if (nodes.length === 0) {
    return positions;
  }
  const degree: Record<string, number> = {};
  for (const node of nodes) {
    degree[node.address] = 0;
  }
  for (const edge of edges) {
    degree[edge.source] = (degree[edge.source] ?? 0) + 1;
    degree[edge.target] = (degree[edge.target] ?? 0) + 1;
  }
  const ordered = [...nodes].sort(
    (left, right) => (degree[right.address] ?? 0) - (degree[left.address] ?? 0),
  );
  const hub = ordered[0];
  positions[hub.address] = { x: 320, y: 250 };
  const ring = ordered.slice(1);
  const innerCount = Math.min(ring.length, 18);
  ring.forEach((node, index) => {
    const inner = index < innerCount;
    const ringIndex = inner ? index : index - innerCount;
    const ringSize = inner ? innerCount : Math.max(ring.length - innerCount, 1);
    const angle = (Math.PI * 2 * ringIndex) / ringSize - Math.PI / 2;
    const radiusX = inner ? 130 : 230;
    const radiusY = inner ? 100 : 175;
    positions[node.address] = {
      x: 320 + Math.cos(angle) * radiusX,
      y: 250 + Math.sin(angle) * radiusY,
    };
  });
  return positions;
}

function edgeColor(strength: string): string {
  if (strength === "verified") return "#3dd68c";
  if (strength === "probable") return "#f5c542";
  return "#8b9bb4";
}

export function RelationshipGraph({ initialGraph, clusters }: Props) {
  const [minStrength, setMinStrength] = useState<(typeof FILTERS)[number]["id"]>("weak");
  const [graph, setGraph] = useState(initialGraph);
  const [selectedNode, setSelectedNode] = useState<string | null>(null);
  const [selectedEdge, setSelectedEdge] = useState<WieEdge | null>(null);
  const [hoveredNode, setHoveredNode] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const visibleEdges = useMemo(
    () =>
      graph.edges.filter(
        (edge) => (STRENGTH_RANK[edge.strength] ?? 0) >= (STRENGTH_RANK[minStrength] ?? 0),
      ),
    [graph.edges, minStrength],
  );
  const visibleAddresses = useMemo(() => {
    const addresses = new Set<string>();
    for (const edge of visibleEdges) {
      addresses.add(edge.source);
      addresses.add(edge.target);
    }
    return addresses;
  }, [visibleEdges]);
  const visibleNodes = graph.nodes.filter((node) => visibleAddresses.has(node.address));
  const positions = layout(visibleNodes, visibleEdges);
  const selected = graph.nodes.find((node) => node.address === selectedNode) ?? null;
  const showAllLabels = visibleNodes.length <= 20;

  async function applyFilter(next: (typeof FILTERS)[number]["id"]) {
    setMinStrength(next);
    setSelectedEdge(null);
    setLoading(true);
    try {
      const base =
        typeof window === "undefined"
          ? ""
          : process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
      const response = await fetch(
        `${base}/api/v1/wie/graph?min_strength=${encodeURIComponent(next)}&limit=180`,
        { cache: "no-store" },
      );
      if (!response.ok) {
        throw new Error(`graph filter failed with ${response.status}`);
      }
      const payload = (await response.json()) as WieGraph;
      setGraph(payload);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to filter graph");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        {FILTERS.map((filter) => (
          <button
            key={filter.id}
            type="button"
            onClick={() => {
              void applyFilter(filter.id);
            }}
            className={`rounded border px-3 py-1 font-mono text-xs ${
              minStrength === filter.id
                ? "border-terminal-accent text-terminal-accent"
                : "border-terminal-line text-terminal-muted"
            }`}
          >
            {filter.label}
          </button>
        ))}
        <p className="font-mono text-xs text-terminal-muted">
          {visibleNodes.length} nodes · {visibleEdges.length} edges · identity attribution off
          {graph.truncated ? ` · showing ${graph.count} of ${graph.matched}` : ""}
          {loading ? " · updating" : ""}
        </p>
      </div>
      {error ? <p className="text-sm text-terminal-muted">{error}</p> : null}
      {visibleEdges.length === 0 ? (
        <p className="rounded border border-terminal-line bg-terminal-panel p-4 text-sm text-terminal-muted">
          {graph.empty_reason || "No wallet relationships match the current confidence filter."}
        </p>
      ) : (
        <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_22rem]">
          <div className="overflow-hidden rounded border border-terminal-line bg-terminal-panel">
            <svg
              viewBox="0 0 640 520"
              className="h-[520px] w-full"
              role="img"
              aria-label="Wallet relationship graph"
            >
              {visibleEdges.map((edge) => {
                const source = positions[edge.source];
                const target = positions[edge.target];
                if (!source || !target) return null;
                const active =
                  selectedNode === edge.source ||
                  selectedNode === edge.target ||
                  selectedEdge?.id === edge.id;
                return (
                  <g key={edge.id}>
                    <line
                      x1={source.x}
                      y1={source.y}
                      x2={target.x}
                      y2={target.y}
                      stroke="transparent"
                      strokeWidth={10}
                      onClick={() => {
                        setSelectedEdge(edge);
                        setSelectedNode(null);
                      }}
                    />
                    <line
                      x1={source.x}
                      y1={source.y}
                      x2={target.x}
                      y2={target.y}
                      stroke={edgeColor(edge.strength)}
                      strokeWidth={active ? 2.8 : 1.6}
                      opacity={selectedNode && !active ? 0.18 : 0.9}
                      pointerEvents="none"
                    />
                  </g>
                );
              })}
              {visibleNodes.map((node) => {
                const point = positions[node.address];
                if (!point) return null;
                const active = selectedNode === node.address;
                const labeled =
                  showAllLabels ||
                  active ||
                  hoveredNode === node.address ||
                  selectedEdge?.source === node.address ||
                  selectedEdge?.target === node.address;
                return (
                  <g
                    key={node.address}
                    onClick={() => {
                      setSelectedNode(node.address);
                      setSelectedEdge(null);
                    }}
                    onMouseEnter={() => setHoveredNode(node.address)}
                    onMouseLeave={() => setHoveredNode(null)}
                    className="cursor-pointer"
                  >
                    <circle
                      cx={point.x}
                      cy={point.y}
                      r={active ? 9 : 6}
                      fill={active ? "#7dd3fc" : "#1f2a37"}
                      stroke="#7dd3fc"
                    />
                    {labeled ? (
                      <text
                        x={point.x}
                        y={point.y - 12}
                        textAnchor="middle"
                        fill="#e6edf5"
                        fontSize="10"
                        fontFamily="IBM Plex Sans, sans-serif"
                      >
                        {shortAddress(node.address)}
                      </text>
                    ) : null}
                  </g>
                );
              })}
            </svg>
          </div>
          <aside className="space-y-3 overflow-hidden rounded border border-terminal-line bg-terminal-panel p-4 text-sm">
            {selectedEdge ? (
              <div>
                <p className="font-mono text-xs uppercase text-terminal-accent">Selected edge</p>
                <p className="mt-2 break-all font-mono text-xs">
                  {selectedEdge.source} → {selectedEdge.target}
                </p>
                <p className="mt-1">
                  {selectedEdge.relationship_type} · {selectedEdge.strength}
                </p>
                <pre className="mt-2 max-h-80 overflow-auto whitespace-pre-wrap break-all font-mono text-[11px] text-terminal-muted">
                  {JSON.stringify(selectedEdge.evidence, null, 2)}
                </pre>
              </div>
            ) : selected ? (
              <div>
                <p className="font-mono text-xs uppercase text-terminal-accent">Selected wallet</p>
                <p className="mt-2 break-all font-mono text-xs" title={selected.address}>
                  {selected.address}
                </p>
                <p className="mt-1">Reputation {selected.reputation_score ?? "unscored"}</p>
                <p className="mt-1 text-terminal-muted">
                  {(selected.classifications || []).join(", ") || "no HTIS classifications"}
                </p>
                <p className="mt-2 font-mono text-[11px] text-terminal-muted">
                  On-chain correlation only. No real-world identity is claimed.
                </p>
              </div>
            ) : (
              <p className="text-terminal-muted">
                Select a node or edge to inspect stored evidence. Labels appear on hover or
                selection.
              </p>
            )}
          </aside>
        </div>
      )}
      <div className="overflow-x-auto rounded border border-terminal-line bg-terminal-panel">
        <table className="terminal-table w-full text-left text-sm">
          <thead className="font-mono text-xs uppercase text-terminal-muted">
            <tr>
              <th className="px-4 py-3">Cluster</th>
              <th>Type</th>
              <th>Confidence</th>
              <th>Members</th>
              <th>Method</th>
            </tr>
          </thead>
          <tbody>
            {clusters
              .filter(
                (cluster) =>
                  (STRENGTH_RANK[cluster.confidence] ?? 0) >= (STRENGTH_RANK[minStrength] ?? 0),
              )
              .map((cluster) => (
                <tr key={cluster.id} className="border-t border-terminal-line">
                  <td className="px-4 py-2 font-mono text-xs">{cluster.name}</td>
                  <td>{cluster.cluster_type}</td>
                  <td>{cluster.confidence}</td>
                  <td className="font-mono">{cluster.member_count}</td>
                  <td className="text-terminal-muted">{cluster.method}</td>
                </tr>
              ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
