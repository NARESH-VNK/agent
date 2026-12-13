"use client";

import { useState } from "react";
import {
  CheckCircle2,
  Database,
  Eye,
  EyeOff,
  Lock,
  RefreshCw,
  Server,
  Table2,
  Unplug,
} from "lucide-react";
import type { ConnectionStatusResponse, RelationalDBVariant } from "@/types/datapilot";

interface ProviderMeta {
  id: RelationalDBVariant;
  label: string;
  subtitle: string;
  placeholder: string;
}

const PROVIDERS: ProviderMeta[] = [
  {
    id: "supabase",
    label: "Supabase",
    subtitle: "Pooler (IPv4) or direct PostgreSQL",
    placeholder:
      "postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres",
  },
  {
    id: "postgresql",
    label: "PostgreSQL",
    subtitle: "Cloud-hosted or localhost",
    placeholder: "postgresql://<user>:<password>@<host>:5432/<database>",
  },
  {
    id: "mssql",
    label: "SQL Server",
    subtitle: "Cloud Azure SQL / MSSQL or localhost",
    placeholder: "mssql://<user>:<password>@<server>:1433/<database>",
  },
];

interface ConnectionBarProps {
  status: ConnectionStatusResponse | null;
  busy: boolean;
  error: string | null;
  onConnect: (url: string, variant: RelationalDBVariant) => Promise<void>;
  onRefresh: () => Promise<void>;
  onDisconnect: () => Promise<void>;
}

