# 🛡️ Mule Shield — Real-Time Mule Account & Money Laundering GNN Engine

> Smart India Hackathon demo · Detects mule accounts and money-laundering rings in a live bank transaction network using a Graph Neural Network instead of rule-based / tabular fraud detection.

---

## Architecture

```
Next.js frontend (Vercel / Netlify — static edge)
        │  HTTPS + WSS
        ▼
FastAPI backend (Render free tier / HF Spaces)
   ├── WebSocket /ws/stream   — live transaction + risk-score push (2s tick)
   ├── GET  /health           — readiness probe + model status
   ├── GET  /api/graph        — full graph snapshot
   ├── GET  /api/alerts       — recent alerts
   ├── GET  /api/metrics      — P/R/F1/AUC
   ├── POST /api/transaction  — add transaction, trigger re-scoring
   ├── POST /api/inject/{type}— inject typology: smurfing | mule_chain
   ├── GNN inference (GraphSAGE / GAT, loaded once at startup)
   └── Synthetic typology generator (background task)
        │
        ▼
Postgres (Supabase / Neon free tier)
   Account · Transaction · Alert · Case
```

## Monorepo structure

```
mule-shield/
├── backend/              FastAPI + PyTorch GNN
│   ├── main.py           App entry point
│   ├── model.py          GraphSAGE + GAT architectures
│   ├── inference.py      Live inference engine
│   ├── train.py          Training + evaluation script
│   ├── synthetic_data.py Typology data generator
│   ├── db/
│   │   ├── models.py     SQLAlchemy ORM (Account/Transaction/Alert/Case)
│   │   └── session.py    Async engine + get_db dependency
│   ├── alembic/          DB migrations
│   ├── static/           Interim demo UI (index.html, D3)
│   ├── Dockerfile        Production (Render / HF Spaces port 7860)
│   ├── Dockerfile.dev    Local dev with hot-reload
│   └── render.yaml       Render free web service config
├── frontend/             Next.js 14 App Router + TypeScript + Tailwind
│   ├── app/
│   │   ├── layout.tsx    Root layout (Inter + JetBrains Mono fonts)
│   │   ├── globals.css   Design tokens + Tailwind utilities
│   │   └── page.tsx      Phase 1 placeholder — backend health check
│   ├── lib/
│   │   └── api.ts        Typed API client (all endpoints + WS helper)
│   ├── vercel.json       Vercel deploy config
│   └── netlify.toml      Netlify deploy config
├── docker-compose.yml    Local 3-service stack (Postgres + backend + frontend)
├── .env.example          All env vars documented
└── README.md             ← you are here
```

---

## Local dev quickstart

### Option A — Docker Compose (recommended)

```bash
# 1. Copy env file and fill in any optional values
cp .env.example .env

# 2. Start all 3 services (Postgres + backend + frontend)
docker-compose up --build

# Frontend → http://localhost:3000
# Backend  → http://localhost:8000
# API docs → http://localhost:8000/docs
```

### Option B — Native (no Docker)

**Backend**
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows
# or: source .venv/bin/activate  # macOS/Linux

pip install -r requirements.txt

# Optional: set DATABASE_URL for Postgres, or leave unset for in-memory mode
cp .env.example .env
# edit .env ...

# Train the GNN model (generates data/nodes.csv + data/edges.csv automatically)
python train.py

# Start the API server
python main.py
# → http://localhost:8000
```

**Frontend**
```bash
cd frontend
npm install
cp .env.local.example .env.local
# edit .env.local — set NEXT_PUBLIC_API_URL=http://localhost:8000

npm run dev
# → http://localhost:3000
```

---

## Database setup (Postgres)

1. Create a free database at [Supabase](https://supabase.com) or [Neon](https://neon.tech).
2. Copy the connection string and set it in your `.env`:
   ```
   DATABASE_URL=postgresql+asyncpg://user:password@host/dbname
   ```
3. The backend creates all tables automatically on startup via SQLAlchemy.
   For production migrations, run Alembic:
   ```bash
   cd backend
   alembic upgrade head
   ```

---

## Deployment

### Frontend → Vercel

1. Push `d:\mule-shield\` to GitHub.
2. Import the repo in Vercel, set **Root Directory** to `frontend`.
3. Add env vars in Vercel dashboard:
   - `NEXT_PUBLIC_API_URL` = your Render/HF Spaces backend URL
   - `NEXT_PUBLIC_WS_URL`  = `wss://your-backend.onrender.com/ws/stream`
4. Deploy — Vercel picks up `vercel.json` automatically.

### Backend → Render

1. In Render, create a new **Web Service** → connect your GitHub repo.
2. Set **Root Directory** to `backend`, **Dockerfile** path to `Dockerfile`.
3. Add env vars in Render dashboard: `DATABASE_URL`, `CORS_ORIGINS` (your Vercel URL).
4. Free tier spins down after inactivity — use an external cron ping (e.g. cron-job.org) to keep it alive before your demo.

### Backend → Hugging Face Spaces

1. Create a new Space with type **Docker**.
2. Push the `backend/` directory contents into the Space repo.
3. Rename `huggingface_README.md` → `README.md` in the Space repo root.
4. Add `DATABASE_URL` and `CORS_ORIGINS` as Space secrets.

---

## Re-training the GNN model

```bash
cd backend
# Uses synthetic data by default (auto-generated if data/ is missing)
python train.py

# For the IBM-AML dataset (Phase 3):
# 1. Set KAGGLE_USERNAME and KAGGLE_KEY in .env
# 2. python scripts/download_ibm_aml.py
# 3. python train.py --data ibm-aml
```

Model weights are saved to `backend/model_weights.pt` (~5–15 MB for the synthetic dataset).

---

## Build phases

| Phase | Status | Description |
|-------|--------|-------------|
| 1 | ✅ Done | Repo scaffold — monorepo, configs, DB models, Next.js shell |
| 2 | ⬜ Next | Backend skeleton — mock REST + WebSocket |
| 3 | ⬜ | IBM-AML data pipeline + GNN training |
| 4 | ⬜ | Real GNN inference + GNNExplainer |
| 5 | ⬜ | Full Next.js UI — graph, alerts, case detail |
| 6 | ⬜ | Synthetic attack generator |
| 7 | ⬜ | Polish + end-to-end deploy verification |

---

## Acceptance criteria

- [ ] Judges can watch the live graph update in real time with no manual refresh.
- [ ] Pressing "trigger fan-out pattern" produces a new alert within seconds.
- [ ] Clicking a flagged account shows a human-readable GNNExplainer explanation.
- [ ] Frontend and backend are both live on free-tier hosts, connected end-to-end.
- [ ] Model evaluation numbers (P/R/F1/AUC) are saved and presentable.
