"""One-time LinkedIn login. Prints the access token and your person ID.

    python scripts/get_token.py

Needs LINKEDIN_CLIENT_ID and LINKEDIN_CLIENT_SECRET in .env, and this exact
redirect URL added to your LinkedIn app (Auth tab): http://localhost:8000/callback
Re-run it when the token expires (LinkedIn member tokens are reported to last ~60 days).
"""
import os
import secrets
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

CLIENT_ID = os.environ["LINKEDIN_CLIENT_ID"]
CLIENT_SECRET = os.environ["LINKEDIN_CLIENT_SECRET"]
REDIRECT = "http://localhost:8000/callback"
SCOPE = "openid profile w_member_social"
state = secrets.token_urlsafe(16)
result: dict = {}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        result["code"] = q.get("code", [""])[0]
        result["state"] = q.get("state", [""])[0]
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Done. You can close this tab and return to the terminal.")

    def log_message(self, *args):
        pass


auth_url = "https://www.linkedin.com/oauth/v2/authorization?" + urllib.parse.urlencode(
    {
        "response_type": "code",
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT,
        "state": state,
        "scope": SCOPE,
    }
)
print("Opening browser. If it does not open, visit:\n", auth_url)
webbrowser.open(auth_url)
HTTPServer(("localhost", 8000), Handler).handle_request()

if result.get("state") != state or not result.get("code"):
    raise SystemExit("Login failed or state mismatch.")

tok = requests.post(
    "https://www.linkedin.com/oauth/v2/accessToken",
    data={
        "grant_type": "authorization_code",
        "code": result["code"],
        "redirect_uri": REDIRECT,
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
    },
    timeout=30,
)
tok.raise_for_status()
access = tok.json()
me = requests.get(
    "https://api.linkedin.com/v2/userinfo",
    headers={"Authorization": f"Bearer {access['access_token']}"},
    timeout=30,
)
me.raise_for_status()

print("\nAdd these to .env (and later to GitHub secrets):")
print(f"LINKEDIN_ACCESS_TOKEN={access['access_token']}")
print(f"LINKEDIN_PERSON_ID={me.json()['sub']}")
print(f"\nToken lifetime reported by LinkedIn: {access.get('expires_in')} seconds")
