"use client";

import { KeyboardEvent, useMemo, useState } from "react";
import { Loader2, MessageSquarePlus, Send, Sparkles } from "lucide-react";
import type { TableSummary } from "@/types/datapilot";

interface QuestionPanelProps {
  connected: boolean;
  loading: boolean;
  tables: TableSummary[];
  onAsk: (question: string, maxRows: number) => Promise<void>;
}

export function QuestionPanel({
  connected,
  loading,
  tables,
  onAsk,
}: QuestionPanelProps) {
  const [question, setQuestion] = useState("");
  const [maxRows, setMaxRows] = useState(100);

  // Build prompt suggestions dynamically from discovered tables (never hardcoded)
  const suggestions = useMemo(() => {
    if (!tables.length) return [];
    const first = tables[0];
    const items = [
      `How many rows are in ${first.schema_name}.${first.table_name}?`,
      `Show the key breakdown in ${first.schema_name}.${first.table_name}`,
    ];
    if (tables.length > 1) {
      const second = tables[1];
      items.push(
        `Compare metrics across ${first.table_name} and ${second.table_name}`,
      );
    }
    return items;
  }, [tables]);

  const submit = async () => {
    const trimmed = question.trim();
    if (!trimmed || !connected || loading) return;
    await onAsk(trimmed, maxRows);
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      void submit();
    }
  };

  return (
    <div className="flex h-full flex-col rounded-2xl border border-blue-100 bg-white shadow-sm">
      <div className="flex items-center justify-between border-b border-blue-100 bg-blue-50/60 px-4 py-2.5 rounded-t-2xl">
        <div className="flex items-center gap-2">
          <MessageSquarePlus className="h-4 w-4 text-blue-600" />
          <h3 className="text-sm font-semibold text-slate-900">Ask Question</h3>
        </div>
        <div className="flex items-center gap-2 text-xs text-slate-600">
          <label htmlFor="max-rows-select" className="text-[11px] text-slate-500">
            Row cap:
          </label>
          <select
            id="max-rows-select"
            value={maxRows}
            onChange={(e) => setMaxRows(Number(e.target.value))}
            className="rounded-md border border-blue-200 bg-white px-2 py-0.5 text-xs text-slate-700 focus:border-blue-500 focus:outline-none"
          >
            <option value={50}>50</option>
            <option value={100}>100</option>
            <option value={250}>250</option>
            <option value={500}>500</option>
          </select>
        </div>
      </div>

      <div className="flex flex-1 flex-col gap-3 p-4">
        <textarea
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={!connected || loading}
          placeholder={
            connected
              ? "Ask a natural-language question about your connected database... (Ctrl+Enter to run)"
              : "Connect a database above before asking questions."
          }
          rows={4}
          className="w-full flex-1 resize-none rounded-xl border border-blue-200 bg-slate-50/40 p-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-100 disabled:cursor-not-allowed disabled:bg-slate-100"
        />

        {suggestions.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="inline-flex items-center gap-1 text-[11px] font-medium text-blue-700">
              <Sparkles className="h-3 w-3" />
              Try:
            </span>
            {suggestions.map((text) => (
              <button
                key={text}
                type="button"
                disabled={loading}
                onClick={() => setQuestion(text)}
                className="rounded-full border border-blue-200 bg-blue-50/70 px-2.5 py-1 text-[11px] text-blue-800 transition hover:bg-blue-100 disabled:opacity-50"
              >
                {text}
              </button>
            ))}
          </div>
        )}

        <div className="flex items-center justify-between pt-1">
          <span className="text-[11px] text-slate-400">
            Read-only AST validated · Powered by LangGraph + MCP
          </span>
          <button
            type="button"
            disabled={!connected || loading || !question.trim()}
            onClick={() => void submit()}
            className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-slate-200 disabled:text-slate-500"
          >
            {loading ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Analyzing...
              </>
            ) : (
              <>
                <Send className="h-3.5 w-3.5" />
                Run Analysis
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
}
