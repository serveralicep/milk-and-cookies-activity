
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

async def _fetch_champion_role_state(
    guild_id,
    role_id,
    expected_user_id=None
):
    token = os.environ.get("DISCORD_TOKEN")

    if not token:
        return {"status": "updating"}

    headers = {"Authorization": f"Bot {token}"}

    guild_id = str(guild_id)
    role_id = str(role_id)

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:

            response = await client.get(
                f"{DISCORD_API}/guilds/{guild_id}/roles",
                headers=headers
            )

            response.raise_for_status()

            role = next(
                (
                    item for item in response.json()
                    if str(item["id"]) == role_id
                ),
                None
            )

            if role is None:
                return {"status": "updating"}

            holders = []
            after = "0"

            while True:

                response = await client.get(
                    f"{DISCORD_API}/guilds/{guild_id}/members",
                    headers=headers,
                    params={"limit": 1000, "after": after}
                )

                response.raise_for_status()
                members = response.json()

                for member in members:

                    if role_id in member.get("roles", []):

                        holders.append(
                            str(member["user"]["id"])
                        )

                        if len(holders) > 1:
                            return {"status": "updating"}

                if len(members) < 1000:
                    break

                after = str(
                    max(int(m["user"]["id"]) for m in members)
                )

            if not holders and expected_user_id is None:
                return {"status": "unclaimed"}

            if (
                len(holders) != 1
                or holders[0] != str(expected_user_id)
            ):
                return {"status": "updating"}

            profile = await get_member_profile(
                client,
                guild_id,
                holders[0]
            )

            return {
                "status": "assigned",
                "user_id": holders[0],
                "role_name": role["name"],
                "display_name": (profile or {}).get("display_name"),
                "avatar_url": (profile or {}).get("avatar_url")
            }

    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return {"status": "updating"}

CHAMPION_CACHE_TTL = 15
champion_cache = {}
champion_locks = {}


async def get_champion_role_state(
    guild_id,
    role_id,
    expected_user_id=None
):
    guild_id = str(guild_id)

    key = (
        guild_id,
        str(role_id),
        str(expected_user_id)
        if expected_user_id is not None
        else None
    )

    lock = champion_locks.setdefault(
        guild_id,
        asyncio.Lock()
    )

    async with lock:

        now = time.monotonic()

        for old_key, cached in list(champion_cache.items()):
            if cached[0] <= now:
                champion_cache.pop(old_key, None)

        cached = champion_cache.get(key)

        if cached is not None:
            return dict(cached[1])

        result = await _fetch_champion_role_state(
            guild_id,
            role_id,
            expected_user_id
        )

        champion_cache[key] = (
            time.monotonic() + CHAMPION_CACHE_TTL,
            result
        )

        return dict(result)
