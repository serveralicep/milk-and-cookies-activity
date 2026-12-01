
import os
import time
import asyncio
import httpx


DISCORD_API = "https://discord.com/api/v10"

DISCORD_CDN = "https://cdn.discordapp.com"

CACHE_TTL = 300

member_cache = {}

request_limit = asyncio.Semaphore(3)


# ============================================================
# DEFAULT AVATAR
# ============================================================

def default_avatar(user_id):

    index = (int(user_id) >> 22) % 6

    return (
        f"{DISCORD_CDN}/embed/avatars/{index}.png"
    )


# ============================================================
# RETRIEVE DISCORD MEMBER
# ============================================================

async def get_member_profile(
    client,
    guild_id,
    user_id
):

    guild_id = str(guild_id)
    user_id = str(user_id)

    cache_key = (guild_id, user_id)

    cached = member_cache.get(cache_key)

    if cached:

        expires_at, profile = cached

        if time.monotonic() < expires_at:

            return profile

    token = os.environ.get("DISCORD_TOKEN")

    if not token:

        return None

    async with request_limit:

        try:

            response = await client.get(

                f"{DISCORD_API}/guilds/"
                f"{guild_id}/members/{user_id}",

                headers={
                    "Authorization": f"Bot {token}"
                }

            )

        except httpx.RequestError:

            return None

    if response.status_code != 200:

        return None

    member = response.json()

    user = member.get("user", {})

    display_name = (

        member.get("nick")

        or user.get("global_name")

        or user.get("username")

        or "Unknown Player"

    )

    member_avatar = member.get("avatar")

    user_avatar = user.get("avatar")

    if member_avatar:

        avatar_url = (

            f"{DISCORD_CDN}/guilds/{guild_id}/"

            f"users/{user_id}/avatars/"

            f"{member_avatar}.png?size=128"

        )

    elif user_avatar:

        avatar_url = (

            f"{DISCORD_CDN}/avatars/"

            f"{user_id}/{user_avatar}.png?size=128"

        )

    else:

        avatar_url = default_avatar(user_id)

    profile = {

        "display_name": display_name,
        "username": user.get("username"),

        "avatar_url": avatar_url

    }

    member_cache[cache_key] = (

        time.monotonic() + CACHE_TTL,

        profile

    )

    return profile


# ============================================================
# RETRIEVE MULTIPLE MEMBER PROFILES
# ============================================================

async def get_member_profiles(
    guild_id,
    user_ids
):

    user_ids = list(dict.fromkeys(
        str(user_id)
        for user_id in user_ids
    ))

    async with httpx.AsyncClient(
        timeout=5.0
    ) as client:

        results = await asyncio.gather(

            *[

                get_member_profile(
                    client,
                    guild_id,
                    user_id
                )

                for user_id in user_ids

            ]

        )

    return {

        user_id: profile

        for user_id, profile in zip(
            user_ids,
            results
        )

        if profile is not None

    }
