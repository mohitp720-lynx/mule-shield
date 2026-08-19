"""
synthetic_data.py
-----------------
Generates a synthetic Anti-Money Laundering (AML) transaction graph dataset.

Patterns injected:
  - Smurfing rings      (many small deposits → 1 hub)
  - Layering chains     (rapid pass-through A→B→C→D)
  - Mule chains         (linear pass-through accounts)
  - Fan-out hubs        (1 source → many destinations)
  - Fan-in hubs         (many sources → 1 destination)
  - Normal transactions (background noise)

Output:
  data/nodes.csv   -- node (account) features + label
  data/edges.csv   -- directed transaction edges
"""

import os
import random
import numpy as np
import pandas as pd

random.seed(42)
np.random.seed(42)

JURISDICTIONS = ["US", "UK", "DE", "SG", "CH", "MX", "RU", "NG", "AE", "CN"]

# ── helpers ──────────────────────────────────────────────────────────────────

def _new_id(counter: list) -> int:
    counter[0] += 1
    return counter[0]


def _node(nid: int, label: int = 0, **kwargs) -> dict:
    """
    Node feature schema
    -------------------
    tx_frequency   : avg daily transactions
    avg_amount     : average transaction amount (USD)
    account_age    : days since account opened
    jurisdictions  : number of distinct jurisdictions touched
    round_ratio    : fraction of transactions with round amounts
    rapid_cycles   : number of times funds returned within 24h
    in_degree      : expected in-edge count (approximated at creation)
    out_degree     : expected out-edge count
    label          : 0 = normal, 1 = mule/suspicious
    """
    jur = random.randint(1, 6) if label == 0 else random.randint(3, 8)
    return {
        "node_id": nid,
        "tx_frequency": kwargs.get("tx_frequency", round(random.uniform(0.2, 3.0), 3)),
        "avg_amount": kwargs.get("avg_amount", round(random.uniform(200, 80_000), 2)),
        "account_age": kwargs.get("account_age", random.randint(30, 1825)),
        "jurisdictions": jur,
        "round_ratio": kwargs.get("round_ratio", round(random.uniform(0.0, 0.4), 3)),
        "rapid_cycles": kwargs.get("rapid_cycles", random.randint(0, 1)),
        "in_degree": 0,
        "out_degree": 0,
        "jurisdiction": random.choice(JURISDICTIONS),
        "label": label,
    }


def _edge(src: int, tgt: int, amount: float = None) -> dict:
    return {
        "src": src,
        "tgt": tgt,
        "amount": round(amount or random.uniform(500, 60_000), 2),
        "timestamp_offset": random.randint(0, 86_400),
    }


# ── pattern generators ───────────────────────────────────────────────────────

def gen_normal(nodes, edges, n_nodes, n_edges, ctr):
    """Background normal accounts and transactions."""
    base = []
    for _ in range(n_nodes):
        nid = _new_id(ctr)
        node = _node(nid, label=0)
        nodes[nid] = node
        base.append(nid)
    for _ in range(n_edges):
        if len(base) < 2:
            break
        s, t = random.sample(base, 2)
        edges.append(_edge(s, t))
        nodes[s]["out_degree"] += 1
        nodes[t]["in_degree"] += 1


def gen_smurfing(nodes, edges, ctr, n_feeders=None):
    """Many small-amount feeders → 1 aggregator hub."""
    n_feeders = n_feeders or random.randint(5, 12)
    hub_id = _new_id(ctr)
    nodes[hub_id] = _node(hub_id, label=1,
                          tx_frequency=round(random.uniform(8, 12), 2),
                          avg_amount=round(random.uniform(4_500, 9_400), 2),
                          account_age=random.randint(10, 60),
                          round_ratio=round(random.uniform(0.8, 1.0), 3),
                          rapid_cycles=random.randint(3, 6))
    for _ in range(n_feeders):
        fid = _new_id(ctr)
        nodes[fid] = _node(fid, label=1,
                           tx_frequency=round(random.uniform(1, 3), 2),
                           avg_amount=round(random.uniform(4_500, 9_499), 2),
                           round_ratio=round(random.uniform(0.7, 1.0), 3))
        amount = round(random.uniform(4_500, 9_499), 2)
        edges.append(_edge(fid, hub_id, amount))
        nodes[fid]["out_degree"] += 1
        nodes[hub_id]["in_degree"] += 1


def gen_layering(nodes, edges, ctr, n_layers=None):
    """Rapid sequential transfers A→B→C→D (pass-through)."""
    n_layers = n_layers or random.randint(4, 8)
    chain = []
    for _ in range(n_layers):
        nid = _new_id(ctr)
        nodes[nid] = _node(nid, label=1,
                           tx_frequency=round(random.uniform(6, 12), 2),
                           avg_amount=round(random.uniform(10_000, 80_000), 2),
                           account_age=random.randint(7, 45),
                           rapid_cycles=random.randint(4, 8),
                           jurisdictions=random.randint(4, 8))
        chain.append(nid)
    amount = round(random.uniform(20_000, 80_000), 2)
    for i in range(len(chain) - 1):
        edges.append(_edge(chain[i], chain[i + 1], amount * (0.97 ** i)))
        nodes[chain[i]]["out_degree"] += 1
        nodes[chain[i + 1]]["in_degree"] += 1


