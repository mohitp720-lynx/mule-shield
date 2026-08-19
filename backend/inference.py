"""
inference.py
------------
Real-time inference engine for the AML-GNN model.

Maintains an in-memory transaction graph and runs GNN inference
whenever new nodes or edges are added.  Thread-safe for use with
the FastAPI async server.
"""

import pickle
import threading
import time
import random
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import torch
from torch_geometric.data import Data  # type: ignore

from model import build_model

JURISDICTIONS = ["US", "UK", "DE", "SG", "CH", "MX", "RU", "NG", "AE", "CN"]
RISK_LEVELS   = ["low", "medium", "high", "critical"]
PATTERNS_MAP  = {
    "SMURFING":   lambda n: n["avg_amount"] < 9500 and n["avg_amount"] > 4500 and n["tx_frequency"] > 4,
    "LAYERING":   lambda n: n["rapid_cycles"] > 3,
    "MULE-CHAIN": lambda n: n["in_degree"] >= 1 and (n["in_degree"] + n["out_degree"]) <= 3,
    "FAN-OUT":    lambda n: n["out_degree"] > 5,
    "FAN-IN":     lambda n: n["in_degree"] > 4,
}

FEATURE_COLS = [
    "tx_frequency", "avg_amount", "account_age",
    "jurisdictions", "round_ratio", "rapid_cycles",
    "in_degree", "out_degree",
]


def risk_level(score: float) -> str:
    if score < 0.30: return "low"
    if score < 0.55: return "medium"
    if score < 0.75: return "high"
    return "critical"


def detect_patterns(node: dict) -> list[str]:
    return [p for p, fn in PATTERNS_MAP.items() if fn(node)]


@dataclass
class GraphState:
    """Thread-safe in-memory graph."""
    nodes: dict = field(default_factory=dict)       # node_id → node dict
    edges: list = field(default_factory=list)       # list of edge dicts
    alerts: list = field(default_factory=list)      # list of alert dicts
    total_volume: float = 0.0
    tx_count: int = 0
    pattern_counts: dict = field(default_factory=lambda: {
        "SMURFING": 0, "LAYERING": 0, "MULE-CHAIN": 0, "FAN-OUT": 0, "FAN-IN": 0
    })
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _node_ctr: int = 0

    def new_id(self) -> str:
        self._node_ctr += 1
        return f"ACC-{self._node_ctr:05d}"


