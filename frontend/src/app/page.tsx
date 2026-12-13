"use client";

import { useEffect, useRef, useState } from "react";
import { Activity, Cpu, Database } from "lucide-react";
import { AnswerPanel } from "@/components/AnswerPanel";
import { ChartPanel } from "@/components/ChartPanel";
import { ConnectionBar } from "@/components/ConnectionBar";
import { QuestionPanel } from "@/components/QuestionPanel";
import { SqlPanel } from "@/components/SqlPanel";
import { ApiClientError, datapilotApi } from "@/lib/api";
import type {
  AnalystQueryResponse,
  ConnectionStatusResponse,
  HealthResponse,
  RelationalDBVariant,
} from "@/types/datapilot";

export default function HomePage() {
  const sessionIdRef = useRef<string>(
    typeof crypto !== "undefined" && crypto.randomUUID
      ? crypto.randomUUID()
      : `sess-${Date.now()}`,
  );

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [connStatus, setConnStatus] = useState<ConnectionStatusResponse | null>(null);
  const [connBusy, setConnBusy] = useState(false);
  const [connError, setConnError] = useState<string | null>(null);

  const [askLoading, setAskLoading] = useState(false);
  const [askError, setAskError] = useState<string | null>(null);
  const [analysisResult, setAnalysisResult] = useState<AnalystQueryResponse | null>(null);

  const loadInitialState = async () => {
    try {
      const [h, st] = await Promise.all([
        datapilotApi.getHealth(),
        datapilotApi.getConnectionStatus(),
      ]);
      setHealth(h);
      setConnStatus(st);
    } catch {
      setConnError("Cannot reach FastAPI backend on port 5000. Start python main.py first.");
    }
  };

  useEffect(() => {
    void loadInitialState();
  }, []);

  const handleConnect = async (url: string, variant: RelationalDBVariant) => {
    setConnBusy(true);
    setConnError(null);
    try {
      const next = await datapilotApi.connectDatabase(url, variant);
      setConnStatus(next);
      setAnalysisResult(null);
      setAskError(null);
    } catch (err) {
      setConnError(
        err instanceof ApiClientError ? err.message : "Failed to connect to database.",
      );
    } finally {
      setConnBusy(false);
    }
  };

  const handleRefresh = async () => {
    setConnBusy(true);
    setConnError(null);
    try {
      const next = await datapilotApi.refreshSchema();
      setConnStatus(next);
    } catch (err) {
      setConnError(
        err instanceof ApiClientError ? err.message : "Failed to refresh schema.",
      );
    } finally {
      setConnBusy(false);
    }
  };

  const handleDisconnect = async () => {
    setConnBusy(true);
    setConnError(null);
    try {
      await datapilotApi.disconnectDatabase();
      const next = await datapilotApi.getConnectionStatus();
      setConnStatus(next);
      setAnalysisResult(null);
      setAskError(null);
    } catch (err) {
      setConnError(
        err instanceof ApiClientError ? err.message : "Failed to disconnect database.",
      );
    } finally {
      setConnBusy(false);
    }
  };

  const handleAsk = async (question: string, maxRows: number) => {
    setAskLoading(true);
    setAskError(null);
    try {
      const res = await datapilotApi.askAnalyst(question, sessionIdRef.current, maxRows);
      setAnalysisResult(res);
    } catch (err) {
      setAskError(
        err instanceof ApiClientError ? err.message : "Analysis request failed.",
      );
    } finally {
      setAskLoading(false);
    }
  };

  const connected = Boolean(connStatus?.connected);

  return (
    <div className="flex min-h-screen flex-col bg-[#f5f9ff]">
      {/* Top White & Blue Header */}
      <header className="border-b border-blue-100 bg-white px-6 py-3 shadow-xs">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-600 text-white shadow-sm">
              <Database className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight text-slate-900">
                DataPilot AI
              </h1>
              <p className="text-xs text-slate-500">
                Dynamic Multi-Agent Relational Database Analyst
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-blue-200 bg-blue-50 px-3 py-1 font-medium text-blue-800">
              <Activity className="h-3.5 w-3.5 text-blue-600" />
              API :{health?.api_port ?? 5000} · MCP :{health?.mcp_port ?? 2000}
            </span>
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 font-medium ${
                health?.openai_configured
                  ? "border-blue-200 bg-blue-50 text-blue-800"
                  : "border-amber-200 bg-amber-50 text-amber-800"
              }`}
            >
              <Cpu className="h-3.5 w-3.5" />
              {health?.openai_configured ? "OpenAI Ready" : "OpenAI Key Needed"}
            </span>
          </div>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-7xl flex-1 flex-col gap-4 p-4 sm:p-6">
        {/* Connection String Selector (3 variants, mutual exclusion lock) */}
        <ConnectionBar
          status={connStatus}
          busy={connBusy}
          error={connError}
          onConnect={handleConnect}
          onRefresh={handleRefresh}
          onDisconnect={handleDisconnect}
        />

        {/* 4-Panel Split Grid: Left Top (Question), Right Top (SQL), Left Bottom (Answer), Right Bottom (Charts) */}
        <section className="grid flex-1 grid-cols-1 gap-4 lg:grid-cols-2 lg:grid-rows-[minmax(250px,auto)_minmax(340px,1fr)]">
          {/* Left Top: Input Question */}
          <QuestionPanel
            connected={connected}
            loading={askLoading}
            tables={connStatus?.tables ?? []}
            onAsk={handleAsk}
          />

          {/* Right Top: Generated SQL Query */}
          <SqlPanel
            sqlPanel={analysisResult?.sql_panel ?? null}
            loading={askLoading}
          />

          {/* Left Bottom: LLM Answer */}
          <AnswerPanel
            result={analysisResult}
            loading={askLoading}
            error={askError}
          />

          {/* Right Bottom: Insight Diagrams & Charts */}
          <ChartPanel
            chartPanel={analysisResult?.insight_diagram_panel ?? null}
            loading={askLoading}
          />
        </section>
      </main>
    </div>
  );
}
