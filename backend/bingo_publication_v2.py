

import os
import json
import logging

import httpx

from starlette.concurrency import run_in_threadpool

from backend import bingo_database_v2 as db

from backend.bingo_renderer_v2 import render_bingo_card

from backend.discord_members import get_member_profiles


DISCORD_API = "https://discord.com/api/v10"

BINGO_COLOR = int("C9C7C5", 16)

BINGO_DECORATION = "୨୧ ─────── ♡ ─────── ୨୧"

logger = logging.getLogger(__name__)


# ============================================================
# PUBLICATION FEATURE FLAG
# ============================================================

def publication_enabled():

    return (
        os.environ.get(
            "BINGO_PUBLICATION_ENABLED",
            "false"
        ).strip().lower() == "true"
    )


# ============================================================
# PUBLISH COLLECTION BINGO CARD
# ============================================================

async def publish_bingo_card(
    guild_id,
    collection_id,
    user_id,
    expected_card_id
):

    if not publication_enabled():

        return {
            "status": "publication_disabled"
        }

    token = os.environ.get("DISCORD_TOKEN")

    if not token:

        return {
            "status": "not_configured"
        }

    guild_id = str(guild_id)

    collection_id = str(collection_id)

    user_id = str(user_id)


    # ========================================================
    # RESERVE PUBLICATION SNAPSHOT
    # ========================================================

    reservation = await run_in_threadpool(

        db.reserve_publication,

        guild_id,

        collection_id,

        user_id,

        str(expected_card_id)
    )

    if reservation["status"] != "reserved":

        return reservation

    publication_id = reservation["publication_id"]

    collection_name = reservation["collection_name"]

    card = reservation["card"]

    channel_id = reservation["channel_id"]

    detected_count = reservation["lines"]

    verified_count = reservation["verified_count"]

    completed_count = len(card["completed"])

    send_started = False

    message_id = None

    headers = {
        "Authorization": f"Bot {token}"
    }


    # ========================================================
    # RECORD FAILED PUBLICATION
    # ========================================================

    async def record_failure(uncertain):

        try:

            return await run_in_threadpool(

                db.fail_publication,

                guild_id,

                collection_id,

                user_id,

                publication_id,

                uncertain
            )

        except Exception as error:

            logger.error(

                "[BINGO PUBLICATION RECOVERY] "
                "publication=%s error=%s",

                publication_id,

                type(error).__name__
            )

            return False


    try:

        async with httpx.AsyncClient(
            timeout=20.0
        ) as client:


            # ================================================
            # VALIDATE DESTINATION CHANNEL
            # ================================================

            channel_response = await client.get(

                f"{DISCORD_API}/channels/{channel_id}",

                headers=headers
            )

            channel_response.raise_for_status()

            channel = channel_response.json()

            if (

                str(channel.get("guild_id"))
                != guild_id

                or channel.get("type") != 0
            ):

                recorded = await record_failure(False)

                return {

                    "status": (
                        "invalid_channel"
                        if recorded
                        else "uncertain"
                    )
                }


            # ================================================
            # RETRIEVE MEMBER PROFILE
            # ================================================

            profiles = await get_member_profiles(

                guild_id,

                [user_id]
            )

            profile = profiles.get(
                user_id,
                {}
            )

            username = (

                profile.get("display_name")

                or "Bingo Player"
            )


            # ================================================
            # RENDER IMMUTABLE CARD SNAPSHOT
            # ================================================

            image = await run_in_threadpool(

                render_bingo_card,

                card,

                username,

                collection_name,

                verified_count
            )


            # ================================================
            # CREATE DISCORD EMBED
            # ================================================

            filename = f"publication-{publication_id}.png"
            author = {"name": username}
            if profile.get("avatar_url"):
                author["icon_url"] = profile["avatar_url"]

            embed = {
                "author": author,

                "title": (
                    f"♡ {collection_name} ♡"
                ),

                "description": (

                    f"{BINGO_DECORATION}\n\n"

                    "Shared "
                    f"their Bingo card."

                ),

                "color": BINGO_COLOR,

                "fields": [

                    {

                        "name": "Detected Bingos",

                        "value": (
                            f"{detected_count}/12"
                        ),

                        "inline": True
                    },

                    {

                        "name": "Verified Bingos",

                        "value": (
                            f"{verified_count}/12"
                        ),

                        "inline": True
                    },

                    {

                        "name": "Completed Squares",

                        "value": (
                            f"{completed_count}/25"
                        ),

                        "inline": True
                    }
                ],

                "image": {

                    "url":
                        f"attachment://{filename}"
                },

                "footer": {"text": "୨୧ Milk and Cookies ♡"}
            }

            payload = {

                "embeds": [embed],

                "allowed_mentions": {
                    "parse": []
                },

                "attachments": [

                    {

                        "id": 0,

                        "filename":
                            filename
                    }
                ]
            }


            # ================================================
            # SEND CARD TO DISCORD
            # ================================================

            send_started = True

            response = await client.post(

                f"{DISCORD_API}/channels/"
                f"{channel_id}/messages",

                headers=headers,

                data={

                    "payload_json":
                        json.dumps(payload)
                },

                files={

                    "files[0]": (

                        filename,

                        image.getvalue(),

                        "image/png"
                    )
                }
            )


            # ================================================
            # HANDLE DEFINITE DELIVERY FAILURES
            # ================================================

            if response.status_code in (

                400,

                401,

                403,

                404,

                413,

                429
            ):

                recorded = await record_failure(False)

                logger.warning(

                    "[BINGO PUBLICATION FAILED] "
                    "publication=%s status=%s",

                    publication_id,

                    response.status_code
                )

                return {

                    "status": (
                        "failed"
                        if recorded
                        else "uncertain"
                    ),

                    "discord_status":
                        response.status_code
                }

            response.raise_for_status()

            message = response.json()

            message_id = str(message["id"])


        # ====================================================
        # CONFIRM SUCCESSFUL PUBLICATION
        # ====================================================

        confirmed = await run_in_threadpool(

            db.confirm_publication,

            guild_id,

            collection_id,

            user_id,

            publication_id,

            message_id
        )

        if not confirmed:

            logger.error(

                "[BINGO PUBLICATION RECOVERY] "
                "publication=%s channel=%s message=%s",

                publication_id,

                channel_id,

                message_id
            )

            await record_failure(True)

            return {

                "status": "uncertain",

                "publication_id": publication_id
            }

        return {

            "status": "published",

            "publication_id": publication_id,

            "message_id": message_id,

            "message_url": (

                f"https://discord.com/channels/"

                f"{guild_id}/{channel_id}/{message_id}"
            ),

            "lines": detected_count,

            "verified_count": verified_count
        }


    # ========================================================
    # HANDLE UNEXPECTED PUBLICATION ERRORS
    # ========================================================

    except Exception as error:

        logger.error(

            "[BINGO PUBLICATION ERROR] "
            "publication=%s error=%s",

            publication_id,

            type(error).__name__
        )

        if message_id:

            logger.error(

                "[BINGO PUBLICATION RECOVERY] "
                "publication=%s channel=%s message=%s",

                publication_id,

                channel_id,

                message_id
            )

        recorded = await record_failure(
            send_started
        )

        return {

            "status": (

                "uncertain"

                if send_started or not recorded

                else "failed"
            ),

            "publication_id": publication_id
        }
        
