"""Verifies the frontend's Supabase access token on incoming requests.

We don't verify the JWT signature locally (which would require knowing Supabase's current
signing scheme/secret - legacy HS256 shared secret vs newer asymmetric signing keys). Instead
we ask Supabase itself whether the token is valid via its /auth/v1/user endpoint. One extra
network round-trip per request, but robust and simple - fine at this app's scale.
"""
import httpx
from fastapi import Header, HTTPException

from src.config import settings


class CurrentUser:
    def __init__(self, id: str, email: str | None):
        self.id = id
        self.email = email


DEV_USER = CurrentUser(id="dev-user", email="dev@local")


async def get_current_user(authorization: str | None = Header(default=None)) -> CurrentUser:
    if not settings.REQUIRE_AUTH:
        return DEV_USER

    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing or malformed Authorization header")

    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Missing bearer token")

    if not settings.SUPABASE_URL or not settings.SUPABASE_ANON_KEY:
        raise HTTPException(status_code=500, detail="Auth is not configured on the server")

    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            resp = await client.get(
                f"{settings.SUPABASE_URL}/auth/v1/user",
                headers={
                    "Authorization": f"Bearer {token}",
                    "apikey": settings.SUPABASE_ANON_KEY,
                },
            )
        except httpx.HTTPError as e:
            raise HTTPException(status_code=502, detail=f"Could not reach auth service: {e}") from e

    if resp.status_code != 200:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    data = resp.json()
    user_id = data.get("id")
    if not user_id:
        raise HTTPException(status_code=401, detail="Invalid token payload")

    return CurrentUser(id=user_id, email=data.get("email"))
