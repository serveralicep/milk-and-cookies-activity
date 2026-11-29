

import os
import time
import hashlib
import asyncio
import logging

from datetime import datetime, timezone
from collections import OrderedDict

import httpx


from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field


router = APIRouter(prefix="/api/auth")

DISCORD_API = "https://discord.com/api/v10"


# ============================================================
# AUTHENTICATION CACHE
# ============================================================

AUTH_CACHE_TTL = 300

AUTH_CACHE_MAX_SIZE = 2048

AUTH_CACHE = OrderedDict()

AUTH_LOCK = asyncio.Lock()

logger = logging.getLogger(__name__)



# ============================================================
# REQUEST MODELS
# ============================================================

class TokenRequest(BaseModel):

    code: str = Field(
        min_length=1,
        max_length=2048
    )


# ============================================================
# DISCORD TOKEN EXCHANGE
# ============================================================

@router.post("/token")
async def exchange_token(request: TokenRequest):

    client_id = os.environ.get(
        "DISCORD_CLIENT_ID"
    )

    client_secret = os.environ.get(
        "DISCORD_CLIENT_SECRET"
    )

    if not client_id or not client_secret:

        raise HTTPException(
            status_code=503,
            detail="Discord authentication is not configured."
        )

    try:

        async with httpx.AsyncClient(
            timeout=15.0
        ) as client:

            response = await client.post(

                f"{DISCORD_API}/oauth2/token",

                data={
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "grant_type": "authorization_code",
                    "code": request.code
                },

                headers={
                    "Content-Type":
                        "application/x-www-form-urlencoded"
                }

            )

    except httpx.RequestError:

        raise HTTPException(
            status_code=502,
            detail="Unable to connect to Discord."
        )

    if response.status_code != 200:

        raise HTTPException(
            status_code=401,
            detail="Discord authorization failed."
        )

    token_data = response.json()

    access_token = token_data.get(
        "access_token"
    )

    if not access_token:

        raise HTTPException(
            status_code=502,
            detail="Discord did not return an access token."
        )

    return {
        "access_token": access_token
    }



# ============================================================
# VERIFY DISCORD APPLICATION AUTHORIZATION
# ============================================================

REQUIRED_SCOPES = {
    "identify",
    "guilds.members.read"
}


async def verify_discord_user(access_token: str):

    client_id = os.environ.get(
        "DISCORD_CLIENT_ID"
    )

    if not client_id:

        raise HTTPException(
            status_code=503,
            detail="Discord authentication is not configured."
        )

    if not access_token or len(access_token) > 4096:

        raise HTTPException(
            status_code=401,
            detail="Invalid Discord authorization."
        )

    try:

        async with httpx.AsyncClient(
            timeout=15.0
        ) as client:

            response = await client.get(

                f"{DISCORD_API}/oauth2/@me",

                headers={
                    "Authorization":
                        f"Bearer {access_token}"
                }

            )

    except httpx.RequestError:

        raise HTTPException(
            status_code=502,
            detail="Unable to verify Discord authorization."
        )

    if response.status_code in (401, 403):

        raise HTTPException(
            status_code=401,
            detail="Invalid or expired Discord authorization."
        )

    if response.status_code != 200:

        raise HTTPException(
            status_code=503,
            detail="Discord authorization verification is unavailable."
        )

    authorization = response.json()

    # Verify that the token belongs to Milk and Cookies.

    application = authorization.get(
        "application",
        {}
    )

    if str(application.get("id")) != str(client_id):

        raise HTTPException(
            status_code=401,
            detail="This authorization belongs to another application."
        )

    # Verify the required OAuth permissions.

    scopes = set(
        authorization.get("scopes") or []
    )

    if not REQUIRED_SCOPES.issubset(scopes):

        raise HTTPException(
            status_code=403,
            detail="Required Discord permissions are missing."
        )

    # Retrieve the authenticated user's identity.

    user = authorization.get("user")

    if not isinstance(user, dict):

        raise HTTPException(
            status_code=401,
            detail="Discord user identity could not be verified."
        )

    user_id = str(
        user.get("id", "")
    )

    if not user_id.isascii() or not user_id.isdigit():

        raise HTTPException(
            status_code=401,
            detail="Invalid Discord user identity."
        )

    return user


