"use client";

import { useEffect, useState } from "react";
import { fetchHealth, type HealthResponse } from "@/lib/api";

// ── Status Badge ──────────────────────────────────────────────────────────────
function StatusBadge({ ok }: { ok: boolean | null }) {
  if (ok === null)
    return (
      <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold"
            style={{ background: "rgba(61,96,128,0.2)", border: "1px solid rgba(61,96,128,0.4)", color: "var(--text-muted)" }}>
        <span className="w-2 h-2 rounded-full bg-current animate-pulse" />
        Checking…
      </span>
    );
  return ok ? (
    <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold"
          style={{ background: "rgba(0,230,118,0.1)", border: "1px solid rgba(0,230,118,0.3)", color: "var(--risk-low)" }}>
      <span className="live-dot" />
      Connected
    </span>
  ) : (
    <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold"
          style={{ background: "rgba(255,23,68,0.1)", border: "1px solid rgba(255,23,68,0.3)", color: "var(--risk-critical)" }}>
      <span className="w-2 h-2 rounded-full bg-current" />
      Offline
    </span>
  );
}

// ── Detail Row ────────────────────────────────────────────────────────────────
function DetailRow({ label, value, ok }: { label: string; value: string; ok?: boolean }) {
  return (
    <div className="flex items-center justify-between py-2.5"
         style={{ borderBottom: "1px solid rgba(0,200,255,0.08)" }}>
      <span style={{ color: "var(--text-secondary)", fontSize: 13 }}>{label}</span>
      <span className={`font-mono text-sm font-semibold ${
        ok === true  ? "text-risk-low" :
        ok === false ? "text-risk-critical" :
        "text-accent-cyan"
      }`} style={{ color: ok === true ? "var(--risk-low)" : ok === false ? "var(--risk-critical)" : "var(--accent-cyan)" }}>
        {value}
      </span>
    </div>
  );
}

// ── Phase Pill ────────────────────────────────────────────────────────────────
function PhasePill({ phase, label, done }: { phase: number; label: string; done: boolean }) {
  return (
    <div className="flex items-center gap-3 px-4 py-3 rounded-xl"
         style={{
           background: done ? "rgba(0,200,255,0.06)" : "rgba(61,96,128,0.08)",
           border: `1px solid ${done ? "rgba(0,200,255,0.2)" : "rgba(61,96,128,0.2)"}`,
         }}>
      <div className="w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold flex-shrink-0"
           style={{
             background: done ? "linear-gradient(135deg,#00c8ff,#7b2fff)" : "rgba(61,96,128,0.3)",
             color: done ? "#fff" : "var(--text-muted)",
           }}>
        {done ? "✓" : phase}
      </div>
      <span className="text-sm" style={{ color: done ? "var(--text-primary)" : "var(--text-muted)" }}>
        {label}
      </span>
    </div>
  );
}

