"use client";

import { useState } from "react";

export type ChartPoint = {
  label: string;
  value: number | null;
  state?: string;
};

export function SignalChart({
  title,
  points,
  color = "var(--chart-1)",
}: {
  title: string;
  points: ChartPoint[];
  color?: string;
}) {
  const [hover, setHover] = useState<ChartPoint | null>(null);
  const numeric = points.filter((point) => point.value !== null && Number.isFinite(point.value));
  const max = Math.max(...numeric.map((point) => Math.abs(point.value ?? 0)), 1);

  return (
    <section className="rounded border border-border bg-card p-4">
      <h2 className="text-sm font-medium">{title}</h2>
      {numeric.length === 0 ? (
        <p className="mt-2 text-sm text-muted-foreground">No persisted numeric series is available for this chart.</p>
      ) : (
        <svg viewBox="0 0 360 140" className="mt-3 h-36 w-full" role="img" aria-label={title}>
          {points.map((point, index) => {
            const width = 360 / Math.max(points.length, 1);
            const magnitude = point.value === null ? 0 : Math.abs(point.value) / max;
            const height = point.value === null ? 4 : Math.max(4, magnitude * 100);
            const x = index * width + 8;
            const y = 120 - height;
            return (
              <g key={point.label} onMouseEnter={() => setHover(point)} onMouseLeave={() => setHover(null)}>
                <rect x={x} y={y} width={Math.max(8, width - 12)} height={height} fill={point.value === null ? "var(--muted)" : color} />
                <text x={x} y={134} fill="var(--muted-foreground)" fontSize="8">
                  {point.label.slice(0, 10)}
                </text>
              </g>
            );
          })}
        </svg>
      )}
      <p className="mt-2 font-mono text-xs text-muted-foreground">
        {hover ? `${hover.label}: ${hover.value === null ? hover.state || "unavailable" : hover.value}` : "Hover a bar for the persisted value."}
      </p>
    </section>
  );
}
