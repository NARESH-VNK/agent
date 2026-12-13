"use client";

import { useState } from "react";
import {
  AlertTriangle,
  Bot,
  ChevronDown,
  ChevronRight,
  HelpCircle,
  Info,
  ListChecks,
} from "lucide-react";
import type { AnalystQueryResponse } from "@/types/datapilot";

interface AnswerPanelProps {
  result: AnalystQueryResponse | null;
  loading: boolean;
  error: string | null;
}

export function AnswerPanel({ result, loading, error }: AnswerPanelProps) {
  const [showTrace, setShowTrace] = useState(false);

  return (
    <div className="flex h-full flex-col rounded-2xl border border-blue-100 bg-white shadow-sm">
      <div className="flex items-center justify-between border-b border-blue-100 bg-blue-50/60 px-4 py-2.5 rounded-t-2xl">
        <div className="flex items-center gap-2">
          <Bot className="h-4 w-4 text-blue-600" />
          <h3 className="text-sm font-semibold text-slate-900">AI Answer & Evidence</h3>
        </div>
        {result && (
          <span
            className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
              result.status === "completed"
                ? "bg-blue-100 text-blue-800"
                : result.status === "clarification_needed"
                  ? "bg-amber-100 text-amber-800"
                  : "bg-red-100 text-red-700"
            }`}
          >
            {result.status.replace("_", " ")}
          </span>
        )}
      </div>

      <div className="flex-1 overflow-y-auto p-4 text-sm">
        {loading ? (
          <div className="flex h-full min-h-[160px] flex-col items-center justify-center gap-2 text-blue-700">
            <div className="h-6 w-6 animate-spin rounded-full border-2 border-blue-200 border-t-blue-600" />
            <p className="text-xs font-medium">
              Agents are inspecting schema, validating SQL, and analyzing results...
            </p>
          </div>
        ) : error ? (
          <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700">
            {error}
          </div>
        ) : !result ? (
          <div className="flex h-full min-h-[160px] flex-col items-center justify-center text-center text-slate-400">
            <Bot className="mb-2 h-8 w-8 text-blue-200" />
            <p className="text-xs">
              Ask a question above to see the evidence-backed AI answer here.
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            {result.answer_panel.clarification_question && (
              <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                <HelpCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                <div>
                  <div className="font-semibold">Clarification Needed</div>
                  <p className="mt-0.5">{result.answer_panel.clarification_question}</p>
                </div>
              </div>
            )}

            <div className="leading-relaxed text-slate-800 whitespace-pre-wrap">
              {result.answer_panel.answer}
            </div>

            {result.answer_panel.key_findings.length > 0 && (
              <div className="rounded-xl border border-blue-100 bg-blue-50/40 p-3">
                <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-blue-900">
                  <ListChecks className="h-3.5 w-3.5 text-blue-600" />
                  Key Findings
                </div>
                <ul className="list-disc space-y-1 pl-4 text-xs text-slate-700">
                  {result.answer_panel.key_findings.map((finding, idx) => (
                    <li key={idx}>{finding}</li>
                  ))}
                </ul>
              </div>
            )}

            {result.answer_panel.assumptions.length > 0 && (
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs">
                <div className="mb-1 flex items-center gap-1.5 font-semibold text-slate-700">
                  <Info className="h-3.5 w-3.5 text-blue-600" />
                  Assumptions
                </div>
                <ul className="list-disc space-y-1 pl-4 text-slate-600">
                  {result.answer_panel.assumptions.map((item, idx) => (
                    <li key={idx}>{item}</li>
                  ))}
                </ul>
              </div>
            )}

            {result.answer_panel.caveats.length > 0 && (
              <div className="rounded-xl border border-amber-200 bg-amber-50/60 p-3 text-xs">
                <div className="mb-1 flex items-center gap-1.5 font-semibold text-amber-900">
                  <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
                  Caveats
                </div>
                <ul className="list-disc space-y-1 pl-4 text-amber-800">
                  {result.answer_panel.caveats.map((item, idx) => (
                    <li key={idx}>{item}</li>
                  ))}
                </ul>
              </div>
            )}

            {result.answer_panel.citations.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                <span className="font-semibold text-slate-500">Evidence:</span>
                {result.answer_panel.citations.map((cite, idx) => (
                  <span
                    key={idx}
                    className="rounded-md border border-blue-200 bg-blue-50 px-2 py-0.5 font-mono text-blue-800"
                  >
                    {cite}
                  </span>
                ))}
              </div>
            )}

            {result.agent_trace.length > 0 && (
              <div className="border-t border-slate-100 pt-2">
                <button
                  type="button"
                  onClick={() => setShowTrace((v) => !v)}
                  className="inline-flex items-center gap-1 text-xs font-medium text-blue-700 hover:underline"
                >
                  {showTrace ? (
                    <ChevronDown className="h-3.5 w-3.5" />
                  ) : (
                    <ChevronRight className="h-3.5 w-3.5" />
                  )}
                  Agent Execution Trace ({result.agent_trace.length} steps)
                </button>
                {showTrace && (
                  <div className="mt-2 space-y-1.5">
                    {result.agent_trace.map((step, idx) => (
                      <div
                        key={idx}
                        className="rounded-lg border border-blue-100 bg-slate-50 px-2.5 py-1.5 text-[11px]"
                      >
                        <div className="flex items-center justify-between font-semibold text-slate-800">
                          <span>{step.step}</span>
                          <span className="text-blue-600">{step.status}</span>
                        </div>
                        <div className="text-slate-600">{step.summary}</div>
                        {step.tools_called.length > 0 && (
                          <div className="mt-0.5 font-mono text-[10px] text-blue-700">
                            MCP tools: {step.tools_called.join(", ")}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
