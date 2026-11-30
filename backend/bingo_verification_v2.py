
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


