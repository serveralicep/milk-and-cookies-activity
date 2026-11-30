
import os
import json
import httpx

from starlette.concurrency import run_in_threadpool

from backend import bingo_database as db

from backend.bingo_renderer import render_bingo_card

from backend.discord_members import get_member_profiles


DISCORD_API = "https://discord.com/api/v10"

BINGO_COLOR = int("C9C7C5", 16)

BINGO_DECORATION = "୨୧ ─────── ♡ ─────── ୨୧"


# ============================================================
# PUBLISH BINGO CARD
# ============================================================


async def publish_bingo_card(
    guild_id,
    user_id,
    expected_card_id=None
):

    if os.environ.get(
        "BINGO_PUBLICATION_ENABLED",
        "false"
    ).strip().lower() != "true":

        return {
            "status": "publication_disabled"
        }

    guild_id = str(guild_id)
    user_id = str(user_id)

    token = os.environ.get("DISCORD_TOKEN")

    if not token:

        return {
            "status": "not_configured"
        }



    reservation = await run_in_threadpool(
        db.reserve_publication,
        guild_id,
        user_id,
        expected_card_id
    )

    if reservation["status"] != "reserved":

        return reservation

    card = reservation["card"]
    
    card_id = reservation["card_id"]

    lines = reservation["lines"]

    channel_id = reservation["channel_id"]

    send_started = False

    message_id = None

    headers = {
        "Authorization": f"Bot {token}"
    }

    try:

        # Verify the destination channel.

        async with httpx.AsyncClient(
            timeout=20.0
        ) as client:

            channel_response = await client.get(

                f"{DISCORD_API}/channels/{channel_id}",

                headers=headers

            )

            channel_response.raise_for_status()

            channel = channel_response.json()

            if (
                str(channel.get("guild_id")) != guild_id
                or channel.get("type") != 0
            ):

                await run_in_threadpool(
                    db.fail_publication,
                    guild_id,
                    user_id,
                    card_id,
                    lines,
                    False
                )

                return {
                    "status": "invalid_channel"
                }

            # Retrieve the member's display name.

            profiles = await get_member_profiles(
                guild_id,
                [user_id]
            )

            profile = profiles.get(
                user_id,
                {}
            )

            username = profile.get(
                "display_name",
                "Bingo Player"
            )

            # Render the saved Bingo card.

            image = await run_in_threadpool(
                render_bingo_card,
                card,
                username
            )

            completed = len(
                card["completed"]
            )

            blackout = completed == 25

            # Create the Discord announcement.

            embed = {

                "title": (
                    "♡ Bingo Blackout! ♡"
                    if blackout
                    else "♡ We Have a Bingo! ♡"
                ),

                "description": (

                    f"{BINGO_DECORATION}\n\n"

                    f"Congratulations <@{user_id}>!\n\n"

                    f"**Bingo Lines:** {lines}/12\n"

                    f"**Completed Squares:** "
                    f"{completed}/25"

                ),

                "color": BINGO_COLOR,

                "image": {
                    "url":
                        "attachment://bingo-card.png"
                },

                "footer": {
                    "text":
                        "Milk and Cookies • Bingo Club"
                }

            }

            payload = {

                "embeds": [embed],

                "allowed_mentions": {
                    "parse": []
                },

                "attachments": [
                    {
                        "id": 0,
                        "filename": "bingo-card.png"
                    }
                ]

            }

            # Upload the card to Discord.

            send_started = True

            response = await client.post(

                f"{DISCORD_API}/channels/"
                f"{channel_id}/messages",

                headers=headers,

                data={
                    "payload_json": json.dumps(payload)
                },

                files={

                    "files[0]": (

                        "bingo-card.png",

                        image.getvalue(),

                        "image/png"

                    )

                }

            )

            if response.status_code in (
                400, 401, 403, 404, 413, 429
            ):

                await run_in_threadpool(
                    db.fail_publication,
                    guild_id,
                    user_id,
                    card_id,
                    lines,
                    False
                )

                return {

                    "status": "failed",

                    "discord_status":
                        response.status_code

                }

            response.raise_for_status()

            message = response.json()

            message_id = str(
                message["id"]
            )

        # Confirm the publication in Supabase.

        confirmed = await run_in_threadpool(
            db.confirm_publication,
            guild_id,
            user_id,
            card_id,
            lines,
            message_id
        )
        if not confirmed:

            await run_in_threadpool(
                db.fail_publication,
                guild_id,
                user_id,
                card_id,
                lines,
                True
            )

            return {
                "status": "uncertain"
            }

        return {

            "status": "published",

            "message_id": message_id,

            "message_url": (

                f"https://discord.com/channels/"

                f"{guild_id}/{channel_id}/{message_id}"

            ),

            "lines": lines

        }

    except Exception as error:

        print(

            "[BINGO PUBLICATION ERROR]",

            type(error).__name__

        )

        if message_id:

            print(

                "[BINGO PUBLICATION RECOVERY]",

                guild_id,

                user_id,

                lines,

                message_id

            )

        try:

            await run_in_threadpool(
                db.fail_publication,
                guild_id,
                user_id,
                card_id,
                lines,
                send_started
            )

        except Exception as recovery_error:

            print(

                "[BINGO RECOVERY ERROR]",

                type(recovery_error).__name__

            )

            return {
                "status": "uncertain"
            }

        return {

            "status": (
                "uncertain"
                if send_started
                else "failed"
            )

        }
