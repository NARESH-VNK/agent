export type RelationalDBVariant = "supabase" | "postgresql" | "mssql";
export type SQLDialect = "postgres" | "tsql";
export type ChartType = "bar" | "line" | "area" | "pie" | "kpi" | "table" | "none";

export interface HealthResponse {
  status: "ok";
  app: string;
  version: string;
  environment: string;
  api_port: number;
  mcp_port: number;
  connection_cached: boolean;
  cached_variant: RelationalDBVariant | null;
  openai_configured: boolean;
}

export interface ConnectionSummary {
  connection_id: string;
  variant: RelationalDBVariant;
  dialect: SQLDialect;
  host: string;
  port: number;
  database: string;
  username: string;
  ssl_enabled: boolean;
  redacted_url: string;
  status: "connected" | "error";
  server_version: string | null;
  cached_at: string;
  last_tested_at: string;
  catalog_version: number;
  catalog_refreshed_at: string | null;
}

export interface SchemaInfo {
  schema_name: string;
  table_count: number | null;
  view_count: number | null;
}

export interface TableSummary {
  schema_name: string;
  table_name: string;
  table_type: "BASE TABLE" | "VIEW";
  estimated_rows: number | null;
  comment: string | null;
}

export interface ConnectionStatusResponse {
  connected: boolean;
  allowed_variants: RelationalDBVariant[];
  connection: ConnectionSummary | null;
  schemas: SchemaInfo[];
  total_tables: number;
  total_views: number;
  tables: TableSummary[];
}

export interface DisconnectResponse {
  disconnected: boolean;
  message: string;
}

export interface AnswerPanelData {
  answer: string;
  key_findings: string[];
  assumptions: string[];
  caveats: string[];
  citations: string[];
  clarification_question: string | null;
}

export interface SQLPanelData {
  sql_query: string | null;
  sql_explanation: string | null;
  dialect: SQLDialect;
  query_id: string | null;
  row_count: number;
  truncated: boolean;
  execution_ms: number | null;
  columns: string[];
  rows: Record<string, unknown>[];
}

export interface InsightDiagramPanelData {
  chart_type: ChartType;
  title: string | null;
  subtitle: string | null;
  x_key: string | null;
  y_keys: string[];
  series_label: string | null;
  data: Record<string, unknown>[];
  reason: string | null;
}

export interface AgentTraceItem {
  step: string;
  status: "completed" | "skipped" | "retry" | "failed";
  summary: string;
  tools_called: string[];
}

export interface AnalystQueryResponse {
  status: "completed" | "clarification_needed" | "rejected" | "failed";
  session_id: string;
  question: string;
  connection_id: string;
  database_variant: RelationalDBVariant;
  database_dialect: SQLDialect;
  catalog_version: number;
  answer_panel: AnswerPanelData;
  sql_panel: SQLPanelData;
  insight_diagram_panel: InsightDiagramPanelData;
  agent_trace: AgentTraceItem[];
  created_at: string;
}
