"""Who is calling?

On AWS the browser signs in with Amazon Cognito and sends its access token.
We ask Cognito who the token belongs to (GetUser) and cache the answer for a
few minutes. Locally, a demo token "dev:<email>" is accepted instead.
"""
import hashlib
import time

from . import config


class AuthError(Exception):
    pass


_cache = {}


def _cognito_user(token):
    import boto3

    hit = _cache.get(token)
    if hit and hit[2] > time.monotonic():
        return hit[0], hit[1]
    client = boto3.client("cognito-idp", region_name=config.settings.region)
    try:
        res = client.get_user(AccessToken=token)
    except Exception as exc:  # expired, revoked or forged token
        raise AuthError("Please sign in again.") from exc
    attrs = {a["Name"]: a["Value"] for a in res.get("UserAttributes", [])}
    uid = attrs.get("sub") or res["Username"]
    email = attrs.get("email", "")
    if len(_cache) > 500:
        _cache.clear()
    _cache[token] = (uid, email, time.monotonic() + 300)
    return uid, email


def user_from_headers(headers):
    value = headers.get("authorization") or headers.get("Authorization") or ""
    if not value.lower().startswith("bearer "):
        raise AuthError("Please sign in.")
    token = value[7:].strip()
    if config.settings.auth_mode == "cognito":
        return _cognito_user(token)
    if not token.startswith("dev:") or "@" not in token:
        raise AuthError("Please sign in.")
    email = token[4:].strip().lower()
    uid = "dev-" + hashlib.sha1(email.encode()).hexdigest()[:12]
    return uid, email
