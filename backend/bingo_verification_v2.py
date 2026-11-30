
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