def gen_mule_chain(nodes, edges, ctr, n_mules=None):
    """Linear chain: origin → mule1 → mule2 → … → exit."""
    n_mules = n_mules or random.randint(3, 6)
    origin_id = _new_id(ctr)
    nodes[origin_id] = _node(origin_id, label=0)  # origin appears normal
    chain = [origin_id]
    for _ in range(n_mules):
        nid = _new_id(ctr)
        nodes[nid] = _node(nid, label=1,
                           tx_frequency=round(random.uniform(5, 10), 2),
                           avg_amount=round(random.uniform(5_000, 40_000), 2),
                           account_age=random.randint(5, 30),
                           rapid_cycles=random.randint(3, 7))
        chain.append(nid)
    amount = round(random.uniform(10_000, 50_000), 2)
    for i in range(len(chain) - 1):
        edges.append(_edge(chain[i], chain[i + 1], amount * 0.98))
        nodes[chain[i]]["out_degree"] += 1
        nodes[chain[i + 1]]["in_degree"] += 1


def gen_fan_out(nodes, edges, ctr, n_targets=None):
    """1 source disperses to many destinations quickly."""
    n_targets = n_targets or random.randint(6, 14)
    src_id = _new_id(ctr)
    nodes[src_id] = _node(src_id, label=1,
                          tx_frequency=round(random.uniform(8, 15), 2),
                          avg_amount=round(random.uniform(3_000, 9_000), 2),
                          account_age=random.randint(10, 90),
                          rapid_cycles=random.randint(2, 5))
    for _ in range(n_targets):
        tid = _new_id(ctr)
        nodes[tid] = _node(tid, label=1,
                           tx_frequency=round(random.uniform(1, 4), 2))
        edges.append(_edge(src_id, tid, random.uniform(1_000, 9_000)))
        nodes[src_id]["out_degree"] += 1
        nodes[tid]["in_degree"] += 1


def gen_fan_in(nodes, edges, ctr, n_sources=None):
    """Many sources funnel into 1 collector."""
    n_sources = n_sources or random.randint(5, 10)
    hub_id = _new_id(ctr)
    nodes[hub_id] = _node(hub_id, label=1,
                          tx_frequency=round(random.uniform(8, 14), 2),
                          avg_amount=round(random.uniform(5_000, 20_000), 2),
                          account_age=random.randint(10, 60),
                          rapid_cycles=random.randint(3, 6))
    for _ in range(n_sources):
        sid = _new_id(ctr)
        nodes[sid] = _node(sid, label=1,
                           tx_frequency=round(random.uniform(2, 5), 2))
        edges.append(_edge(sid, hub_id, random.uniform(2_000, 15_000)))
        nodes[sid]["out_degree"] += 1
        nodes[hub_id]["in_degree"] += 1


# ── main ──────────────────────────────────────────────────────────────────────

def generate(
    n_normal_nodes: int = 600,
    n_normal_edges: int = 900,
    n_smurfing: int = 18,
    n_layering: int = 14,
    n_mule_chain: int = 18,
    n_fan_out: int = 10,
    n_fan_in: int = 10,
    out_dir: str = "data",
) -> tuple[pd.DataFrame, pd.DataFrame]:

    os.makedirs(out_dir, exist_ok=True)
    nodes: dict[int, dict] = {}
    edges: list[dict] = []
    ctr = [0]

    print("Generating normal transactions...")
    gen_normal(nodes, edges, n_normal_nodes, n_normal_edges, ctr)

    print("Injecting smurfing patterns...")
    for _ in range(n_smurfing):
        gen_smurfing(nodes, edges, ctr)

    print("Injecting layering patterns...")
    for _ in range(n_layering):
        gen_layering(nodes, edges, ctr)

    print("Injecting mule chains...")
    for _ in range(n_mule_chain):
        gen_mule_chain(nodes, edges, ctr)

    print("Injecting fan-out patterns...")
    for _ in range(n_fan_out):
        gen_fan_out(nodes, edges, ctr)

    print("Injecting fan-in patterns...")
    for _ in range(n_fan_in):
        gen_fan_in(nodes, edges, ctr)

    nodes_df = pd.DataFrame(list(nodes.values()))
    edges_df = pd.DataFrame(edges)

    # Remove self-loops
    edges_df = edges_df[edges_df["src"] != edges_df["tgt"]].reset_index(drop=True)

    nodes_df.to_csv(f"{out_dir}/nodes.csv", index=False)
    edges_df.to_csv(f"{out_dir}/edges.csv", index=False)

    total = len(nodes_df)
    mules = nodes_df["label"].sum()
    print(f"\n✅ Dataset saved to '{out_dir}/'")
    print(f"   Nodes : {total:,}  ({mules:,} mule/suspicious = {mules/total*100:.1f}%)")
    print(f"   Edges : {len(edges_df):,}")

    return nodes_df, edges_df


if __name__ == "__main__":
    generate()
