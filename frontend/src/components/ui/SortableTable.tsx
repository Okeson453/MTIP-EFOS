"use client";

import { useMemo, useState } from "react";
import { paginate, sortRows, type SortDirection } from "@/lib/ui-logic";

export type Column<T> = {
  key: string;
  label: string;
  numeric?: boolean;
  value: (row: T) => string | number | null | undefined;
  render?: (row: T) => React.ReactNode;
};

export function SortableTable<T>({
  rows,
  columns,
  rowKey,
  pageSize = 25,
  empty,
}: {
  rows: T[];
  columns: Column<T>[];
  rowKey: (row: T) => string;
  pageSize?: number;
  empty?: string;
}) {
  const [sortKey, setSortKey] = useState(columns[0]?.key ?? "");
  const [direction, setDirection] = useState<SortDirection>("asc");
  const [page, setPage] = useState(1);

  const sorted = useMemo(() => {
    const keyed = rows.map((row) => {
      const column = columns.find((item) => item.key === sortKey);
      return { row, sortValue: column ? column.value(row) : null };
    });
    return sortRows(keyed, "sortValue", direction).map((item) => item.row);
  }, [columns, direction, rows, sortKey]);

  const pageData = paginate(sorted, page, pageSize);

  function toggle(key: string) {
    if (sortKey === key) {
      setDirection((current) => (current === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setDirection("asc");
    }
    setPage(1);
  }

  if (rows.length === 0) {
    return <p className="px-4 py-3 text-sm text-muted-foreground">{empty || "No rows."}</p>;
  }

  return (
    <div>
      <div className="overflow-x-auto">
        <table className="terminal-table">
          <thead>
            <tr>
              {columns.map((column) => (
                <th key={column.key} className={column.numeric ? "num" : undefined}>
                  <button type="button" className="font-mono text-xs uppercase" onClick={() => toggle(column.key)}>
                    {column.label}
                    {sortKey === column.key ? (direction === "asc" ? " ↑" : " ↓") : ""}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {pageData.rows.map((row) => (
              <tr key={rowKey(row)}>
                {columns.map((column) => (
                  <td key={column.key} className={column.numeric ? "num" : undefined}>
                    {column.render ? column.render(row) : String(column.value(row) ?? "unavailable")}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex items-center justify-between gap-2 px-4 py-3 text-xs text-muted-foreground">
        <span className="font-mono">
          {pageData.total} rows · page {pageData.page} of {pageData.pages}
        </span>
        <div className="flex gap-2">
          <button type="button" className="rounded border border-border px-2 py-1" disabled={pageData.page <= 1} onClick={() => setPage(pageData.page - 1)}>
            Previous
          </button>
          <button
            type="button"
            className="rounded border border-border px-2 py-1"
            disabled={pageData.page >= pageData.pages}
            onClick={() => setPage(pageData.page + 1)}
          >
            Next
          </button>
        </div>
      </div>
    </div>
  );
}
