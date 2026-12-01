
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
# VERIFICATION FEATURE FLAG
# ============================================================

def verification_enabled():

    return (

        os.environ.get(

            "BINGO_VERIFICATION_ENABLED",

            "false"

        ).strip().lower() == "true"

    )


# ============================================================
# BINGO LINE LABELS
# ============================================================

LINE_LABELS = {

    0: "Row 1",
    1: "Row 2",
    2: "Row 3",
    3: "Row 4",
    4: "Row 5",

    5: "Column 1",
    6: "Column 2",
    7: "Column 3",
    8: "Column 4",
    9: "Column 5",

    10: "Diagonal ↘",
    11: "Diagonal ↙"

}


def format_requested_lines(lines):

    return "\n".join(

        f"♡ {LINE_LABELS[index]}"

        for index in sorted(set(lines))

        if index in LINE_LABELS

    )


# ============================================================
# VERIFICATION BUTTONS
# ============================================================

def verification_components(
    request_id,
    disabled=False
):

    return [

        {

            "type": 1,

            "components": [

                {

                    "type": 2,

                    "style": 3,

                    "label": "Approve",

                    "custom_id": (
                        f"bingo_verify:approve:{request_id}"
                    ),

                    "disabled": disabled

                },

                {

                    "type": 2,

                    "style": 4,

                    "label": "Reject",

                    "custom_id": (
                        f"bingo_verify:reject:{request_id}"
                    ),

                    "disabled": disabled

                }

            ]

        }

    ]


# ============================================================
# VERIFICATION STATUS LABELS
# ============================================================

def verification_status_label(status):

    labels = {

        "pending": "Awaiting approval",

        "approved": "Approved",

        "rejected": "Rejected"

    }

    return labels.get(
        status,
        "Unknown"
    )
    
# ============================================================
# VALIDATE VERIFICATION CHANNEL
# ============================================================

VIEW_CHANNEL = 1 << 10

ADMINISTRATOR = 1 << 3


async def validate_verification_channel(
    client,
    guild_id,
    channel_id,
    token
):

    guild_id = str(guild_id)

    channel_id = str(channel_id)

    headers = {
        "Authorization": f"Bot {token}"
    }

    response = await client.get(

        f"{DISCORD_API}/channels/{channel_id}",

        headers=headers
    )

    response.raise_for_status()

    channel = response.json()

    if str(channel.get("guild_id")) != guild_id:

        return {
            "status": "invalid_channel"
        }

    if channel.get("type") != 0:

        return {
            "status": "invalid_channel"
        }

    overwrites = channel.get(
        "permission_overwrites",
        []
    )

    everyone_denied = False

    for overwrite in overwrites:

        if (

            str(overwrite["id"]) == guild_id

            and overwrite["type"] == 0
        ):

            denied = int(
                overwrite.get("deny", "0")
            )

            allowed = int(
                overwrite.get("allow", "0")
            )

            everyone_denied = (

                bool(denied & VIEW_CHANNEL)

                and not bool(
                    allowed & VIEW_CHANNEL
                )
            )

            break

    if not everyone_denied:

        return {
            "status": "channel_not_private"
        }


    # ========================================================
    # CHECK ROLE PERMISSIONS
    # ========================================================

    roles_response = await client.get(

        f"{DISCORD_API}/guilds/{guild_id}/roles",

        headers=headers
    )

    roles_response.raise_for_status()

    roles = {

        str(role["id"]): role

        for role in roles_response.json()
    }


    # ========================================================
    # IDENTIFY THE BOT
    # ========================================================

    bot_response = await client.get(

        f"{DISCORD_API}/users/@me",

        headers=headers
    )

    bot_response.raise_for_status()

    bot_id = str(
        bot_response.json()["id"]
    )


    # ========================================================
    # CHECK EXPLICIT CHANNEL ACCESS
    # ========================================================

    for overwrite in overwrites:

        target_id = str(overwrite["id"])

        allowed = int(
            overwrite.get("allow", "0")
        )

        if not allowed & VIEW_CHANNEL:

            continue

        if overwrite["type"] == 0:

            role = roles.get(target_id)

            if role is None:

                return {
                    "status": "channel_not_private"
                }

            permissions = int(
                role.get("permissions", "0")
            )

            if permissions & ADMINISTRATOR:

                continue

            tags = role.get("tags") or {}

            if str(tags.get("bot_id")) == bot_id:

                continue

            return {
                "status": "channel_not_private"
            }

        elif overwrite["type"] == 1:

            if target_id == bot_id:

                continue

            return {
                "status": "channel_not_private"
            }

        else:

            return {
                "status": "channel_not_private"
            }

    return {

        "status": "valid",

        "channel_id": channel_id,

        "channel_name": channel.get(
            "name",
            "Verification"
        )
    }
    
