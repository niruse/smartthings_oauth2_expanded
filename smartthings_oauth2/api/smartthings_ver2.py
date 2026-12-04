"""SmartThings OAuth2 token refresh.

Nothing here is printed or logged: the response holds the access and refresh tokens.
"""
import requests

TOKEN_URL = "https://api.smartthings.com/oauth/token"
TIMEOUT = 30  # seconds


class TokenRefreshError(Exception):
    """SmartThings did not give a new token. The message never contains a secret."""


def refresh_smartthings_token(client_id, client_secret, refresh_token):
    """Swap the refresh token for a new access token (and a new refresh token).

    The client secret goes only in the Basic auth header, not in the body.
    """
    try:
        response = requests.post(
            TOKEN_URL,
            auth=(client_id, client_secret),
            data={
                "grant_type": "refresh_token",
                "client_id": client_id,
                "refresh_token": refresh_token,
            },
            timeout=TIMEOUT,
        )
    except requests.RequestException as err:
        raise TokenRefreshError(f"could not reach SmartThings ({type(err).__name__})") from None

    try:
        data = response.json()
    except ValueError:
        data = {}
    if response.status_code != 200 or "access_token" not in data or "refresh_token" not in data:
        # error / error_description are OAuth error codes, never tokens
        reason = data.get("error_description") or data.get("error") or "no token in the answer"
        raise TokenRefreshError(f"HTTP {response.status_code}: {reason}")
    return data
