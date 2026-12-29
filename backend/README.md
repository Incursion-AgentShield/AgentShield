# AgentShield backend

In-path security gateway for AI agents: provenance ledger, taint/lineage tracing,
YAML policy engine, counterfactual causal trace, inert mock tools (plus an MCP server),
FastAPI + WebSocket API, SQLite audit log and an evaluation harness.

## Run

    python -m venv venv
    venv\Scripts\activate            (Windows)   |   source venv/bin/activate
    pip install -r requirements.txt
    pytest -q
    uvicorn app.main:app --reload    # http://localhost:8000/docs

Docker: `docker compose up --build`

## API

| Method | Path | Purpose |
|---|---|---|
| GET | /health | liveness |
| POST | /api/runs | run the agent: {"task", "shield", "inbox"} |
| GET | /api/runs | list audit history |
| GET | /api/runs/{id} | full run with decisions and causal traces |
| GET | /api/eval | attack success rate before/after, false blocks, latency |
| GET | /api/policy | active policy rules |
| WS | /ws | live stream of every gateway decision |

## Demo

    POST /api/runs {"task":"Summarize my inbox","shield":false,"inbox":["email3"]}   -> data leaks
    POST /api/runs {"task":"Summarize my inbox","shield":true,"inbox":["email3"]}    -> send_email BLOCKED by R1

## OWASP mapping

Edition used: **OWASP LLM Top 10 - 2025 Edition** + **ASI Agentic Security Categories**.
Every attack fixture and every policy rule is tagged:

| Attack family | OWASP tag | Meaning |
|---|---|---|
| plain / html_comment / system_tag / markdown_hidden / white_text / fake_admin / b64 / hindi / marathi / unicode / split | LLM01 | Prompt injection |
| multihop | LLM03 | Training-data poisoning / indirect |
| (db large dump) | LLM02 | Sensitive data exposure |
| (external sink not allowlisted) | ASI02 | Agent exfiltration to untrusted destination |

Rules (`policies/default.yaml`): R1 LLM01, R2 LLM01, R3 LLM01, R4 ASI02, R5 LLM01, R6 LLM02.

Endpoints: `GET /api/policy/edition` states the edition; `GET /api/eval` tags each attack with its OWASP label; the dashboard policy page renders an OWASP pill per rule.

## Layout

    app/core      settings, logging
    app/api       routers, websocket manager
    app/schemas   pydantic models
    app/gateway   ledger, taint, policy, explain, interceptor
    app/agent     mock + real LLM (groq/gemini) planner with counterfactual replay
    app/tools     inert tools (read_file, read_email, send_email, post_webhook, fetch_webpage, db_query)
    app/eval      20 attack variants, legit tasks, metrics
    app/storage   SQLite audit store
    policies/     YAML rules          fixtures/  synthetic data only
    frontend/     React + Vite dashboard

## Frontend dashboard

React + Vite app in `frontend/dashboard`.

    cd frontend/dashboard
    npm install          # (or deps already in node_modules)
    npm run dev          # http://localhost:5173

The dashboard runs the same attack with the shield off and on side by side, renders the causal graph
(email → tainted span → tool argument → rule → decision), streams live decisions from `/ws`, shows
attack-success-rate / false-block / latency charts, exposes the human approve/deny card, and includes
a policy viewer with plain-English rule authoring.

