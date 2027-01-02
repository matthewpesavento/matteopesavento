"""Strava refresh-token bootstrap.

If AUTH_CODE is set (workflow_dispatch input), exchange it for a new
refresh token with activity:read_all scope, encrypt it with a Fernet
key derived from STRAVA_CLIENT_SECRET, and save the ciphertext to
data/strava_refresh_token.enc. Otherwise, if that file exists,
decrypt it. Either way the resulting token is placed in the
STRAVA_REFRESH_TOKEN environment variable for fetch_strava.py.
"""
import base64
import hashlib
import os

import requests
from cryptography.fernet import Fernet

ENC_PATH = "data/strava_refresh_token.enc"


def _fernet():
    key = base64.urlsafe_b64encode(
        hashlib.sha256(os.environ["STRAVA_CLIENT_SECRET"].encode()).digest()
    )
    return Fernet(key)


_code = os.environ.get("AUTH_CODE", "").strip()
if _code:
    _resp = requests.post(
        "https://www.strava.com/oauth/token",
        data={
            "client_id": os.environ["STRAVA_CLIENT_ID"],
            "client_secret": os.environ["STRAVA_CLIENT_SECRET"],
            "code": _code,
            "grant_type": "authorization_code",
        },
    )
    _resp.raise_for_status()
    _new_token = _resp.json()["refresh_token"]
    os.makedirs("data", exist_ok=True)
    with open(ENC_PATH, "wb") as _f:
        _f.write(_fernet().encrypt(_new_token.encode()))
    os.environ["STRAVA_REFRESH_TOKEN"] = _new_token
    print("Exchanged auth code; saved encrypted refresh token.")
elif os.path.exists(ENC_PATH):
    with open(ENC_PATH, "rb") as _f:
        _ciphertext = _f.read().strip()
    os.environ["STRAVA_REFRESH_TOKEN"] = _fernet().decrypt(_ciphertext).decode()
    print("Using encrypted refresh token.")
