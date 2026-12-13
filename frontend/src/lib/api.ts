import type {
  AnalystQueryResponse,
  ConnectionStatusResponse,
  DisconnectResponse,
  HealthResponse,
  RelationalDBVariant,
} from "@/types/datapilot";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/+$/, "") || "http://localhost:5000";

export class ApiClientError extends Error {
  status: number;
  errorCode: string;

  constructor(message: string, status: number, errorCode = "api_error") {
    super(message);
    this.status = status;
    this.errorCode = errorCode;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });

  const text = await res.text();
  let parsed: Record<string, unknown> = {};
  if (text) {
    try {
      parsed = JSON.parse(text) as Record<string, unknown>;
    } catch {
      parsed = {};
    }
  }

  if (!res.ok) {
    const detail =
      (typeof parsed.detail === "string" && parsed.detail) ||
      `Request failed with status ${res.status}`;
    const code =
      (typeof parsed.error_code === "string" && parsed.error_code) || "request_failed";
    throw new ApiClientError(detail, res.status, code);
  }

  return parsed as unknown as T;
}

export const datapilotApi = {
  getHealth(): Promise<HealthResponse> {
    return requestJson<HealthResponse>("/health");
  },

  getConnectionStatus(): Promise<ConnectionStatusResponse> {
    return requestJson<ConnectionStatusResponse>("/api/v1/relationdb/status");
  },

  connectDatabase(
    connectionUrl: string,
    variant: RelationalDBVariant,
  ): Promise<ConnectionStatusResponse> {
    return requestJson<ConnectionStatusResponse>("/api/v1/relationdb/connect", {
      method: "POST",
      body: JSON.stringify({
        connection_url: connectionUrl,
        variant,
        discover_schema: true,
      }),
    });
  },

  refreshSchema(): Promise<ConnectionStatusResponse> {
    return requestJson<ConnectionStatusResponse>("/api/v1/relationdb/refresh", {
      method: "POST",
    });
  },

  disconnectDatabase(): Promise<DisconnectResponse> {
    return requestJson<DisconnectResponse>("/api/v1/relationdb/connection", {
      method: "DELETE",
    });
  },

  askAnalyst(question: string, sessionId: string, maxRows = 100): Promise<AnalystQueryResponse> {
    return requestJson<AnalystQueryResponse>("/api/v1/analyst/ask", {
      method: "POST",
      body: JSON.stringify({
        question,
        session_id: sessionId,
        max_rows: maxRows,
      }),
    });
  },
};
