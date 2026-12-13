"use client";

import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { BarChart3 } from "lucide-react";
import type { InsightDiagramPanelData } from "@/types/datapilot";

const BLUE_PALETTE = [
  "#2563eb",
  "#3b82f6",
  "#0284c7",
  "#1d4ed8",
  "#60a5fa",
  "#38bdf8",
  "#1e40af",
];

interface ChartPanelProps {
  chartPanel: InsightDiagramPanelData | null;
  loading: boolean;
}

function toNumericData(
  rows: Record<string, unknown>[],
  yKeys: string[],
): Record<string, unknown>[] {
  return rows.map((row) => {
    const next: Record<string, unknown> = { ...row };
    for (const key of yKeys) {
      const raw = row[key];
      if (typeof raw === "string" && raw.trim() !== "" && !Number.isNaN(Number(raw))) {
        next[key] = Number(raw);
      }
    }
    return next;
  });
}

export function ChartPanel({ chartPanel, loading }: ChartPanelProps) {
  const chartType = chartPanel?.chart_type ?? "none";
  const xKey = chartPanel?.x_key ?? "";
  const yKeys = chartPanel?.y_keys ?? [];
  const data = chartPanel ? toNumericData(chartPanel.data, yKeys) : [];

  const renderChartBody = () => {
    if (loading) {
      return (
        <div className="flex h-full min-h-[220px] items-center justify-center text-xs text-blue-700">
          Preparing insight visualization...
        </div>
      );
    }

    if (!chartPanel || chartType === "none" || data.length === 0) {
      return (
        <div className="flex h-full min-h-[220px] flex-col items-center justify-center text-center text-slate-400">
          <BarChart3 className="mb-2 h-8 w-8 text-blue-200" />
          <p className="max-w-xs text-xs">
            {chartPanel?.reason ||
              "Interactive charts and insight diagrams will render here when supported by the query result."}
          </p>
        </div>
      );
    }

    if (chartType === "kpi") {
      const firstRow = data[0];
      const metricKeys = yKeys.length > 0 ? yKeys : Object.keys(firstRow).slice(0, 3);
      return (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {metricKeys.map((key) => (
            <div
              key={key}
              className="rounded-xl border border-blue-200 bg-gradient-to-br from-blue-50 to-white p-4"
            >
              <div className="text-xs font-medium uppercase tracking-wide text-blue-700">
                {key.replace(/_/g, " ")}
              </div>
              <div className="mt-1 text-2xl font-bold text-slate-900">
                {firstRow[key] !== null && firstRow[key] !== undefined
                  ? String(firstRow[key])
                  : "—"}
              </div>
            </div>
          ))}
        </div>
      );
    }

    if (chartType === "table" || ((chartType === "bar" || chartType === "line" || chartType === "area" || chartType === "pie") && (!xKey || yKeys.length === 0))) {
      const cols = Object.keys(data[0]);
      return (
        <div className="overflow-auto rounded-xl border border-blue-100">
          <table className="min-w-full divide-y divide-blue-100 text-left text-xs">
            <thead className="bg-blue-50 text-blue-900">
              <tr>
                {cols.map((col) => (
                  <th key={col} className="whitespace-nowrap px-3 py-2 font-semibold">
                    {col}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.slice(0, 50).map((row, idx) => (
                <tr key={idx} className="hover:bg-blue-50/40">
                  {cols.map((col) => (
                    <td key={col} className="whitespace-nowrap px-3 py-1.5 text-slate-700">
                      {String(row[col] ?? "")}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    }

    if (chartType === "bar") {
      return (
        <div className="h-[240px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} margin={{ top: 10, right: 16, left: 0, bottom: 16 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey={xKey} tick={{ fontSize: 11, fill: "#334155" }} />
              <YAxis tick={{ fontSize: 11, fill: "#334155" }} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              {yKeys.map((key, idx) => (
                <Bar
                  key={key}
                  dataKey={key}
                  fill={BLUE_PALETTE[idx % BLUE_PALETTE.length]}
                  radius={[6, 6, 0, 0]}
                />
              ))}
            </BarChart>
          </ResponsiveContainer>
        </div>
      );
    }

    if (chartType === "line") {
      return (
        <div className="h-[240px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data} margin={{ top: 10, right: 16, left: 0, bottom: 16 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey={xKey} tick={{ fontSize: 11, fill: "#334155" }} />
              <YAxis tick={{ fontSize: 11, fill: "#334155" }} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              {yKeys.map((key, idx) => (
                <Line
                  key={key}
                  type="monotone"
                  dataKey={key}
                  stroke={BLUE_PALETTE[idx % BLUE_PALETTE.length]}
                  strokeWidth={2.5}
                  dot={{ r: 3 }}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      );
    }

    if (chartType === "area") {
      return (
        <div className="h-[240px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={data} margin={{ top: 10, right: 16, left: 0, bottom: 16 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey={xKey} tick={{ fontSize: 11, fill: "#334155" }} />
              <YAxis tick={{ fontSize: 11, fill: "#334155" }} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              {yKeys.map((key, idx) => (
                <Area
                  key={key}
                  type="monotone"
                  dataKey={key}
                  stroke={BLUE_PALETTE[idx % BLUE_PALETTE.length]}
                  fill={BLUE_PALETTE[idx % BLUE_PALETTE.length]}
                  fillOpacity={0.2}
                />
              ))}
            </AreaChart>
          </ResponsiveContainer>
        </div>
      );
    }

    // Pie chart
    const metricKey = yKeys[0];
    return (
      <div className="h-[240px] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={data}
              dataKey={metricKey}
              nameKey={xKey}
              cx="50%"
              cy="50%"
              outerRadius={82}
              label
            >
              {data.map((_, idx) => (
                <Cell key={idx} fill={BLUE_PALETTE[idx % BLUE_PALETTE.length]} />
              ))}
            </Pie>
            <Tooltip />
            <Legend wrapperStyle={{ fontSize: 11 }} />
          </PieChart>
        </ResponsiveContainer>
      </div>
    );
  };

  return (
    <div className="flex h-full flex-col rounded-2xl border border-blue-100 bg-white shadow-sm">
      <div className="flex items-center justify-between border-b border-blue-100 bg-blue-50/60 px-4 py-2.5 rounded-t-2xl">
        <div className="flex items-center gap-2">
          <BarChart3 className="h-4 w-4 text-blue-600" />
          <h3 className="text-sm font-semibold text-slate-900">
            {chartPanel?.title || "Insight Diagram & Charts"}
          </h3>
        </div>
        {chartPanel && chartPanel.chart_type !== "none" && (
          <span className="rounded-full bg-blue-100 px-2.5 py-0.5 text-[11px] font-medium uppercase text-blue-800">
            {chartPanel.chart_type}
          </span>
        )}
      </div>

      <div className="flex-1 overflow-auto p-4">
        {chartPanel?.subtitle && (
          <p className="mb-2 text-xs text-slate-500">{chartPanel.subtitle}</p>
        )}
        {renderChartBody()}
      </div>
    </div>
  );
}