export function ConnectionBar({
  status,
  busy,
  error,
  onConnect,
  onRefresh,
  onDisconnect,
}: ConnectionBarProps) {
  const [inputs, setInputs] = useState<Record<RelationalDBVariant, string>>({
    supabase: "",
    postgresql: "",
    mssql: "",
  });
  const [visibleMap, setVisibleMap] = useState<Record<RelationalDBVariant, boolean>>({
    supabase: false,
    postgresql: false,
    mssql: false,
  });
  const [showTables, setShowTables] = useState(false);

  const isConnected = Boolean(status?.connected && status.connection);
  const activeVariant = status?.connection?.variant ?? null;

  const handleSubmit = async (variant: RelationalDBVariant) => {
    const url = inputs[variant].trim();
    if (!url || busy || isConnected) return;
    await onConnect(url, variant);
  };

  return (
    <section className="rounded-2xl border border-blue-100 bg-white p-4 shadow-sm">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 text-white">
            <Database className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              Relational Database Connection
            </h2>
            <p className="text-xs text-slate-500">
              {isConnected
                ? "Active connection cached in memory. Other providers are locked until disconnected."
                : "Choose one provider and enter its connection string to validate and load tables."}
            </p>
          </div>
        </div>

        {isConnected && status?.connection && (
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setShowTables((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-blue-200 bg-blue-50 px-3 py-1.5 text-xs font-medium text-blue-700 transition hover:bg-blue-100"
            >
              <Table2 className="h-3.5 w-3.5" />
              {status.total_tables} Tables
              {status.total_views > 0 ? ` · ${status.total_views} Views` : ""}
            </button>
            <button
              type="button"
              onClick={() => void onRefresh()}
              disabled={busy}
              className="inline-flex items-center gap-1.5 rounded-lg border border-blue-200 bg-white px-3 py-1.5 text-xs font-medium text-blue-700 transition hover:bg-blue-50 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${busy ? "animate-spin" : ""}`} />
              Refresh Schema
            </button>
            <button
              type="button"
              onClick={() => void onDisconnect()}
              disabled={busy}
              className="inline-flex items-center gap-1.5 rounded-lg border border-red-200 bg-red-50 px-3 py-1.5 text-xs font-medium text-red-700 transition hover:bg-red-100 disabled:opacity-50"
            >
              <Unplug className="h-3.5 w-3.5" />
              Disconnect
            </button>
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
        {PROVIDERS.map((provider) => {
          const isActiveProvider = isConnected && activeVariant === provider.id;
          const isLockedOut = isConnected && activeVariant !== provider.id;

          return (
            <div
              key={provider.id}
              className={`rounded-xl border p-3 transition ${
                isActiveProvider
                  ? "border-blue-500 bg-blue-50/50 ring-1 ring-blue-200"
                  : isLockedOut
                    ? "border-slate-200 bg-slate-50/80 opacity-60"
                    : "border-blue-100 bg-white hover:border-blue-300"
              }`}
            >
              <div className="mb-2 flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Server
                    className={`h-4 w-4 ${
                      isActiveProvider ? "text-blue-600" : "text-slate-400"
                    }`}
                  />
                  <div>
                    <div className="text-sm font-semibold text-slate-900">
                      {provider.label}
                    </div>
                    <div className="text-[11px] text-slate-500">
                      {provider.subtitle}
                    </div>
                  </div>
                </div>

                {isActiveProvider && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-blue-600 px-2.5 py-0.5 text-[11px] font-medium text-white">
                    <CheckCircle2 className="h-3 w-3" />
                    Connected
                  </span>
                )}
                {isLockedOut && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-slate-200 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                    <Lock className="h-3 w-3" />
                    Disabled
                  </span>
                )}
              </div>

              {isActiveProvider && status?.connection ? (
                <div className="rounded-lg border border-blue-200 bg-white px-2.5 py-2 text-xs">
                  <div className="truncate font-mono text-[11px] text-slate-700">
                    {status.connection.redacted_url}
                  </div>
                  <div className="mt-1 flex items-center justify-between text-[11px] text-slate-500">
                    <span>Dialect: {status.connection.dialect}</span>
                    <span>Catalog v{status.connection.catalog_version}</span>
                  </div>
                </div>
              ) : (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    void handleSubmit(provider.id);
                  }}
                  className="flex flex-col gap-2"
                >
                  <div className="relative">
                    <input
                      type={visibleMap[provider.id] ? "text" : "password"}
                      value={inputs[provider.id]}
                      onChange={(e) =>
                        setInputs((prev) => ({
                          ...prev,
                          [provider.id]: e.target.value,
                        }))
                      }
                      disabled={isLockedOut || busy}
                      placeholder={
                        isLockedOut
                          ? "Disconnect active DB to use this option"
                          : provider.placeholder
                      }
                      className="w-full rounded-lg border border-blue-200 bg-white py-1.5 pl-2.5 pr-8 font-mono text-xs text-slate-800 placeholder:text-slate-400 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-100 disabled:cursor-not-allowed disabled:bg-slate-100"
                    />
                    <button
                      type="button"
                      disabled={isLockedOut || busy}
                      onClick={() =>
                        setVisibleMap((prev) => ({
                          ...prev,
                          [provider.id]: !prev[provider.id],
                        }))
                      }
                      aria-label="Toggle connection string visibility"
                      className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-blue-600 disabled:pointer-events-none"
                    >
                      {visibleMap[provider.id] ? (
                        <EyeOff className="h-3.5 w-3.5" />
                      ) : (
                        <Eye className="h-3.5 w-3.5" />
                      )}
                    </button>
                  </div>

                  <button
                    type="submit"
                    disabled={isLockedOut || busy || !inputs[provider.id].trim()}
                    className="w-full rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-slate-200 disabled:text-slate-500"
                  >
                    {busy ? "Connecting..." : `Connect ${provider.label}`}
                  </button>
                </form>
              )}
            </div>
          );
        })}
      </div>

      {error && (
        <div className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {error}
        </div>
      )}

      {showTables && isConnected && status && (
        <div className="mt-3 rounded-xl border border-blue-100 bg-blue-50/40 p-3">
          <div className="mb-2 flex items-center justify-between text-xs font-semibold text-blue-900">
            <span>Discovered Valid Tables ({status.tables.length})</span>
            <button
              type="button"
              onClick={() => setShowTables(false)}
              className="text-blue-600 hover:underline"
            >
              Hide
            </button>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {status.tables.map((t) => (
              <span
                key={`${t.schema_name}.${t.table_name}`}
                className="inline-flex items-center gap-1 rounded-md border border-blue-200 bg-white px-2 py-1 font-mono text-[11px] text-slate-700"
              >
                <span className="text-blue-600">{t.schema_name}.</span>
                {t.table_name}
                {t.estimated_rows !== null && (
                  <span className="text-slate-400">({t.estimated_rows})</span>
                )}
              </span>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
