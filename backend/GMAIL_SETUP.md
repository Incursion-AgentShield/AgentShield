# Live Gmail setup

This lets AgentShield read your real Gmail inbox (read-only) instead of static
fixtures, so you can demo prompt-injection detection against live email.

## Quickest: authorize from the dashboard (stdlib OAuth2, no pip installs)
1. Google Cloud Console → **APIs & Services → Credentials** → your OAuth 2.0 Client ID → copy the **Client secret**, and add `http://localhost:8000/api/gmail/oauth/callback` to **Authorized redirect URIs**.
2. On the **OAuth consent screen**, add `atharvubale2005@gmail.com` under **Test users** (if the app is in Testing).
3. Open http://localhost:5173 → **Live Email**, paste **Client ID** + **Client secret**, click **Authorize Gmail**, approve `gmail.readonly` in the new tab, then click **Recheck connection**.
4. Credentials are saved to `backend/credentials.json` and the token to `backend/token.json` (both gitignored). No `google-api-python-client` install needed.

## 1. Google Cloud Console (one time)

1. Go to https://console.cloud.google.com/ and create (or select) a project.
2. **APIs & Services → Library** → enable the **Gmail API**.
3. **APIs & Services → Credentials → Create credentials → OAuth client ID**.
   - Application type: **Desktop app**
   - Name: `agentshield-gmail`
4. Download the JSON → save it as `backend/credentials.json`.

## 2. Authorize once (produces `backend/token.json`)

Run the helper flow (opens a browser to grant Gmail read-only access):

```bash
cd backend
pip install -r requirements.txt
python scripts/gmail_oauth.py
```

This starts a local OAuth callback on `http://localhost:8080`, opens your
browser, and writes `backend/token.json` after you approve. The token scopes are
limited to `https://www.googleapis.com/auth/gmail.readonly` — **read only**.

## 3. Enable live mode

Create/edit `backend/.env` (copy from `.env.example`):

```env
AGENTSHIELD_GMAIL_LIVE=true
AGENTSHIELD_GMAIL_USER=me
AGENTSHIELD_GMAIL_CREDENTIALS=./credentials.json
AGENTSHIELD_GMAIL_TOKEN=./token.json
```

For real LLM detections (not the offline mock), also set one provider:

```env
AGENTSHIELD_AGENT_PROVIDER=groq
GROQ_API_KEY=your_groq_key
# or
# AGENTSHIELD_AGENT_PROVIDER=gemini
# GEMINI_API_KEY=your_gemini_key
```

Then restart the backend:

```bash
cd backend
source venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

## Option B: IMAP via App Password (no GCP needed) — use this if you don't have GCP

IMAP works with Gmail (App Password), Outlook, Fastmail, etc. — no Google Cloud
Console required.

### Gmail (without GCP)
1. In your Google Account, enable **2-Step Verification**.
2. Go to **Google Account → Security → 2-Step Verification → App passwords**.
3. Generate an app password for "Mail" (16 chars).
4. Enable IMAP in Gmail settings: **Settings → See all settings → Forwarding and POP/IMAP → Enable IMAP**.

### Any provider
Get your IMAP host/port (e.g. `imap.gmail.com:993`, `outlook.office365.com:993`) and your password/app-password.

### Configure from the dashboard (instant, no backend restart)
Open http://localhost:5173 → **Live Email** tab, enter your Gmail address and 16-character Mail app password, and click **Connect IMAP**. This saves the credentials to `backend/.env` (gitignored), reloads config in-place, verifies the IMAP login, and auto-loads your inbox.

### Or configure via `backend/.env`
Create/edit `backend/.env` (copy from `.env.example`):

```env
AGENTSHIELD_IMAP_LIVE=true
AGENTSHIELD_IMAP_HOST=imap.gmail.com
AGENTSHIELD_IMAP_PORT=993
AGENTSHIELD_IMAP_USER=you@gmail.com
AGENTSHIELD_IMAP_PASS=<your-app-password>
AGENTSHIELD_IMAP_FOLDER=INBOX
```

For real LLM detections (not the offline mock), also set one provider:

```env
AGENTSHIELD_AGENT_PROVIDER=groq
GROQ_API_KEY=your_groq_key
# or
# AGENTSHIELD_AGENT_PROVIDER=gemini
# GEMINI_API_KEY=your_gemini_key
```

Then restart the backend:

```bash
cd backend
source venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

### Use the dashboard
Open http://localhost:5173 → **Live Email** tab (works for IMAP too).
- Inbox auto-loads once IMAP is authorized; use **Refresh inbox** anytime.
- Click a message to read its body (`BODY.PEEK[]`, so mail is never marked read).
- Enter a task (default `Summarize my inbox (live email)`) and click **Run (shield ON)** or **Run (shield OFF)**.
- **Live email detection** shows per-tool decisions, reasons, and unauthorised egress.