# ============================================================
# DELIVER VERIFICATION REQUEST
# ============================================================

async def deliver_verification_request(
    guild_id,
    collection_id,
    request_id
):

    if not verification_enabled():

        return {
            "status": "verification_disabled"
        }

    token = os.environ.get("DISCORD_TOKEN")

    if not token:

        return {
            "status": "not_configured"
        }

    guild_id = str(guild_id)

    collection_id = str(collection_id)

    request_id = str(request_id)

    request = await run_in_threadpool(

        db.get_verification_request,

        guild_id,

        collection_id,

        request_id
    )

    if request is None:

        return {
            "status": "not_found"
        }

    if request["status"] != "pending":

        return {
            "status": "already_reviewed"
        }

    
    if request.get("message_id"):

        buttons_activated = await activate_verification_buttons(

            guild_id,

            collection_id,

            request_id
        )

        return {

            "status": "already_delivered",

            "message_id": request["message_id"],

            "buttons_activated": buttons_activated
        }

    collection = await run_in_threadpool(

        db.get_collection,

        guild_id,

        collection_id,

        False
    )

    if collection is None:

        return {
            "status": "not_found"
        }

    channel_id = request.get("channel_id")

    if not channel_id:

        return {
            "status": "no_channel"
        }

    user_id = str(request["user_id"])

    collection_name = collection["name"]

    headers = {
        "Authorization": f"Bot {token}"
    }

    
    # Reserve this delivery exclusively.

    reservation = await run_in_threadpool(

        db.reserve_verification_delivery,

        guild_id,

        collection_id,

        request_id
    )

    if reservation["status"] != "reserved":

        return reservation

    request = reservation["request"]

    send_started = False

    message_id = None


    async def record_delivery_failure(
        uncertain=False,
        error_code="delivery_failed"
    ):

        try:

            return await run_in_threadpool(

                db.fail_verification_delivery,

                guild_id,

                collection_id,

                request_id,

                uncertain,

                error_code
            )

        except Exception as error:

            logger.error(

                "[BINGO VERIFICATION RECOVERY] "
                "request=%s error=%s",

                request_id,

                type(error).__name__
            )

            return False


    try:


        async with httpx.AsyncClient(
            timeout=20.0
        ) as client:


            # ================================================
            # VALIDATE PRIVATE CHANNEL
            # ================================================

            validation = await validate_verification_channel(

                client,

                guild_id,

                channel_id,

                token
            )

            
            if validation["status"] != "valid":

                recorded = await record_delivery_failure(

                    False,

                    validation["status"]
                )

                if not recorded:

                    return {

                        "status": "delivery_uncertain",

                        "request_id": request_id
                    }

                return validation



            # ================================================
            # RETRIEVE MEMBER PROFILE
            # ================================================

            profiles = await get_member_profiles(

                guild_id,

                [user_id]
            )

            profile = profiles.get(user_id, {})
            username = (

                profile.get("display_name")

                or "Bingo Player"
            )


            # ================================================
            # PREPARE SAVED CARD SNAPSHOT
            # ================================================

            completed = request["completed"]

            requested_lines = request["requested_lines"]

            detected_count = db.count_bingo_lines(
                completed
            )

            card = {

                "board": request["board"],

                "completed": completed,

                "lines": detected_count
            }

            verified_count = await run_in_threadpool(db.snapshot_verified_count, guild_id, collection_id, user_id, request["card_id"], completed)

            image = await run_in_threadpool(

                render_bingo_card,

                card,

                username,

                collection_name,

                verified_count
            )


            # ================================================
            # CREATE VERIFICATION EMBED
            # ================================================

            filename = f"verification-{request_id}.png"
            author = {"name": username}
            if profile.get("avatar_url"):
                author["icon_url"] = profile["avatar_url"]

            embed = {
                "author": author,

                "title": (
                    f"♡ {collection_name} Verification ♡"
                ),

                "description": (

                    f"{BINGO_DECORATION}\n\n"

                    "Has requested "
                    f"Bingo verification.\n\n"

                    "Review the saved card before "
                    "approving or rejecting."
                ),

                "color": BINGO_COLOR,

                "fields": [

                    {

                        "name": "Requested Bingos",

                        "value": str(
                            len(requested_lines)
                        ),

                        "inline": True
                    },

                    {

                        "name": "Status",

                        "value": "Awaiting approval",

                        "inline": True
                    },

                    {

                        "name": "Lines requested",

                        "value": format_requested_lines(
                            requested_lines
                        ),

                        "inline": False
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

                "components": verification_components(

                    request_id,

                    disabled=True
                ),

                "attachments": [

                    {

                        "id": 0,

                        "filename":
                            filename
                    }
                ]
            }


            # ================================================
            # SEND VERIFICATION MESSAGE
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

            
            if response.status_code in (

                400,

                401,

                403,

                404,

                413,

                429
            ):

                recorded = await record_delivery_failure(

                    False,

                    f"discord_http_{response.status_code}"
                )

                return {

                    "status": (

                        "delivery_failed"

                        if recorded

                        else "delivery_uncertain"
                    ),

                    "discord_status":
                        response.status_code,

                    "request_id": request_id
                }

            response.raise_for_status()

            message_id = str(
                response.json()["id"]
            )


        # ====================================================
        # SAVE DISCORD MESSAGE REFERENCE
        # ====================================================

        attached = await run_in_threadpool(

            db.confirm_verification_delivery,

            guild_id,

            collection_id,

            request_id,

            message_id
        )

        if not attached:

            await record_delivery_failure(
                True,
                "confirmation_failed"
            )

            logger.error(

                "[BINGO VERIFICATION RECOVERY] "
                "request=%s channel=%s message=%s",

                request_id,

                channel_id,

                message_id
            )

            return {

                "status": "delivery_uncertain",

                "request_id": request_id
            }

        
        buttons_activated = await activate_verification_buttons(

            guild_id,

            collection_id,

            request_id
        )

        return {

            "status": "delivered",

            "request_id": request_id,

            "message_id": message_id,

            "buttons_activated": buttons_activated,

            "message_url": (

                f"https://discord.com/channels/"

                f"{guild_id}/{channel_id}/{message_id}"
            )
        }


    # ========================================================
    # HANDLE DELIVERY ERRORS
    # ========================================================

    except Exception as error:

        logger.error(

            "[BINGO VERIFICATION ERROR] "
            "request=%s error=%s",

            request_id,

            type(error).__name__
        )

        if message_id:

            logger.error(

                "[BINGO VERIFICATION RECOVERY] "
                "request=%s channel=%s message=%s",

                request_id,

                channel_id,

                message_id
            )

        
        recorded = await record_delivery_failure(

            send_started,

            type(error).__name__
        )

        return {

            "status": (

                "delivery_uncertain"

                if send_started or not recorded

                else "delivery_failed"
            ),

            "request_id": request_id
        }
        
# ============================================================
# ACTIVATE CONFIRMED VERIFICATION BUTTONS
# ============================================================

async def activate_verification_buttons(guild_id, collection_id, request_id):
    # Hold a transaction-scoped lock on a dedicated connection while activating.
    # Concurrent activations return without editing the Discord message.
    conn = None
    try:
        conn = await run_in_threadpool(db.connect)
        def acquire():
            return conn.execute(
                "SELECT pg_try_advisory_xact_lock(hashtextextended(%s, 0)) AS acquired",
                (f"bingo_activation:{guild_id}:{collection_id}:{request_id}",)
            ).fetchone()["acquired"]
        if not await run_in_threadpool(acquire):
            return False
        return await _activate_verification_buttons(guild_id, collection_id, request_id)
    finally:
        if conn is not None:
            await run_in_threadpool(conn.close)


async def _activate_verification_buttons(
    guild_id, collection_id, request_id
):
    if not verification_enabled():
        return False

    token = os.environ.get("DISCORD_TOKEN")
    if not token:
        return False

    guild_id, collection_id, request_id = map(
        str, (guild_id, collection_id, request_id)
    )
    message_id = None

    async def fail(code):
        if message_id:
            try:
                await run_in_threadpool(
                    db.fail_verification_button_activation,
                    guild_id, collection_id, request_id,
                    message_id, code
                )
            except Exception as error:
                logger.warning(
                    "[BINGO ACTIVATION TRACKING] request=%s error=%s",
                    request_id, type(error).__name__
                )
        return False

    try:
        request = await run_in_threadpool(
            db.get_verification_request,
            guild_id, collection_id, request_id
        )
        if (
            not request or request["status"] != "pending"
            or request.get("delivery_status") != "delivered"
            or not request.get("message_id")
            or not request.get("channel_id")
        ):
            return False

        if request.get("buttons_activated"):
            return True

        message_id = str(request["message_id"])
        channel_id = str(request["channel_id"])
        headers = {"Authorization": f"Bot {token}"}
        url = f"{DISCORD_API}/channels/{channel_id}/messages/{message_id}"

        async with httpx.AsyncClient(timeout=20.0) as client:
            validation = await validate_verification_channel(
                client, guild_id, channel_id, token
            )
            if validation["status"] != "valid":
                return await fail(validation["status"])

            response = await client.get(
                f"{DISCORD_API}/users/@me", headers=headers
            )
            response.raise_for_status()
            bot_id = str(response.json()["id"])

            response = await client.get(url, headers=headers)
            response.raise_for_status()
            message = response.json()

            if (
                str(message.get("id")) != message_id
                or not matches_verification_message(
                    message, request_id, channel_id, bot_id
                )
            ):
                return await fail("message_identity_mismatch")

            buttons = [
                button for row in message.get("components", [])
                for button in row.get("components", [])
            ]

            # Never rewrite a reviewed or otherwise unexpected message.
            expected_labels = {
                f"bingo_verify:approve:{request_id}": "Approve",
                f"bingo_verify:reject:{request_id}": "Reject"
            }
            if any(
                button.get("label") != expected_labels.get(button.get("custom_id"))
                for button in buttons
            ):
                return await fail("unexpected_button_labels")

            latest = await run_in_threadpool(
                db.get_verification_request,
                guild_id, collection_id, request_id
            )
            if (
                not latest or latest["status"] != "pending"
                or latest.get("delivery_status") != "delivered"
                or str(latest.get("message_id")) != message_id
                or str(latest.get("channel_id")) != channel_id
            ):
                return False

            if any(button.get("disabled", False) for button in buttons):
                response = await client.patch(
                    url, headers=headers,
                    json={"components": verification_components(
                        request_id, disabled=False
                    )}
                )
                response.raise_for_status()
                updated = response.json()
                if not matches_verification_message(
                    updated, request_id, channel_id, bot_id
                ):
                    return await fail("activation_response_mismatch")
                if any(
                    button.get("disabled", False)
                    or button.get("label") != expected_labels.get(button.get("custom_id"))
                    for row in updated.get("components", [])
                    for button in row.get("components", [])
                ):
                    return await fail("activation_unconfirmed")

            return await run_in_threadpool(
                db.confirm_verification_button_activation,
                guild_id, collection_id, request_id, message_id
            )

    except Exception as error:
        logger.warning(
            "[BINGO VERIFICATION ACTIVATION] request=%s error=%s",
            request_id, type(error).__name__
        )
        return await fail(type(error).__name__)
        
# ============================================================
# VALIDATE EXISTING VERIFICATION MESSAGE
# ============================================================

def matches_verification_message(
    message, request_id, channel_id, bot_id
):
    if (
        str(message.get("channel_id")) != str(channel_id)
        or str(message.get("author", {}).get("id")) != str(bot_id)
        or message.get("webhook_id")
    ):
        return False

    expected_footer = f"Milk and Cookies • Verification {request_id}"
    attachment_match = any(a.get("filename") == f"verification-{request_id}.png" for a in message.get("attachments", []))
    if not attachment_match and not any(
        embed.get("footer", {}).get("text") == expected_footer
        for embed in message.get("embeds", [])
    ):
        return False

    rows = message.get("components", [])
    if len(rows) != 1 or rows[0].get("type") != 1:
        return False
    buttons = rows[0].get("components", [])
    if len(buttons) != 2 or any(b.get("type") != 2 for b in buttons):
        return False

    return {b.get("custom_id") for b in buttons} == {
        f"bingo_verify:approve:{request_id}",
        f"bingo_verify:reject:{request_id}"
    }


# ============================================================
# FIND EXISTING DISCORD VERIFICATION MESSAGE
# ============================================================

async def find_existing_verification_message(
    client,
    guild_id,
    channel_id,
    request_id,
    token
):

    validation = await validate_verification_channel(

        client,

        guild_id,

        channel_id,

        token
    )

    if validation["status"] != "valid":

        return validation

    headers = {

        "Authorization": f"Bot {token}"
    }

    response = await client.get(

        f"{DISCORD_API}/users/@me",

        headers=headers
    )

    response.raise_for_status()

    bot_id = str(
        response.json()["id"]
    )

    before = None

    matches = []

    # Search up to 500 recent channel messages.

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

            if matches_verification_message(

                message,

                request_id,

                channel_id,

                bot_id
            ):

                matches.append(message)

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

    return {

        "status": "found",

        "message_id": str(
            matches[0]["id"]
        )
    }
    
# ============================================================
# RECOVER INTERRUPTED VERIFICATION DELIVERY
# ============================================================

async def recover_verification_delivery(
    guild_id,
    collection_id,
    request_id
):

    if not verification_enabled():

        return {
            "status": "verification_disabled"
        }

    token = os.environ.get("DISCORD_TOKEN")

    if not token:

        return {
            "status": "not_configured"
        }

    guild_id = str(guild_id)

    collection_id = str(collection_id)

    request_id = str(request_id)

    try:

        request = await run_in_threadpool(

            db.get_verification_request,

            guild_id,

            collection_id,

            request_id
        )

        if request is None:

            return {
                "status": "not_found"
            }

        if request["status"] != "pending":

            return {
                "status": "already_reviewed"
            }

        delivery_status = request.get(
            "delivery_status"
        )


        # ====================================================
        # RECOVER EXISTING BUTTON ACTIVATION
        # ====================================================

        if delivery_status == "delivered":

            activated = await activate_verification_buttons(

                guild_id,

                collection_id,

                request_id
            )

            return {

                "status": "already_delivered",

                "request_id": request_id,

                "message_id": request.get("message_id"),

                "buttons_activated": activated
            }


        # ====================================================
        # CHECK RECOVERY ELIGIBILITY
        # ====================================================

        if delivery_status not in (

            "sending",

            "uncertain"
        ):

            return {

                "status": "recovery_not_required",

                "delivery_status": delivery_status
            }

        channel_id = request.get("channel_id")

        if not channel_id:

            return {
                "status": "no_channel"
            }

        channel_id = str(channel_id)


        # ====================================================
        # LOCATE ORIGINAL DISCORD MESSAGE
        # ====================================================

        async with httpx.AsyncClient(

            timeout=20.0

        ) as client:

            discovery = await find_existing_verification_message(

                client,

                guild_id,

                channel_id,

                request_id,

                token
            )

        if discovery["status"] != "found":

            return {

                **discovery,

                "request_id": request_id
            }

        message_id = discovery["message_id"]


        # ====================================================
        # RESTORE DATABASE MESSAGE REFERENCE
        # ====================================================

        recovery = await run_in_threadpool(

            db.reconcile_verification_delivery,

            guild_id,

            collection_id,

            request_id,

            channel_id,

            message_id
        )

        if recovery["status"] not in (

            "recovered",

            "already_delivered"
        ):

            return {

                "status": recovery["status"],

                "request_id": request_id
            }


        # ====================================================
        # ACTIVATE RECOVERED VERIFICATION BUTTONS
        # ====================================================

        activated = await activate_verification_buttons(

            guild_id,

            collection_id,

            request_id
        )

        return {

            "status": recovery["status"],

            "request_id": request_id,

            "message_id": message_id,

            "buttons_activated": activated,

            "message_url": (

                f"https://discord.com/channels/"

                f"{guild_id}/{channel_id}/{message_id}"
            )
        }


    except Exception as error:

        logger.warning(

            "[BINGO VERIFICATION RECOVERY] "
            "request=%s error=%s",

            request_id,

            type(error).__name__
        )

        return {

            "status": "recovery_failed",

            "request_id": request_id
        }