# ============================================================
# VERIFY SERVER MEMBERSHIP
# ============================================================

async def verify_guild_membership(
    access_token: str,
    guild_id: str,
    expected_user_id: str
):

    guild_id = str(guild_id)

    expected_user_id = str(expected_user_id)

    if (
        not guild_id.isascii()
        or not guild_id.isdigit()
        or len(guild_id) > 20
        or not 0 < int(guild_id) < 2**64
    ):

        raise HTTPException(
            status_code=400,
            detail="Invalid server ID."
        )

    try:

        async with httpx.AsyncClient(
            timeout=15.0
        ) as client:

            response = await client.get(

                f"{DISCORD_API}/users/@me/guilds/{guild_id}/member",

                headers={
                    "Authorization":
                        f"Bearer {access_token}"
                }

            )

    except httpx.RequestError:

        raise HTTPException(
            status_code=502,
            detail="Unable to verify server membership."
        )

    if response.status_code == 401:

        raise HTTPException(
            status_code=401,
            detail="Invalid or expired Discord authorization."
        )

    if response.status_code in (403, 404):

        raise HTTPException(
            status_code=403,
            detail="You are not authorized to access this server."
        )

    if response.status_code != 200:

        raise HTTPException(
            status_code=503,
            detail="Server membership verification is unavailable."
        )

    member = response.json()

    member_user = member.get("user")

    if not isinstance(member_user, dict):

        raise HTTPException(
            status_code=403,
            detail="Server member identity could not be verified."
        )

    member_user_id = str(
        member_user.get("id", "")
    )

    if member_user_id != expected_user_id:

        raise HTTPException(
            status_code=403,
            detail="Server member identity does not match."
        )

    if member.get("pending"):

        raise HTTPException(
            status_code=403,
            detail="Please complete the server's membership screening."
        )

    return member
    
# ============================================================
# CACHED DISCORD SESSION VERIFICATION
# ============================================================

async def verify_discord_session(
    access_token: str,
    guild_id: str
):

    if not access_token or len(access_token) > 4096:

        raise HTTPException(
            status_code=401,
            detail="Invalid Discord authorization."
        )

    guild_id = str(guild_id)

    if (
        not guild_id.isascii()
        or not guild_id.isdigit()
        or len(guild_id) > 20
        or not 0 < int(guild_id) < 2**64
    ):

        raise HTTPException(
            status_code=400,
            detail="Invalid server ID."
        )

    token_hash = hashlib.sha256(
        access_token.encode("utf-8")
    ).hexdigest()

    cache_key = (token_hash, guild_id)

    async with AUTH_LOCK:

        now = time.monotonic()

        cached = AUTH_CACHE.get(cache_key)

        if cached:

            if cached["expires_at"] > now:

                AUTH_CACHE.move_to_end(cache_key)

                return cached["user"].copy()

            AUTH_CACHE.pop(cache_key, None)

        # Verify Discord application and user identity.

        user = await verify_discord_user(
            access_token
        )

        # Verify membership in the requested server.

        await verify_guild_membership(
            access_token,
            guild_id,
            str(user["id"])
        )

        # Remove expired cache entries.

        now = time.monotonic()

        expired_keys = [

            key

            for key, entry in AUTH_CACHE.items()

            if entry["expires_at"] <= now

        ]

        for key in expired_keys:

            AUTH_CACHE.pop(key, None)

        # Store the verified session.

        AUTH_CACHE[cache_key] = {
            "user": user.copy(),
            "expires_at": now + AUTH_CACHE_TTL
        }

        AUTH_CACHE.move_to_end(cache_key)

        # Prevent unlimited cache growth.

        while len(AUTH_CACHE) > AUTH_CACHE_MAX_SIZE:

            AUTH_CACHE.popitem(last=False)

        return user.copy()

