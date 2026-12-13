"use client";

import { useState } from "react";
import { Check, Code2, Copy, Table2 } from "lucide-react";
import type { SQLPanelData } from "@/types/datapilot";

interface SqlPanelProps {
  sqlPanel: SQLPanelData | null;
  loading: boolean;
}

export function SqlPanel({ sqlPanel, loading }: SqlPanelProps) {
  const [copied, setCopied] = useState(false);
  const [tab, setTab] = useState<"sql" | "rows">("sql");

  const handleCopy = async () => {
    if (!sqlPanel?.sql_query) return;
    await navigator.clipboard.writeText(sqlPanel.sql_query);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <div className="flex h-full flex-col rounded-2xl border border-blue-100 bg-white shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-blue-100 bg-blue-50/60 px-4 py-2.5 rounded-t-2xl">
        <div className="flex items-center gap-2">
          <Code2 className="h-4 w-4 text-blue-600" />
          <h3 className="text-sm font-semibold text-slate-900">Generated SQL Query</h3>
          {sqlPanel && (
            <span className="rounded-md bg-blue-600 px-2 py-0.5 text-[10px] font-semibold uppercase text-white">
              {sqlPanel.dialect}
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          {sqlPanel && (
            <>
              <button
                type="button"
                onClick={() => setTab("sql")}
                className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                  tab === "sql"
                    ? "bg-blue-600 text-white"
                    : "bg-white text-slate-600 hover:bg-blue-50"
                }`}
              >
                SQL
              </button>
              <button
                type="button"
                onClick={() => setTab("rows")}
                className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-medium transition ${
                  tab === "rows"
                    ? "bg-blue-600 text-white"
                    : "bg-white text-slate-600 hover:bg-blue-50"
                }`}
              >
                <Table2 className="h-3 w-3" />
                Rows ({sqlPanel.row_count})
              </button>
              {sqlPanel.sql_query && (
                <button
                  type="button"
                  onClick={() => void handleCopy()}
                  className="inline-flex items-center gap-1 rounded-md border border-blue-200 bg-white px-2 py-1 text-xs text-blue-700 hover:bg-blue-50"
                >
                  {copied ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
                  {copied ? "Copied" : "Copy"}
                </button>
              )}
            </>
          )}
        </div>
      </div>

      <div className="flex-1 overflow-auto p-4">
        {loading ? (
          <div className="flex h-full min-h-[160px] items-center justify-center text-xs text-blue-700">
            Generating & validating read-only SQL...
          </div>
        ) : !sqlPanel || !sqlPanel.sql_query ? (
          <div className="flex h-full min-h-[160px] flex-col items-center justify-center text-center text-slate-400">
            <Code2 className="mb-2 h-8 w-8 text-blue-200" />
            <p className="text-xs">
              The validated read-only SQL query executed by MCP will appear here.
            </p>
          </div>
        ) : tab === "sql" ? (
          <div className="space-y-3">
            <pre className="overflow-x-auto rounded-xl border border-blue-200 bg-slate-900 p-3.5 font-mono text-xs leading-relaxed text-blue-100">
              <code>{sqlPanel.sql_query}</code>
            </pre>

            {sqlPanel.sql_explanation && (
              <p className="text-xs text-slate-600">{sqlPanel.sql_explanation}</p>
            )}

            <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-500">
              <span>Rows: {sqlPanel.row_count}</span>
              {sqlPanel.execution_ms !== null && (
                <span>Execution: {sqlPanel.execution_ms} ms</span>
              )}
              {sqlPanel.truncated && (
                <span className="font-medium text-amber-700">Truncated to limit</span>
              )}
              {sqlPanel.query_id && (
                <span className="font-mono text-[10px] text-slate-400">
                  ID: {sqlPanel.query_id}
                </span>
              )}
            </div>
          </div>
        ) : sqlPanel.rows.length === 0 ? (
          <div className="flex h-full min-h-[140px] items-center justify-center text-xs text-slate-500">
            Query executed cleanly and returned 0 rows.
          </div>
        ) : (
          <div className="overflow-auto rounded-xl border border-blue-100">
            <table className="min-w-full divide-y divide-blue-100 text-left text-xs">
              <thead className="bg-blue-50 text-blue-900">
                <tr>
                  {sqlPanel.columns.map((col) => (
                    <th key={col} className="whitespace-nowrap px-3 py-2 font-semibold">
                      {col}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {sqlPanel.rows.map((row, rIdx) => (
                  <tr key={rIdx} className="hover:bg-blue-50/40">
                    {sqlPanel.columns.map((col) => (
                      <td key={col} className="whitespace-nowrap px-3 py-1.5 text-slate-700">
                        {row[col] === null || row[col] === undefined ? (
                          <span className="text-slate-400">null</span>
                        ) : (
                          String(row[col])
                        )}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
