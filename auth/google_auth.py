"""Google OAuth2 — one-time setup for Drive + Gmail, auto-refresh on subsequent runs."""
from __future__ import annotations

import json
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from loguru import logger

_SCOPES = [
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/gmail.readonly",
]

_ROOT = Path(__file__).parents[1]
_CREDS_FILE = _ROOT / "config" / "google_credentials.json"
_TOKEN_FILE = _ROOT / "config" / "token_store" / "google_token.json"


def get_credentials() -> Credentials:
    """Return valid Google credentials, running OAuth flow if needed."""
    creds: Credentials | None = None

    if _TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(_TOKEN_FILE), _SCOPES)

    if creds and creds.valid:
        return creds

    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            _save_token(creds)
            return creds
        except Exception as exc:
            logger.warning(f"Token refresh failed: {exc}. Re-running auth flow.")

    if not _CREDS_FILE.exists():
        raise FileNotFoundError(
            f"Google credentials file not found: {_CREDS_FILE}\n"
            "Download it from Google Cloud Console:\n"
            "  APIs & Services → Credentials → Create OAuth 2.0 Client ID → Desktop app\n"
            "Enable 'Google Drive API' and 'Gmail API' in Google Cloud Console first."
        )

    flow = InstalledAppFlow.from_client_secrets_file(str(_CREDS_FILE), _SCOPES)
    creds = flow.run_local_server(port=0)
    _save_token(creds)
    logger.info(f"Google OAuth token saved to {_TOKEN_FILE}")
    return creds


def _save_token(creds: Credentials) -> None:
    _TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    _TOKEN_FILE.write_text(creds.to_json())


if __name__ == "__main__":
    print("Running Google OAuth2 setup...")
    creds = get_credentials()
    print(f"Success! Token saved to: {_TOKEN_FILE}")
    print("You can now use Google Drive and Gmail sources.")
