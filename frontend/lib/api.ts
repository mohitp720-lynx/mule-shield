/**
 * lib/api.ts
 * ----------
 * Typed API client for the Mule Shield backend.
 *
 * In Phase 1 only fetchHealth() is implemented fully.
 * All other functions are typed stubs that will be filled in Phase 4/5.
 *
 * Usage:
 *   import { fetchHealth, fetchGraph } from "@/lib/api";
 *   const health = await fetchHealth();
 */

// ── Base URLs ─────────────────────────────────────────────────────────────────

export const API_URL: string =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export const WS_URL: string =
  process.env.NEXT_PUBLIC_WS_URL ?? "ws://localhost:8000/ws/stream";


// ── Types ─────────────────────────────────────────────────────────────────────

export interface HealthResponse {
  status:        "ok" | "error";
  service:       string;
  version:       string;
  model_loaded:  boolean;
  graph_nodes:   number;
  db_configured: boolean;
}

export interface GraphNode {
  node_id:     string;
  risk_score:  number;
  risk_level:  "low" | "medium" | "high" | "critical";
  patterns:    string[];
  out_degree:  number;
  in_degree:   number;
  tx_frequency: number;
  avg_amount:  number;
  jurisdiction: string;
}

export interface GraphEdge {
  id:        string;
  src:       string;
  tgt:       string;
  amount:    number;
  timestamp: number;
}

export interface Alert {
  id:         string;
  title:      string;
  severity:   "info" | "medium" | "high" | "critical";
  msg:        string;
  node_id:    string;
  score:      number;
  patterns:   string[];
  jurisdiction: string;
  ts:         string;
}

export interface GraphSnapshot {
  nodes:          GraphNode[];
  edges:          GraphEdge[];
  alerts:         Alert[];
  total_volume:   number;
  tx_count:       number;
  pattern_counts: Record<string, number>;
  model_metrics:  Record<string, number>;
}

export interface ExplanationResponse {
  node_id:        string;
  risk_score:     number;
  top_neighbors:  Array<{ node_id: string; weight: number; contribution: string }>;
  top_edges:      Array<{ edge_id: string; weight: number; amount: number }>;
  typology:       string;
  narrative:      string;
}


// ── Helpers ───────────────────────────────────────────────────────────────────

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${API_URL}${path}`;
  const res = await fetch(url, { ...init, cache: "no-store" });
  if (!res.ok) {
    throw new Error(`API ${path} returned ${res.status} ${res.statusText}`);
  }
  return res.json() as Promise<T>;
}


// ── Phase 1 — Implemented ─────────────────────────────────────────────────────

/** Health probe — called by the Phase 1 placeholder page. */
export async function fetchHealth(): Promise<HealthResponse> {
  return apiFetch<HealthResponse>("/health");
}


// ── Phase 2+ — Stubs (wired up in Phase 4 & 5) ───────────────────────────────

/** Full graph snapshot (nodes + edges + alerts + metrics). */
export async function fetchGraph(): Promise<GraphSnapshot> {
  return apiFetch<GraphSnapshot>("/api/graph");
}

/** Recent alerts list (last 30). */
export async function fetchAlerts(): Promise<{ alerts: Alert[] }> {
  return apiFetch<{ alerts: Alert[] }>("/api/alerts");
}

/** Account lookup by ID. */
export async function fetchAccount(id: string): Promise<GraphNode> {
  return apiFetch<GraphNode>(`/accounts/${id}`);
}

/** GNNExplainer explanation for a flagged account. */
export async function fetchExplanation(id: string): Promise<ExplanationResponse> {
  return apiFetch<ExplanationResponse>(`/explain/${id}`);
}

/** Inject a named attack typology into the live stream. */
export async function injectScenario(
  scenario: "smurfing" | "mule_chain" | "fan_out" | "fan_in" | "cycle" | "gather_scatter"
): Promise<{ injected_nodes: string[]; new_alerts: Alert[] }> {
  return apiFetch(`/api/inject/${scenario}`, { method: "POST" });
}

/** Create a WebSocket connection to the live transaction stream. */
export function createWebSocket(
  onMessage: (data: { type: "init" | "update"; data: GraphSnapshot }) => void,
  onClose?: () => void,
): WebSocket {
  const ws = new WebSocket(WS_URL);
  ws.onmessage = (event) => {
    try {
      const parsed = JSON.parse(event.data as string);
      onMessage(parsed);
    } catch {
      console.warn("[WS] Failed to parse message:", event.data);
    }
  };
  if (onClose) ws.onclose = onClose;
  return ws;
}
