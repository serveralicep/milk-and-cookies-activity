import os
import httpx

from fastapi import HTTPException

from backend.bingo_reviewer_auth import (
    validate_discord_id,
    require_verification_reviewer,
)


DISCORD_API = "https://discord.com/api/v10"

ADMINISTRATOR = 1 << 3
MANAGE_ROLES = 1 << 28

# Only allow ordinary, non-moderation permissions.
SAFE_PERMISSIONS = sum(
    1 << bit for bit in (
        6, 9, 10, 11, 12, 14, 15,
        16, 17, 18, 20, 21, 25,
        26, 31, 35, 36, 37, 38,
        42, 45, 46, 49, 50, 51
    )
)


async def require_reward_owner(session):

    auth = await require_verification_reviewer(
        session["guild_id"],
        session["user_id"]
    )

    if auth.get("is_owner") is not True:

        raise HTTPException(
            403,
            "Only the server owner can configure Bingo rewards."
        )


def role_rank(role):

    return (
        int(role["position"]),
        -int(role["id"])
    )


async def get_eligible_reward_roles(guild_id):

    guild_id = validate_discord_id(guild_id)

    token = os.environ.get("DISCORD_TOKEN")

    if not token:

        raise HTTPException(
            503,
            "Discord role validation is unavailable."
        )

    headers = {
        "Authorization": f"Bot {token}"
    }

    try:

        async with httpx.AsyncClient(
            timeout=15
        ) as client:

            async def fetch(path):

                response = await client.get(
                    DISCORD_API + path,
                    headers=headers
                )

                response.raise_for_status()

                return response.json()

            bot = await fetch("/users/@me")

            member = await fetch(
                f"/guilds/{guild_id}/members/{bot['id']}"
            )

            roles = await fetch(
                f"/guilds/{guild_id}/roles"
            )

            channels = await fetch(
                f"/guilds/{guild_id}/channels"
            )

        bot_role_ids = {
            str(role_id)
            for role_id in member.get("roles", [])
        } | {guild_id}

        bot_roles = [
            role for role in roles
            if str(role["id"]) in bot_role_ids
        ]

        if not bot_roles:
            return []

        permissions = 0

        for role in bot_roles:
            permissions |= int(role["permissions"])

        if not permissions & (
            ADMINISTRATOR | MANAGE_ROLES
        ):

            raise HTTPException(
                409,
                "The bot requires Manage Roles permission."
            )

        highest = max(
            bot_roles,
            key=role_rank
        )

        eligible = []

        for role in roles:

            role_id = str(role["id"])

            if role_id == guild_id:
                continue

            if role.get("managed"):
                continue

            if role_rank(role) >= role_rank(highest):
                continue

            if int(role["permissions"]) & ~SAFE_PERMISSIONS:
                continue

            unsafe_overwrite = any(
                str(overwrite.get("id")) == role_id
                and overwrite.get("type") == 0
                and bool(
                    int(overwrite.get("allow", "0"))
                    & ~SAFE_PERMISSIONS
                )
                for channel in channels
                for overwrite in channel.get(
                    "permission_overwrites", []
                )
            )

            if unsafe_overwrite:
                continue

            eligible.append(role)

        eligible.sort(
            key=role_rank,
            reverse=True
        )

        return [
            {
                "id": str(role["id"]),
                "name": role["name"],
                "color": role.get("color", 0)
            }
            for role in eligible
        ]

    except (
        httpx.HTTPError,
        ValueError,
        KeyError,
        TypeError
    ) as error:

        raise HTTPException(
            503,
            "Unable to validate Discord reward roles."
        ) from error


async def validate_reward_role(guild_id, role_id):

    role_id = validate_discord_id(role_id)

    roles = await get_eligible_reward_roles(
        guild_id
    )

    if not any(
        role["id"] == role_id
        for role in roles
    ):

        raise HTTPException(
            409,
            "This role is not eligible for automatic rewards."
        )

    return role_id
