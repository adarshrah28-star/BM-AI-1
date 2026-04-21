# BizIQ — AI Business Intelligence Platform
## Quick Start (2 commands)

### 1. Install dependencies
```bash
pip install flask
```

### 2. Start the server
```bash
python app.py
```

### 3. Open the app
Open `index.html` in your browser — everything is pre-wired and ready.

---

## What's Included

| File | Purpose |
|------|---------|
| `app.py` | Flask backend with all AI/ML logic + REST APIs |
| `index.html` | Complete SaaS frontend (single file) |
| `business.db` | Auto-created SQLite database with 6,800+ records |

---

## Features

- **Dashboard** — KPI cards, revenue trends, category breakdown, top products
- **Sales Analytics** — Deep-dive with 7-day MA, regional/monthly charts
- **Customer Intelligence** — RFM segmentation (Champion/Loyal/At Risk/Churned)
- **Inventory Management** — Stock alerts, restock suggestions, health visualization
- **AI Forecast** — 30-day revenue prediction with confidence intervals
- **Reports** — Auto-generated weekly & monthly business summaries
- **AI Chatbot** — Natural language queries against your real data

---

## API Endpoints

```
GET  /api/dashboard/kpis
GET  /api/sales/trend
GET  /api/sales/by-category
GET  /api/sales/monthly
GET  /api/sales/top-products
GET  /api/sales/by-region
GET  /api/forecast
GET  /api/customers
GET  /api/customers/segments
GET  /api/customers/rfm
GET  /api/inventory
GET  /api/inventory/alerts
GET  /api/reports/weekly
GET  /api/reports/monthly-summary
POST /api/chat  { "message": "your question" }
```

---

## Chatbot Questions

- "What are my top products?"
- "Predict next month sales"
- "Which customers are at risk?"
- "What is our total revenue?"
- "Show customer segments"
- "Are there any inventory issues?"
- "How are regions performing?"
- "What is the average order value?"
