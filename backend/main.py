"""
main.py
-------
FastAPI backend for the AML-GNN Engine (Mule Shield).

Endpoints
---------
GET  /                  Serve the frontend HTML
GET  /health            Health + readiness probe (used by Vercel frontend)
GET  /api/graph         Full graph snapshot (nodes, edges, alerts, metrics)
GET  /api/alerts        Recent alerts list
GET  /api/metrics       Model performance metrics
POST /api/transaction   Add a new transaction (optionally with new nodes)
POST /api/inject/{type} Inject a scenario: smurfing | mule_chain
POST /api/upload        Upload nodes.csv + edges.csv, retrain model
WS   /ws/stream         WebSocket — pushes graph updates every 2s
"""

# Load .env file if present (for local dev; production uses real env vars)
from dotenv import load_dotenv
load_dotenv()

import asyncio
import io
import json
import os
import random
import threading
import time
from contextlib import asynccontextmanager
from typing import Optional

import pandas as pd
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from inference import InferenceEngine
from db.session import create_all_tables

# ── Global engine ─────────────────────────────────────────────────────────────
engine: InferenceEngine = None
ws_clients: list[WebSocket] = []
ws_lock = threading.Lock()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: initialise DB, load model, seed graph, start background ticker."""
    global engine
    print("\n🚀 Starting AML-GNN Engine...")

    # Initialise Postgres tables (no-op if DATABASE_URL not set)
    await create_all_tables()

    engine = InferenceEngine()
    _seed_graph(engine, n_nodes=28, n_edges=35)
    # Run initial inference
    scores = engine.run_inference()
    engine.update_scores(scores)
    asyncio.create_task(_background_ticker())
    print("✅ Engine ready.\n")
    yield
    print("👋 Shutting down.")


app = FastAPI(
    title="AML-GNN Engine API",
    description="Real-time mule account & money laundering GNN detection",
    version="1.0.0",
    lifespan=lifespan,
)

# ── CORS — allow Vercel/Netlify frontend + local dev ──────────────────────────
_cors_origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]
# Accept comma-separated additional origins from env (e.g. Vercel deployment URL)
_extra = os.getenv("CORS_ORIGINS", "")
if _extra:
    _cors_origins.extend([o.strip() for o in _extra.split(",") if o.strip()])

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve static files (index.html)
if os.path.isdir("static"):
    app.mount("/static", StaticFiles(directory="static"), name="static")


# ── Seed helper ───────────────────────────────────────────────────────────────

def _seed_graph(eng: InferenceEngine, n_nodes: int = 25, n_edges: int = 30):
    """Populate the graph with initial nodes and edges."""
    for _ in range(n_nodes):
        eng.add_node()
    node_ids = list(eng.graph.nodes.keys())
    for _ in range(n_edges):
        if len(node_ids) < 2:
            break
        s, t = random.sample(node_ids, 2)
        eng.add_edge(s, t)


# ── Background ticker ─────────────────────────────────────────────────────────

async def _background_ticker():
    """Every 2 seconds: add transactions, run GNN, broadcast to WebSocket clients."""
    TICK_INTERVAL = 2.0
    while True:
        await asyncio.sleep(TICK_INTERVAL)
        try:
            # 30% chance: add a new node + edge
            node_ids = list(engine.graph.nodes.keys())
            if len(node_ids) < 80 or random.random() < 0.30:
                new_node = engine.add_node()
                if node_ids:
                    tgt = random.choice(node_ids)
                    engine.add_edge(new_node["node_id"], tgt)
                node_ids.append(new_node["node_id"])
            else:
                # Add edge between existing nodes
                if len(node_ids) >= 2:
                    s, t = random.sample(node_ids, 2)
                    engine.add_edge(s, t)

            # Run GNN inference
            scores = engine.run_inference()
            new_alerts = engine.update_scores(scores)

            # Build broadcast payload
            snap = engine.snapshot()
            payload = json.dumps({"type": "update", "data": snap})

            # Broadcast to all WebSocket clients
            dead = []
            with ws_lock:
                clients = list(ws_clients)
            for ws in clients:
                try:
                    await ws.send_text(payload)
                except Exception:
                    dead.append(ws)
            with ws_lock:
                for ws in dead:
                    if ws in ws_clients:
                        ws_clients.remove(ws)

        except Exception as e:
            print(f"[ticker error] {e}")


# ── REST Endpoints ────────────────────────────────────────────────────────────

@app.get("/health")
async def health_check():
    """
    Health + readiness probe.
    Called by the Next.js placeholder page to confirm backend connectivity.
    Also used by Render's health-check config and keep-alive pings.
    """
    import os as _os
    db_url = _os.getenv("DATABASE_URL", "")
    return JSONResponse({
        "status": "ok",
        "service": "mule-shield-backend",
        "version": "1.0.0",
        "model_loaded": engine.model is not None if engine else False,
        "graph_nodes": len(engine.graph.nodes) if engine else 0,
        "db_configured": bool(db_url),
    })


@app.get("/stats")
async def get_stats():
    """Return top-line metrics: accounts monitored, active alerts, volume, model confidence."""
    return JSONResponse(engine.get_stats())


@app.get("/accounts/{account_id}")
async def get_account(account_id: str):
    """Return profile, graph degrees, risk score, and risk status for a single account."""
    acc = engine.get_account(account_id)
    if not acc:
        raise HTTPException(status_code=404, detail=f"Account '{account_id}' not found")
    return JSONResponse(acc)


@app.get("/cases/{case_id}")
async def get_case(case_id: str):
    """Return investigation case detail with subgraph snapshot and explanation JSON."""
    case_detail = engine.get_case(case_id)
    if not case_detail:
        raise HTTPException(status_code=404, detail=f"Case '{case_id}' not found")
    return JSONResponse(case_detail)


@app.get("/explain/{account_id}")
async def get_explanation(account_id: str):
    """Return GNN neighborhood explanation (top contributing neighbors, edge weights, narrative)."""
    expl = engine.get_explanation(account_id)
    if not expl:
        raise HTTPException(status_code=404, detail=f"Account '{account_id}' not found for explanation")
    return JSONResponse(expl)


@app.get("/", response_class=HTMLResponse)
async def serve_frontend():
    """Serve the main HTML frontend."""
    html_path = os.path.join("static", "index.html")
    if os.path.exists(html_path):
        with open(html_path, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    return HTMLResponse("<h1>Frontend not found. Place index.html in static/</h1>", status_code=404)


@app.get("/api/graph")
async def get_graph():
    """Return full graph snapshot."""
    return JSONResponse(engine.snapshot())


@app.get("/api/alerts")
async def get_alerts():
    """Return recent alerts."""
    return JSONResponse({"alerts": engine.graph.alerts[:30]})


@app.get("/api/metrics")
async def get_metrics():
    """Return model performance metrics."""
    return JSONResponse({
        "metrics": engine.metrics,
        "threshold": engine.threshold,
        "node_count": len(engine.graph.nodes),
        "edge_count": len(engine.graph.edges),
        "mule_count": sum(1 for n in engine.graph.nodes.values() if n.get("risk_level") == "critical" or n.get("risk_status") == "flagged"),
    })


class TransactionRequest(BaseModel):
    src_id: Optional[str] = None   # existing node ID, or None to create new
    tgt_id: Optional[str] = None
    amount: Optional[float] = None


@app.post("/api/transaction")
async def add_transaction(req: TransactionRequest):
    """Add a new transaction. Creates nodes if IDs not provided."""
    node_ids = list(engine.graph.nodes.keys())

    src_id = req.src_id
    tgt_id = req.tgt_id

    if not src_id or src_id not in engine.graph.nodes:
        src_id = engine.add_node()["node_id"]
    if not tgt_id or tgt_id not in engine.graph.nodes:
        tgt_id = engine.add_node()["node_id"]

    edge = engine.add_edge(src_id, tgt_id, req.amount)
    scores = engine.run_inference()
    alerts = engine.update_scores(scores)
    return JSONResponse({"edge": edge, "new_alerts": alerts})


@app.post("/api/inject/{scenario}")
async def inject_scenario(scenario: str):
    """Inject a named scenario: smurfing | mule_chain | fan_out | fan_in."""
    scenario_clean = scenario.lower().replace("-", "_")
    if scenario_clean == "smurfing":
        nodes = engine.inject_smurfing()
    elif scenario_clean in ("mule_chain", "mulechain"):
        nodes = engine.inject_mule_chain()
    elif scenario_clean in ("fan_out", "fanout"):
        nodes = engine.inject_fan_out()
    elif scenario_clean in ("fan_in", "fanin"):
        nodes = engine.inject_fan_in()
    else:
        raise HTTPException(status_code=400, detail=f"Unknown scenario '{scenario}'. Choose: smurfing, mule_chain, fan_out, fan_in")

    scores = engine.run_inference()
    alerts = engine.update_scores(scores)
    return JSONResponse({
        "injected_nodes": [n["node_id"] for n in nodes],
        "new_alerts":     alerts,
    })



@app.post("/api/upload")
async def upload_data(
    nodes_file: UploadFile = File(...),
    edges_file: UploadFile = File(...),
):
    """
    Upload custom nodes.csv + edges.csv.
    The engine will import the data and re-run inference.
    (Full retraining is triggered separately via /api/retrain.)
    """
    try:
        nodes_df = pd.read_csv(io.StringIO((await nodes_file.read()).decode()))
        edges_df = pd.read_csv(io.StringIO((await edges_file.read()).decode()))
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Could not parse CSV: {e}")

    os.makedirs("data", exist_ok=True)
    nodes_df.to_csv("data/nodes.csv", index=False)
    edges_df.to_csv("data/edges.csv", index=False)

    # Reset graph and import uploaded data
    engine.graph.nodes.clear()
    engine.graph.edges.clear()
    engine.graph.alerts.clear()
    engine.graph.total_volume = 0.0
    engine.graph.tx_count = 0

    node_id_col = "node_id" if "node_id" in nodes_df.columns else nodes_df.columns[0]
    for _, row in nodes_df.iterrows():
        nid = str(row[node_id_col])
        engine.graph.nodes[nid] = row.to_dict()
        engine.graph.nodes[nid]["node_id"] = nid

    for _, row in edges_df.iterrows():
        src = str(row.get("src", row.get("source", "")))
        tgt = str(row.get("tgt", row.get("target", "")))
        amt = float(row.get("amount", 1000))
        if src in engine.graph.nodes and tgt in engine.graph.nodes:
            engine.graph.edges.append({"src": src, "tgt": tgt, "amount": amt,
                                       "id": f"TXN-UP-{len(engine.graph.edges)+1:05d}",
                                       "timestamp": time.time()})
            engine.graph.total_volume += amt

    scores = engine.run_inference()
    engine.update_scores(scores)
    return JSONResponse({
        "status": "ok",
        "nodes_loaded": len(engine.graph.nodes),
        "edges_loaded": len(engine.graph.edges),
    })


# ── WebSocket ─────────────────────────────────────────────────────────────────

@app.websocket("/ws/stream")
async def ws_stream(ws: WebSocket):
    """WebSocket endpoint — push full graph state every tick."""
    await ws.accept()
    with ws_lock:
        ws_clients.append(ws)
    print(f"🔌 WS client connected  (total={len(ws_clients)})")
    try:
        # Send initial snapshot immediately
        snap = engine.snapshot()
        await ws.send_text(json.dumps({"type": "init", "data": snap}))
        # Keep connection alive; ticker handles broadcasts
        while True:
            await ws.receive_text()   # ping/pong or ignore
    except WebSocketDisconnect:
        pass
    finally:
        with ws_lock:
            if ws in ws_clients:
                ws_clients.remove(ws)
        print(f"🔌 WS client disconnected (total={len(ws_clients)})")


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=False)