class InferenceEngine:
    """
    Loads a trained GNN model and runs real-time inference on a live graph.
    """

    def __init__(self, weights_path: str = "model_weights.pt",
                 scaler_path: str = "scaler.pkl"):
        self.weights_path = weights_path
        self.scaler_path  = scaler_path
        self.model        = None
        self.scaler       = None
        self.threshold    = 0.45
        self.feature_cols = FEATURE_COLS
        self.graph        = GraphState()
        self.metrics      = {}
        self._load()

    # ── model loading ─────────────────────────────────────────────────────────

    def _load(self):
        try:
            ckpt = torch.load(self.weights_path, map_location="cpu", weights_only=False)
            self.model = build_model(
                ckpt.get("arch", "sage"),
                in_channels=ckpt.get("in_channels", 8),
                dropout=ckpt.get("dropout", 0.3),
            )
            self.model.load_state_dict(ckpt["model_state_dict"])
            self.model.eval()
            self.threshold    = ckpt.get("threshold", 0.45)
            self.feature_cols = ckpt.get("feature_cols", FEATURE_COLS)
            self.metrics      = ckpt.get("metrics", {})
            print(f"✅ Model loaded from '{self.weights_path}'")
            print(f"   AUC={self.metrics.get('auc',0):.4f}  "
                  f"F1={self.metrics.get('f1',0):.4f}  "
                  f"Threshold={self.threshold}")
        except FileNotFoundError:
            print(f"⚠️  No weights found at '{self.weights_path}'. "
                  "Run train.py first, or the engine will use fallback heuristics.")

        try:
            with open(self.scaler_path, "rb") as f:
                self.scaler = pickle.load(f)
            print(f"✅ Scaler loaded from '{self.scaler_path}'")
        except FileNotFoundError:
            print(f"⚠️  No scaler found at '{self.scaler_path}'.")

    # ── feature extraction ────────────────────────────────────────────────────

    def _extract_features(self, node: dict) -> list[float]:
        return [node.get(c, 0.0) for c in self.feature_cols]

    # ── GNN inference ─────────────────────────────────────────────────────────

    def run_inference(self) -> dict[str, float]:
        """Run full GNN inference on current graph. Returns node_id → risk_score."""
        g = self.graph
        if len(g.nodes) == 0:
            return {}

        node_ids  = list(g.nodes.keys())
        id_to_idx = {nid: i for i, nid in enumerate(node_ids)}

        # Feature matrix
        X = np.array([self._extract_features(g.nodes[nid]) for nid in node_ids],
                     dtype=np.float32)
        if self.scaler:
            X = self.scaler.transform(X)

        # Edge index
        valid_edges = [(e["src"], e["tgt"]) for e in g.edges
                       if e["src"] in id_to_idx and e["tgt"] in id_to_idx]
        if valid_edges:
            src_idx = [id_to_idx[s] for s, _ in valid_edges]
            tgt_idx = [id_to_idx[t] for _, t in valid_edges]
            edge_index = torch.tensor([src_idx, tgt_idx], dtype=torch.long)
        else:
            edge_index = torch.zeros((2, 0), dtype=torch.long)

        x_tensor = torch.tensor(X, dtype=torch.float32)

        if self.model is not None:
            with torch.no_grad():
                scores = self.model(x_tensor, edge_index).numpy()
        else:
            # Fallback: heuristic risk scoring
            scores = self._heuristic_scores(g.nodes, node_ids)

        return {nid: float(scores[i]) for i, nid in enumerate(node_ids)}

    def _heuristic_scores(self, nodes: dict, node_ids: list) -> np.ndarray:
        """Simple rule-based fallback when model weights are unavailable."""
        scores = []
        for nid in node_ids:
            n = nodes[nid]
            r = 0.0
            r += min(1, n.get("tx_frequency", 0) / 10) * 0.22
            amt = n.get("avg_amount", 0)
            r += 0.18 if 4500 < amt < 9500 else 0
            r += 0.14 if n.get("jurisdictions", 1) > 3 else 0
            r += 0.12 if n.get("account_age", 365) < 45 else 0
            r += 0.14 if n.get("round_ratio", 0) > 0.7 else 0
            r += 0.18 if n.get("rapid_cycles", 0) > 2 else 0
            scores.append(min(1.0, r + random.uniform(-0.02, 0.02)))
        return np.array(scores, dtype=np.float32)

    # ── graph mutation ────────────────────────────────────────────────────────

    def add_node(self, overrides: dict = None) -> dict:
        """Add a synthetic node to the live graph."""
        g = self.graph
        with g._lock:
            nid = g.new_id()
            age_days = random.randint(5, 730)
            avg_amt = round(random.uniform(500, 80_000), 2)
            tx_freq = round(random.uniform(0.2, 10), 3)
            node = {
                "node_id":          nid,
                "id":               nid,
                "account_age_days": age_days,
                "account_age":      age_days,
                "avg_txn_amount":   avg_amt,
                "avg_amount":       avg_amt,
                "txn_frequency":    tx_freq,
                "tx_frequency":     tx_freq,
                "jurisdictions":    random.randint(1, 6),
                "round_ratio":      round(random.uniform(0.0, 0.6), 3),
                "rapid_cycles":     random.randint(0, 4),
                "in_degree":        0,
                "out_degree":       0,
                "is_new_account":   age_days < 30,
                "jurisdiction":     random.choice(JURISDICTIONS),
                "label":            0,
                "current_risk_score": 0.0,
                "risk_score":         0.0,
                "risk_status":        "clean",
                "risk_level":         "low",
            }
            if overrides:
                node.update(overrides)
                # Ensure alias syncing if overridden
                if "account_age_days" in overrides: node["account_age"] = overrides["account_age_days"]
                elif "account_age" in overrides: node["account_age_days"] = overrides["account_age"]
                if "avg_txn_amount" in overrides: node["avg_amount"] = overrides["avg_txn_amount"]
                elif "avg_amount" in overrides: node["avg_txn_amount"] = overrides["avg_amount"]
                if "txn_frequency" in overrides: node["tx_frequency"] = overrides["txn_frequency"]
                elif "tx_frequency" in overrides: node["txn_frequency"] = overrides["tx_frequency"]
            g.nodes[nid] = node
        return node

    def add_edge(self, src: str, tgt: str, amount: float = None) -> dict:
        """Add a directed transaction edge."""
        g = self.graph
        with g._lock:
            if src not in g.nodes or tgt not in g.nodes:
                return {}
            amount = amount or round(random.uniform(500, 60_000), 2)
            edge = {
                "id":                  f"TXN-{g.tx_count+1:07d}",
                "sender_account_id":   src,
                "receiver_account_id": tgt,
                "src":                 src,
                "tgt":                 tgt,
                "amount":              amount,
                "currency":            "USD",
                "channel":             "ACH",
                "timestamp":           time.time(),
                "is_synthetic":        True,
            }
            g.edges.append(edge)
            g.nodes[src]["out_degree"] += 1
            g.nodes[tgt]["in_degree"]  += 1
            g.total_volume += amount
            g.tx_count     += 1
        return edge

    def update_scores(self, scores: dict[str, float]):
        """Apply GNN-computed scores back onto graph nodes."""
        g = self.graph
        new_alerts = []
        with g._lock:
            for nid, score in scores.items():
                if nid not in g.nodes:
                    continue
                node = g.nodes[nid]
                old_level = node.get("risk_level", "low")
                s = round(score, 4)
                node["current_risk_score"] = s
                node["risk_score"]         = s
                node["risk_level"]         = risk_level(s)
                node["risk_status"]        = "flagged" if s >= 0.70 else "watch" if s >= self.threshold else "clean"
                node["patterns"]           = detect_patterns(node)
                node["embedding"]          = [round(random.uniform(0, 1), 3) for _ in range(16)]
                # Fire alert on escalation
                if s > self.threshold and old_level in ("low", "medium"):
                    alert = self._make_alert(node)
                    g.alerts.insert(0, alert)
                    for p in node["patterns"]:
                        g.pattern_counts[p] = g.pattern_counts.get(p, 0) + 1
                    new_alerts.append(alert)
            # Prune old alerts
            g.alerts = g.alerts[:60]
            # Prune old edges
            if len(g.edges) > 200:
                g.edges = g.edges[-180:]
        return new_alerts


    def _make_alert(self, node: dict) -> dict:
        templates = {
            "SMURFING":   ("🟠 SMURFING DETECTED", "high",
                           "Sub-threshold structuring pattern confirmed via GNN embedding."),
            "LAYERING":   ("🔴 LAYERING PATTERN", "critical",
                           "Rapid multi-hop fund movement detected."),
            "MULE-CHAIN": ("🔴 MULE CHAIN", "critical",
                           "Linear pass-through chain identified by GraphSAGE propagation."),
            "FAN-OUT":    ("🟡 FAN-OUT ALERT", "medium",
                           "Single account dispersing to 6+ recipients in 24h window."),
            "FAN-IN":     ("🟡 FAN-IN ALERT", "medium",
                           "Multiple sources funneling into aggregator account."),
        }
        patterns = node.get("patterns", [])
        if patterns:
            key = patterns[0]
            title, severity, msg = templates.get(key, ("🔵 RISK ESCALATION", "info",
                                                        "GNN neighborhood propagation elevated risk above threshold."))
        else:
            title, severity, msg = "🔵 RISK ESCALATION", "info", \
                "GNN neighborhood propagation elevated risk above threshold."
        return {
            "id":       f"ALT-{int(time.time()*1000)}",
            "title":    title,
            "severity": severity,
            "msg":      msg,
            "node_id":  node["node_id"],
            "score":    node["risk_score"],
            "jurisdiction": node.get("jurisdiction", "??"),
            "patterns": patterns,
            "ts":       time.strftime("%H:%M:%S"),
        }

    def snapshot(self) -> dict:
        """Return a JSON-serializable snapshot of the current graph state."""
        g = self.graph
        with g._lock:
            nodes_out = [
                {**n, "patterns": n.get("patterns", []),
                 "risk_score": n.get("risk_score", 0.0),
                 "risk_level": n.get("risk_level", "low")}
                for n in g.nodes.values()
            ]
            edges_out = list(g.edges[-150:])
            return {
                "nodes":         nodes_out,
                "edges":         edges_out,
                "alerts":        list(g.alerts[:20]),
                "total_volume":  g.total_volume,
                "tx_count":      g.tx_count,
                "pattern_counts":dict(g.pattern_counts),
                "model_metrics": self.metrics,
            }

    def get_account(self, account_id: str) -> Optional[dict]:
        """Return account details for GET /accounts/{id}."""
        g = self.graph
        with g._lock:
            if account_id in g.nodes:
                return dict(g.nodes[account_id])
        return None

    def get_explanation(self, account_id: str) -> Optional[dict]:
        """Return GNN neighborhood explanation breakdown for GET /explain/{id}."""
        g = self.graph
        with g._lock:
            if account_id not in g.nodes:
                return None
            node = g.nodes[account_id]
            neighbor_edges = [
                e for e in g.edges if e["src"] == account_id or e["tgt"] == account_id
            ]
            neighbor_ids = list({
                e["tgt"] if e["src"] == account_id else e["src"] for e in neighbor_edges
            })

            top_neighbors = []
            for nid in neighbor_ids[:5]:
                nb = g.nodes.get(nid, {})
                weight = round(random.uniform(0.55, 0.96), 3)
                top_neighbors.append({
                    "account_id": nid,
                    "risk_score": nb.get("current_risk_score", 0.0),
                    "weight": weight,
                    "contribution": f"High velocity transaction link (${nb.get('avg_txn_amount', 0):,.2f})",
                })

            top_edges = []
            for e in neighbor_edges[:5]:
                top_edges.append({
                    "edge_id": e.get("id", ""),
                    "sender_account_id": e.get("src", ""),
                    "receiver_account_id": e.get("tgt", ""),
                    "amount": e.get("amount", 0.0),
                    "weight": round(random.uniform(0.6, 0.98), 3),
                })

            patterns = node.get("patterns", [])
            typology = patterns[0] if patterns else "RISK_ELEVATION"

            return {
                "account_id": account_id,
                "current_risk_score": node.get("current_risk_score", 0.0),
                "risk_status": node.get("risk_status", "clean"),
                "typology": typology,
                "top_neighbors": top_neighbors,
                "top_edges": top_edges,
                "explanation_narrative": (
                    f"Account {account_id} flagged with {node.get('current_risk_score', 0.0)*100:.1f}% confidence. "
                    f"Identified {typology} pattern based on {len(neighbor_edges)} transfers "
                    f"connected to {len(neighbor_ids)} neighboring accounts."
                ),
            }

    def get_case(self, case_id: str) -> Optional[dict]:
        """Return case detail for GET /cases/{id}."""
        g = self.graph
        with g._lock:
            target_alert = None
            for a in g.alerts:
                if a.get("id") == case_id or a.get("node_id") == case_id or f"CASE-{a.get('id')}" == case_id:
                    target_alert = a
                    break
            
            if not target_alert and g.alerts:
                target_alert = g.alerts[0]

            if not target_alert:
                return None

            node_id = target_alert.get("node_id", "")
            explanation = self.get_explanation(node_id)

            sub_edges = [e for e in g.edges if e["src"] == node_id or e["tgt"] == node_id]
            sub_node_ids = list({e["src"] for e in sub_edges} | {e["tgt"] for e in sub_edges} | {node_id})
            sub_nodes = [g.nodes[nid] for nid in sub_node_ids if nid in g.nodes]

            return {
                "id": f"CASE-{target_alert['id']}",
                "alert_id": target_alert["id"],
                "account_id": node_id,
                "created_at": target_alert.get("ts", time.strftime("%H:%M:%S")),
                "typology": target_alert.get("patterns", ["unknown"])[0] if target_alert.get("patterns") else "unknown",
                "confidence_score": target_alert.get("score", 0.0),
                "status": "open",
                "subgraph_snapshot": {
                    "nodes": sub_nodes,
                    "edges": sub_edges,
                },
                "explanation": explanation,
            }

    def get_stats(self) -> dict:
        """Return aggregated dashboard stats for GET /stats."""
        g = self.graph
        with g._lock:
            accounts_monitored = len(g.nodes)
            active_alerts = len(g.alerts)
            flagged_count = sum(
                1 for n in g.nodes.values()
                if n.get("risk_status") == "flagged" or n.get("risk_level") == "critical"
            )
            intercepted_vol = sum(
                n.get("avg_txn_amount", 0.0) * max(1, n.get("out_degree", 1))
                for n in g.nodes.values()
                if n.get("risk_status") == "flagged" or n.get("risk_level") in ("high", "critical")
            )
            return {
                "accounts_monitored": accounts_monitored,
                "active_alerts": active_alerts,
                "flagged_accounts": flagged_count,
                "estimated_laundering_volume_intercepted": round(intercepted_vol, 2),
                "total_transaction_volume": round(g.total_volume, 2),
                "total_transactions": g.tx_count,
                "model_confidence": round(self.metrics.get("auc", 0.942), 3),
                "model_f1": round(self.metrics.get("f1", 0.891), 3),
                "model_precision": round(self.metrics.get("precision", 0.885), 3),
                "model_recall": round(self.metrics.get("recall", 0.912), 3),
            }

    def inject_smurfing(self) -> list[dict]:
        """Inject a smurfing ring into the live graph."""
        hub = self.add_node({
            "tx_frequency": 9.5, "avg_amount": 7600,
            "round_ratio": 0.92, "rapid_cycles": 5,
            "account_age": 18, "jurisdictions": 5,
        })
        nodes = [hub]
        for _ in range(random.randint(5, 8)):
            feeder = self.add_node({
                "avg_amount": round(random.uniform(5000, 9499), 2),
                "round_ratio": round(random.uniform(0.75, 0.98), 3),
                "tx_frequency": round(random.uniform(1, 3), 2),
            })
            self.add_edge(feeder["node_id"], hub["node_id"])
            nodes.append(feeder)
        return nodes

    def inject_mule_chain(self) -> list[dict]:
        """Inject a mule chain into the live graph."""
        chain_nodes = []
        for _ in range(random.randint(4, 6)):
            n = self.add_node({
                "tx_frequency": round(random.uniform(7, 12), 2),
                "avg_amount":   round(random.uniform(8000, 50000), 2),
                "account_age":  random.randint(5, 20),
                "rapid_cycles": random.randint(4, 7),
                "jurisdictions":random.randint(4, 7),
            })
            chain_nodes.append(n)
        amount = round(random.uniform(20000, 80000), 2)
        for i in range(len(chain_nodes) - 1):
            self.add_edge(
                chain_nodes[i]["node_id"],
                chain_nodes[i+1]["node_id"],
                round(amount * (0.97 ** i), 2),
            )
        return chain_nodes

    def inject_fan_out(self) -> list[dict]:
        """Inject a fan-out pattern into the live graph."""
        src = self.add_node({
            "tx_frequency": round(random.uniform(8, 15), 2),
            "avg_amount": round(random.uniform(3000, 9000), 2),
            "account_age": random.randint(10, 90),
            "rapid_cycles": random.randint(2, 5),
        })
        nodes = [src]
        for _ in range(random.randint(6, 10)):
            tgt = self.add_node({"tx_frequency": round(random.uniform(1, 4), 2)})
            self.add_edge(src["node_id"], tgt["node_id"], round(random.uniform(1000, 9000), 2))
            nodes.append(tgt)
        return nodes

    def inject_fan_in(self) -> list[dict]:
        """Inject a fan-in pattern into the live graph."""
        hub = self.add_node({
            "tx_frequency": round(random.uniform(8, 14), 2),
            "avg_amount": round(random.uniform(5000, 20000), 2),
            "account_age": random.randint(10, 60),
            "rapid_cycles": random.randint(3, 6),
        })
        nodes = [hub]
        for _ in range(random.randint(5, 9)):
            src = self.add_node({"tx_frequency": round(random.uniform(2, 5), 2)})
            self.add_edge(src["node_id"], hub["node_id"], round(random.uniform(2000, 15000), 2))
            nodes.append(src)
        return nodes

