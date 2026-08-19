# ── Mule Shield Backend — HF Spaces README ─────────────────────────────────
# This file goes in the ROOT of your Hugging Face Space repository.
# The YAML frontmatter configures the Space metadata.
---
title: Mule Shield Backend
emoji: 🛡️
colorFrom: blue
colorTo: purple
sdk: docker
app_port: 7860
pinned: false
license: mit
short_description: "Real-time AML/GNN mule account detection API (FastAPI)"
---

# Mule Shield — Backend API

Real-time mule account and money-laundering ring detection using Graph Neural Networks.

## Endpoints

| Endpoint | Method | Description |
|---|---|---|
| `/health` | GET | Health probe — returns model/DB status |
| `/api/graph` | GET | Full graph snapshot (nodes, edges, alerts) |
| `/api/alerts` | GET | Recent 30 alerts |
| `/api/metrics` | GET | Model P/R/F1/AUC metrics |
| `/api/transaction` | POST | Add transaction, trigger re-scoring |
| `/api/inject/{scenario}` | POST | Inject typology: `smurfing` or `mule_chain` |
| `/ws/stream` | WS | Live push — graph + alerts every 2s |

## Environment Variables

Set these as HF Space secrets:
- `DATABASE_URL` — PostgreSQL connection string (Supabase or Neon free tier)
- `CORS_ORIGINS` — Comma-separated allowed frontend origins (your Vercel URL)
