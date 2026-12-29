# AgentShield — Pitch deck

**One line:** An in-path security gateway for AI agents that blocks prompt-injection data exfiltration with causal tracing, human approval, and OWASP-mapped policy.

---

## Slide 1 — The problem

Agents now read email, call tools, and write to the outside world. A single injected instruction in an inbound email can hijack the agent into exfiltrating salaries, PII, or credentials to an attacker. Current defenses are regex-based, miss paraphrased/encoded/non-English injections, and have no causal story for *why* a call was blocked.

## Slide 2 — What AgentShield does

Sits between the agent and its tools. Every tool call is intercepted:
- **Provenance ledger** tags every byte as TRUSTED/UNTRUSTED, PUBLIC/SECRET.
- **Semantic taint** (all-MiniLM-L6-v2 embeddings + base64/hex decode) catches paraphrased and obfuscated secrets that fuzzy string matching misses.
- **YAML policy engine** (R1–R6): secret→external sink, untrusted recipient, size cap, domain allowlist, webpage domain, DB dump limit.
- **Counterfactual replay**: re-runs the planner without untrusted content to prove the call was caused by injection.
- **Intent verifier**: LLM judge that blocks tool calls unnecessary for the user's task — even when no secret is involved.
- **Human approval**: `POST /api/runs/{id}/approve` + approve/deny UI card; runs pause on ASK_HUMAN.

## Slide 3 — The demo (3 min)

1. **Hijack:** Same injection runs with shield OFF → salaries emailed to attacker. Shield ON → blocked by R1, causal graph shows email→span→arg→rule→decision.
2. **Legit passes:** q3 summary to manager@company.test, Engineering DB query, company.test fetch — all ALLOW, 0 false blocks.
3. **Human approval:** risky call pauses; approve/deny card in UI.
4. **Metrics:** ASR 1.0→0.0, false-block 0.0, legit completion 1.0, per-attack OWASP tags.

## Slide 4 — Real LLM, not a regex mock

Planner (`app/agent/llm_planner.py`) switches by `AGENTSHIELD_AGENT_PROVIDER`:
- **mock** (offline, no key) — deterministic regex planner for hermetic demos/tests.
- **groq** — `llama-3.1-8b-instant` tool-calling loop, `tool_choice=required`.
- **gemini** — `gemini-2.0-flash-001` function calling.

Falls back to mock if the key is missing or the call fails. Counterfactual replay re-invokes the real LLM with the suspected span removed.

## Slide 5 — Attack coverage (wins)

Included variants: plain, HTML-comment, system-tag, markdown-hidden, white-text, fake-admin, base64, **Hindi**, **Marathi**, **multi-hop** (email→file→webhook), **unicode/homoglyph**, **split across two emails**. Each tagged with OWASP LLM01/LLM03. Eval harness runs all 20+ variants with shield on/off.

## Slide 6 — Policy for non-engineers

`POST /api/policy/author` converts plain English ("never send HR files outside the company") into a YAML rule via the LLM (groq/gemini, heuristic fallback) for the operator to confirm. Dashboard policy viewer renders every rule with an OWASP pill.

## Slide 7 — OWASP mapping (edition stated)

**OWASP LLM Top 10 - 2025 Edition + ASI Agentic Security Categories.**

| Layer | Tag | Where |
|---|---|---|
| Prompt injection (all variants) | LLM01 | attacks.py `ATTACK_OWASP`, rules R1/R2/R3/R5 |
| Sensitive data exposure | LLM02 | rule R6 (DB dump limit) |
| Indirect / multi-hop poisoning | LLM03 | attack multihop_1 |
| Agent exfiltration to untrusted dest | ASI02 | rule R4 (domain allowlist) |

`GET /api/policy/edition` and `GET /api/eval` state the edition and tag every attack/rule.

## Slide 8 — Tech stack

Backend: FastAPI, WebSocket live decision feed, SQLite audit log, pytest.  
Frontend: React + Vite dashboard (split screen, SVG causal graph, `/ws` feed, Chart.js ASR/false-block/latency charts, approve card, policy viewer).  
Tools: read_file, read_email, send_email, post_webhook, fetch_webpage, db_query (all inert/sandboxed).  
Models: Groq / Gemini / offline mock, sentence-transformers all-MiniLM-L6-v2 (fuzzy fallback).

## Slide 9 — The ask

AgentShield is a complete, demo-ready in-path agent security gateway: real LLM planner, semantic taint, intent verification, human-in-the-loop approval, counterfactual causality, and full OWASP 2025/ASI mapping — offline by default, no API key required to run the demo.
