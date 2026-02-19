"""Dropbox OAuth2 PKCE flow — one-time setup, token persisted to token_store."""
from __future__ import annotations

import json
import os
import webbrowser
from pathlib import Path

from loguru import logger
from dotenv import load_dotenv

load_dotenv()

_ROOT = Path(__file__).parents[1]
_TOKEN_FILE = _ROOT / "config" / "token_store" / "dropbox_token.json"


def get_dropbox_client():
    """Return an authenticated Dropbox client, running OAuth flow if needed."""
    import dropbox
    from dropbox import DropboxOAuth2FlowNoRedirect

    app_key = os.getenv("DROPBOX_APP_KEY", "")
    app_secret = os.getenv("DROPBOX_APP_SECRET", "")
    refresh_token = os.getenv("DROPBOX_REFRESH_TOKEN", "")

    # Prefer refresh token from env (e.g. from .env file)
    if refresh_token and app_key and app_secret:
        return dropbox.Dropbox(
            app_key=app_key,
            app_secret=app_secret,
            oauth2_refresh_token=refresh_token,
        )

    # Fall back to stored token file
    if _TOKEN_FILE.exists():
        data = json.loads(_TOKEN_FILE.read_text())
        if data.get("refresh_token"):
            return dropbox.Dropbox(
                app_key=data.get("app_key", app_key),
                app_secret=data.get("app_secret", app_secret),
                oauth2_refresh_token=data["refresh_token"],
            )

    # Run OAuth flow
    if not app_key or not app_secret:
        raise ValueError(
            "DROPBOX_APP_KEY and DROPBOX_APP_SECRET must be set in .env\n"
            "Create an app at https://www.dropbox.com/developers/apps"
        )

    auth_flow = DropboxOAuth2FlowNoRedirect(
        app_key,
        app_secret,
        token_access_type="offline",
    )
    authorize_url = auth_flow.start()
    print(f"\nOpening Dropbox authorization URL:\n{authorize_url}\n")
    webbrowser.open(authorize_url)
    auth_code = input("Paste the authorization code here: ").strip()
    result = auth_flow.finish(auth_code)

    # Save token
    _TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    _TOKEN_FILE.write_text(json.dumps({
        "refresh_token": result.refresh_token,
        "app_key": app_key,
        "app_secret": app_secret,
    }))
    logger.info(f"Dropbox token saved to {_TOKEN_FILE}")

    return dropbox.Dropbox(
        app_key=app_key,
        app_secret=app_secret,
        oauth2_refresh_token=result.refresh_token,
    )


if __name__ == "__main__":
    print("Running Dropbox OAuth2 setup...")
    dbx = get_dropbox_client()
    account = dbx.users_get_current_account()
    print(f"Success! Authenticated as: {account.name.display_name}")
    print(f"Token saved to: {_TOKEN_FILE}")
