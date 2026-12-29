"""One-time OAuth2 helper to produce backend/token.json for live Gmail read-only access.

Run:  python scripts/gmail_oauth.py
Then approve in the browser. Writes backend/token.json.
"""
import os
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CREDENTIALS = os.path.join(BACKEND_DIR, "credentials.json")
TOKEN = os.path.join(BACKEND_DIR, "token.json")
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
PORT = 8080


class Handler(BaseHTTPRequestHandler):
    code = None

    def do_GET(self):
        qs = parse_qs(urlparse(self.path).query)
        if "code" in qs:
            Handler.code = qs["code"][0]
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Authorized! You can close this tab.")
        else:
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b"No code in callback")

    def log_message(self, *args):
        pass


def main():
    if not os.path.exists(CREDENTIALS):
        sys.exit(f"Missing {CREDENTIALS}. See GMAIL_SETUP.md step 1.")

    from google_auth_oauthlib.flow import InstalledAppFlow  # type: ignore

    flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS, SCOPES)
    # Use a local server port for the redirect URI
    flow.redirect_uri = f"http://localhost:{PORT}/"
    auth_url, _ = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )
    print(f"Opening browser: {auth_url}")
    webbrowser.open(auth_url)

    # Exchange the code manually via a tiny callback server.
    server = HTTPServer(("localhost", PORT), Handler)
    print(f"Waiting for OAuth callback on http://localhost:{PORT}/ ...")
    server.handle_request()  # block until one request
    server.server_close()

    if not Handler.code:
        sys.exit("OAuth callback did not contain a code.")

    flow.fetch_token(code=Handler.code)
    with open(TOKEN, "w") as f:
        f.write(flow.credentials.to_json())
    print(f"Wrote {TOKEN}. You can now set AGENTSHIELD_GMAIL_LIVE=true.")


if __name__ == "__main__":
    main()