# ============================================================
# VALIDATE ORIGINAL PUBLICATION MESSAGE
# ============================================================

def matches_publication_message(
    message,
    publication_id,
    channel_id,
    bot_id
):

    if str(message.get("channel_id")) != str(channel_id):

        return False

    if str(
        message.get("author", {}).get("id")
    ) != str(bot_id):

        return False

    if message.get("webhook_id"):

        return False

    expected_footer = (
        "Milk and Cookies • "
        f"Publication {publication_id}"
    )

    if any(a.get("filename") == f"publication-{publication_id}.png" for a in message.get("attachments", [])):
        return True

    return any(

        embed.get("footer", {}).get("text")
        == expected_footer

        for embed in message.get("embeds", [])
    )


# ============================================================
# LOCATE ORIGINAL PUBLICATION MESSAGE
# ============================================================

async def find_existing_publication_message(
    client,
    guild_id,
    channel_id,
    publication_id,
    token
):

    headers = {
        "Authorization": f"Bot {token}"
    }

    channel_response = await client.get(

        f"{DISCORD_API}/channels/{channel_id}",

        headers=headers
    )

    channel_response.raise_for_status()

    channel = channel_response.json()

    if (

        str(channel.get("guild_id")) != str(guild_id)

        or channel.get("type") != 0
    ):

        return {
            "status": "invalid_channel"
        }

    bot_response = await client.get(

        f"{DISCORD_API}/users/@me",

        headers=headers
    )

    bot_response.raise_for_status()

    bot_id = str(
        bot_response.json()["id"]
    )

    matches = {}

    before = None

    # Search up to 500 recent messages.

    for _ in range(5):

        params = {
            "limit": 100
        }

        if before:

            params["before"] = before

        response = await client.get(

            f"{DISCORD_API}/channels/"
            f"{channel_id}/messages",

            headers=headers,

            params=params
        )

        response.raise_for_status()

        messages = response.json()

        if not messages:

            break

        for message in messages:

            if matches_publication_message(

                message,

                publication_id,

                channel_id,

                bot_id
            ):

                matches[str(message["id"])] = message

        if len(matches) > 1:

            return {
                "status": "duplicate_messages"
            }

        if len(messages) < 100:

            break

        before = str(
            min(
                int(message["id"])
                for message in messages
            )
        )

    if not matches:

        return {
            "status": "message_not_found"
        }

    message_id = next(iter(matches))

    return {

        "status": "found",

        "message_id": message_id,

        "channel_id": str(channel_id),

        "message_url": (

            f"https://discord.com/channels/"

            f"{guild_id}/{channel_id}/{message_id}"
        )
    }

async def recover_publication(guild_id, collection_id, publication_id):
    if not publication_enabled():
        return {"status": "publication_disabled"}
    token = os.environ.get("DISCORD_TOKEN")
    if not token:
        return {"status": "not_configured"}
    from datetime import datetime, timezone, timedelta
    record = await run_in_threadpool(db.get_publication, guild_id, collection_id, publication_id)
    if not record:
        return {"status": "not_found"}
    if record["status"] == "published":
        return {"status": "already_published", "message_id": record["message_id"]}
    if record["status"] not in ("pending", "uncertain"):
        return {"status": "recovery_not_required"}
    if record["status"] == "pending" and record["updated_at"] > datetime.now(timezone.utc)-timedelta(minutes=5):
        return {"status": "processing"}
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            found = await find_existing_publication_message(client, guild_id, record["channel_id"], publication_id, token)
        if found["status"] != "found":
            return found
        confirmed = await run_in_threadpool(db.confirm_publication, guild_id, collection_id, record["user_id"], publication_id, found["message_id"])
        if not confirmed:
            latest = await run_in_threadpool(db.get_publication, guild_id, collection_id, publication_id)
            if not latest or latest["status"] != "published" or str(latest["message_id"]) != found["message_id"]:
                return {"status": "recovery_conflict"}
        return {**found, "status": "recovered"}
    except Exception as error:
        logger.warning("Publication recovery %s: %s", publication_id, type(error).__name__)
        return {"status": "recovery_failed"}