// ── Page ─────────────────────────────────────────────────────────────────────
export default function Home() {
  const [health, setHealth]     = useState<HealthResponse | null>(null);
  const [error,  setError]      = useState<string | null>(null);
  const [loading, setLoading]   = useState(true);
  const [lastChecked, setLastChecked] = useState<string>("");

  const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

  async function checkHealth() {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchHealth();
      setHealth(data);
      setLastChecked(new Date().toLocaleTimeString());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unknown error");
      setHealth(null);
      setLastChecked(new Date().toLocaleTimeString());
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    checkHealth();
    // Re-check every 30s to surface keep-alive status
    const interval = setInterval(checkHealth, 30_000);
    return () => clearInterval(interval);
  }, []);

  const isConnected = !loading && !error && health?.status === "ok";

  return (
    <main className="min-h-screen flex flex-col items-center justify-center px-4 py-16"
          style={{ background: "var(--bg-primary)" }}>

      {/* ── Hero header ──────────────────────────────────────────────────── */}
      <div className="mb-12 text-center">
        <div className="mx-auto mb-6 w-16 h-16 rounded-2xl flex items-center justify-center text-3xl"
             style={{ background: "linear-gradient(135deg,#00c8ff,#7b2fff)", boxShadow: "var(--glow-cyan)" }}>
          🛡️
        </div>
        <h1 className="text-4xl font-extrabold mb-2 gradient-text">Mule Shield</h1>
        <p className="text-sm uppercase tracking-widest" style={{ color: "var(--text-secondary)" }}>
          Real-Time AML · GNN Detection Engine
        </p>
      </div>

      {/* ── Backend connectivity card ─────────────────────────────────────── */}
      <div className="card w-full max-w-md p-6 mb-6">
        <div className="flex items-center justify-between mb-5">
          <h2 className="text-xs font-bold uppercase tracking-widest" style={{ color: "var(--accent-cyan)" }}>
            Backend Connectivity
          </h2>
          <StatusBadge ok={loading ? null : isConnected} />
        </div>

        {/* Details */}
        {isConnected && health ? (
          <div>
            <DetailRow label="Status"        value={health.status}          ok={health.status === "ok"} />
            <DetailRow label="Service"       value={health.service} />
            <DetailRow label="Version"       value={health.version} />
            <DetailRow label="Model Loaded"  value={health.model_loaded ? "Yes" : "No"}  ok={health.model_loaded} />
            <DetailRow label="Graph Nodes"   value={String(health.graph_nodes)} />
            <DetailRow label="DB Configured" value={health.db_configured ? "Yes" : "No"} ok={health.db_configured} />
          </div>
        ) : error ? (
          <div className="rounded-lg px-4 py-3 text-sm" style={{ background: "rgba(255,23,68,0.06)", border: "1px solid rgba(255,23,68,0.2)", color: "var(--risk-critical)" }}>
            <div className="font-semibold mb-1">Connection failed</div>
            <div className="font-mono text-xs opacity-80">{error}</div>
            <div className="mt-2 text-xs" style={{ color: "var(--text-muted)" }}>
              Make sure the backend is running at <code className="font-mono">{apiUrl}</code>
            </div>
          </div>
        ) : (
          <div className="h-24 flex items-center justify-center">
            <div className="w-6 h-6 rounded-full border-2 border-t-transparent animate-spin"
                 style={{ borderColor: "var(--accent-cyan)", borderTopColor: "transparent" }} />
          </div>
        )}

        {/* Endpoint + last-checked */}
        <div className="mt-4 pt-4 flex items-center justify-between text-xs"
             style={{ borderTop: "1px solid rgba(0,200,255,0.08)", color: "var(--text-muted)" }}>
          <code className="font-mono truncate max-w-[60%]" style={{ color: "var(--text-secondary)" }}>
            {apiUrl}/health
          </code>
          <div className="flex items-center gap-2">
            {lastChecked && <span>{lastChecked}</span>}
            <button
              id="recheck-btn"
              onClick={checkHealth}
              disabled={loading}
              className="px-2.5 py-1 rounded-md text-xs font-semibold transition-all disabled:opacity-40"
              style={{ background: "rgba(0,200,255,0.1)", border: "1px solid rgba(0,200,255,0.2)", color: "var(--accent-cyan)" }}>
              {loading ? "…" : "↻ Re-check"}
            </button>
          </div>
        </div>
      </div>

      {/* ── Build phase progress ──────────────────────────────────────────── */}
      <div className="card w-full max-w-md p-6 mb-6">
        <h2 className="text-xs font-bold uppercase tracking-widest mb-4" style={{ color: "var(--accent-cyan)" }}>
          Build Progress
        </h2>
        <div className="flex flex-col gap-2">
          <PhasePill phase={1} label="Repo scaffold — monorepo, configs, DB models"  done />
          <PhasePill phase={2} label="Backend skeleton — mock API + WebSocket"        done={false} />
          <PhasePill phase={3} label="IBM-AML data pipeline + GNN training"          done={false} />
          <PhasePill phase={4} label="Real GNN inference + GNNExplainer"             done={false} />
          <PhasePill phase={5} label="Full Next.js UI — graph, alerts, case detail"  done={false} />
          <PhasePill phase={6} label="Synthetic attack generator"                    done={false} />
          <PhasePill phase={7} label="Polish + end-to-end deploy verification"       done={false} />
        </div>
      </div>

      {/* ── Quick links ──────────────────────────────────────────────────── */}
      <div className="flex flex-wrap gap-3 justify-center">
        <a href={`${apiUrl}/docs`} target="_blank" rel="noopener noreferrer"
           id="link-swagger"
           className="btn-primary px-4 py-2 rounded-lg text-sm no-underline"
           style={{ background: "linear-gradient(135deg,#00c8ff,#7b2fff)", color: "#fff", fontWeight: 600 }}>
          API Docs (Swagger) ↗
        </a>
        <a href={`${apiUrl}`} target="_blank" rel="noopener noreferrer"
           id="link-backend-ui"
           className="px-4 py-2 rounded-lg text-sm no-underline font-semibold transition-all"
           style={{ background: "transparent", border: "1px solid rgba(0,200,255,0.25)", color: "var(--text-secondary)" }}>
          Backend Demo UI ↗
        </a>
      </div>

      <p className="mt-10 text-xs text-center" style={{ color: "var(--text-muted)" }}>
        Full dashboard UI launches in Phase 5 · Smart India Hackathon 2024
      </p>
    </main>
  );
}
