
import os
import logging

import httpx

from fastapi import HTTPException


DISCORD_API = "https://discord.com/api/v10"

ADMINISTRATOR = 1 << 3

logger = logging.getLogger(__name__)


# ============================================================
# VALIDATE DISCORD ID
# ============================================================

def validate_discord_id(value):

    value = str(value)

    if (

        not value.isascii()

        or not value.isdigit()

        or len(value) > 20

        or not 0 < int(value) < 2**64
    ):

        raise HTTPException(

            status_code=400,

            detail="Invalid Discord ID."
        )

    return value


# ============================================================
# VERIFY LIVE REVIEWER PERMISSIONS
# ============================================================

async def require_verification_reviewer(
    guild_id,
    reviewer_id
):

    guild_id = validate_discord_id(
        guild_id
    )

    reviewer_id = validate_discord_id(
        reviewer_id
    )

    token = os.environ.get(
        "DISCORD_TOKEN"
    )

    if not token:

        raise HTTPException(

            status_code=503,

            detail=(
                "Reviewer authorization "
                "is unavailable."
            )
        )

    headers = {

        "Authorization": f"Bot {token}"
    }

    try:

        async with httpx.AsyncClient(
            timeout=10.0
        ) as client:


            # ================================================
            # VERIFY CURRENT SERVER MEMBERSHIP
            # ================================================

            member_response = await client.get(

                f"{DISCORD_API}/guilds/"
                f"{guild_id}/members/{reviewer_id}",

                headers=headers
            )

            if member_response.status_code == 404:

                raise HTTPException(

                    status_code=403,

                    detail=(
                        "You are no longer a "
                        "member of this server."
                    )
                )

            member_response.raise_for_status()

            member = member_response.json()

            if (

                str(
                    member.get("user", {}).get("id")
                ) != reviewer_id

                or member.get("pending", False)
            ):

                raise HTTPException(

                    status_code=403,

                    detail="Invalid server membership."
                )


            # ================================================
            # RETRIEVE CURRENT SERVER PERMISSIONS
            # ================================================

            guild_response = await client.get(

                f"{DISCORD_API}/guilds/{guild_id}",

                headers=headers
            )

            guild_response.raise_for_status()

            guild = guild_response.json()

            if str(guild.get("id")) != guild_id:

                raise HTTPException(

                    status_code=403,

                    detail="Invalid server."
                )


            # ================================================
            # SERVER OWNER AUTHORIZATION
            # ================================================

            if str(guild.get("owner_id")) == reviewer_id:

                return {

                    "guild_id": guild_id,

                    "reviewer_id": reviewer_id,

                    "is_owner": True,

                    "is_admin": True
                }


            # ================================================
            # ADMINISTRATOR ROLE AUTHORIZATION
            # ================================================

            role_ids = {

                str(role_id)

                for role_id in member.get(
                    "roles",
                    []
                )

            } | {guild_id}

            is_admin = any(

                str(role["id"]) in role_ids

                and bool(

                    int(role["permissions"])
                    & ADMINISTRATOR
                )

                for role in guild.get(
                    "roles",
                    []
                )
            )

            if not is_admin:

                raise HTTPException(

                    status_code=403,

                    detail=(
                        "Only the server owner "
                        "and administrators can "
                        "review Bingo requests."
                    )
                )

            return {

                "guild_id": guild_id,

                "reviewer_id": reviewer_id,

                "is_owner": False,

                "is_admin": True
            }


    # ========================================================
    # HANDLE DISCORD AUTHORIZATION FAILURES
    # ========================================================

    except (
        httpx.HTTPError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError
    ) as error:

        logger.warning(

            "[BINGO REVIEWER AUTH] "
            "Permission verification failed: %s",

            type(error).__name__
        )

        raise HTTPException(

            status_code=503,

            detail=(

                "Unable to verify your current "
                "administrator permissions. "
                "Please try again later."
            )
        ) from error
