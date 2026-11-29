
import os

import httpx

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field


router = APIRouter(prefix="/api/auth")

DISCORD_API = "https://discord.com/api/v10"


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
# VERIFY DISCORD USER
# ============================================================

async def verify_discord_user(access_token: str):

    try:

        async with httpx.AsyncClient(
            timeout=15.0
        ) as client:

            response = await client.get(

                f"{DISCORD_API}/users/@me",

                headers={
                    "Authorization":
                        f"Bearer {access_token}"
                }

            )

    except httpx.RequestError:

        raise HTTPException(
            status_code=502,
            detail="Unable to verify Discord user."
        )

    if response.status_code != 200:

        raise HTTPException(
            status_code=401,
            detail="Invalid or expired Discord authorization."
        )

    return response.json()


# ============================================================
# VERIFY SERVER MEMBERSHIP
# ============================================================

async def verify_guild_membership(
    access_token: str,
    guild_id: str
):

    if not guild_id.isdigit():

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

    if response.status_code != 200:

        raise HTTPException(
            status_code=403,
            detail="Server membership could not be verified."
        )

    return response.json()
