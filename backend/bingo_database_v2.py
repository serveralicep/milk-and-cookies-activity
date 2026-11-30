
import os
import uuid
import random

import psycopg

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


DATABASE_URL = os.environ.get("SUPABASE_DB_URL")


# ============================================================
# DEFAULT COLLECTION SETTINGS
# ============================================================

DEFAULT_COLLECTION_CONFIG = {
    "free_space": True,
    "board_size": 5,
    "theme": "ivory_lace",
    "completion_symbol": "♥",
    "publication_enabled": True,
    "verification_required": True,
    "publication_channel_id": None,
    "verification_channel_id": None
}


# ============================================================
# DATABASE CONNECTION
# ============================================================

def connect():

    if not DATABASE_URL:
        raise RuntimeError(
            "SUPABASE_DB_URL is missing."
        )

    return psycopg.connect(
        DATABASE_URL,
        connect_timeout=5,
        options=(
            "-c statement_timeout=5000 "
            "-c lock_timeout=3000"
        ),
        row_factory=dict_row
    )


# ============================================================
# COLLECTION FORMATTING
# ============================================================

def format_collection(row):

    if row is None:
        return None

    collection = dict(row)

    collection["collection_id"] = str(
        collection["collection_id"]
    )

    collection["config"] = {
        **DEFAULT_COLLECTION_CONFIG,
        **(collection.get("config") or {})
    }

    return collection


# ============================================================
# GLOBAL SERVER SETTINGS
# ============================================================

def get_settings(guild_id):

    with connect() as conn:

        row = conn.execute("""
            SELECT config
            FROM bingo_settings
            WHERE guild_id = %s
        """, (
            str(guild_id),
        )).fetchone()

        return row["config"] if row else {}


def update_settings(guild_id, changes):

    with connect() as conn:

        row = conn.execute("""
            INSERT INTO bingo_settings (
                guild_id,
                config
            )
            VALUES (%s, %s)

            ON CONFLICT (guild_id)
            DO UPDATE SET
                config = bingo_settings.config
                    || EXCLUDED.config,

                updated_at = CURRENT_TIMESTAMP

            RETURNING config
        """, (
            str(guild_id),
            Jsonb(changes)
        )).fetchone()

        return row["config"]


# ============================================================
# LIST BINGO COLLECTIONS
# ============================================================

def get_collections(
    guild_id,
    published_only=True
):

    with connect() as conn:

        rows = conn.execute("""
            SELECT *
            FROM bingo_collections

            WHERE guild_id = %s

            AND (
                %s = FALSE
                OR is_published = TRUE
            )

            ORDER BY
                display_order,
                created_at,
                collection_id

        """, (
            str(guild_id),
            published_only
        )).fetchall()

        return [
            format_collection(row)
            for row in rows
        ]


# ============================================================
# GET INDIVIDUAL COLLECTION
# ============================================================

def get_collection(
    guild_id,
    collection_id,
    published_only=True
):

    with connect() as conn:

        row = conn.execute("""
            SELECT *
            FROM bingo_collections

            WHERE guild_id = %s

            AND collection_id = %s

            AND (
                %s = FALSE
                OR is_published = TRUE
            )

        """, (
            str(guild_id),
            str(collection_id),
            published_only
        )).fetchone()

        return format_collection(row)


# ============================================================
# GET DEFAULT RAID BINGO COLLECTION
# ============================================================

def get_default_collection(guild_id):

    with connect() as conn:

        row = conn.execute("""
            SELECT *
            FROM bingo_collections

            WHERE guild_id = %s

            AND is_published = TRUE

            ORDER BY
                CASE
                    WHEN slug = 'raid-bingo'
                    THEN 0
                    ELSE 1
                END,

                display_order,
                created_at,
                collection_id

            LIMIT 1

        """, (
            str(guild_id),
        )).fetchone()

        return format_collection(row)


# ============================================================
# CREATE BINGO COLLECTION
# ============================================================

def create_collection(
    guild_id,
    name,
    description=""
):

    name = name.strip()
    description = description.strip()

    if not 1 <= len(name) <= 60:

        raise ValueError(
            "Collection names must contain "
            "between 1 and 60 characters."
        )

    if len(description) > 500:

        raise ValueError(
            "Descriptions cannot exceed "
            "500 characters."
        )

    collection_id = str(uuid.uuid4())

    slug = f"collection-{collection_id}"

    with connect() as conn:

        row = conn.execute("""
            INSERT INTO bingo_collections (

                collection_id,
                guild_id,
                name,
                slug,
                description,
                config,
                is_published,
                show_on_hub

            )

            VALUES (
                %s, %s, %s, %s,
                %s, %s, FALSE, TRUE
            )

            RETURNING *

        """, (
            collection_id,
            str(guild_id),
            name,
            slug,
            description,
            Jsonb(DEFAULT_COLLECTION_CONFIG)
        )).fetchone()

        return format_collection(row)


# ============================================================
# RESOLVE COLLECTION PUBLICATION CHANNEL
# ============================================================

def get_publication_channel(
    guild_id,
    collection_id
):

    collection = get_collection(
        guild_id,
        collection_id
    )

    if collection is None:
        return None

    config = collection["config"]

    if not config.get(
        "publication_enabled",
        True
    ):
        return None

    settings = get_settings(guild_id)

    return (
        config.get("publication_channel_id")
        or settings.get("publication_channel_id")
    )


# ============================================================
# RESOLVE COLLECTION VERIFICATION CHANNEL
# ============================================================

def get_verification_channel(
    guild_id,
    collection_id
):

    collection = get_collection(
        guild_id,
        collection_id
    )

    if collection is None:
        return None

    config = collection["config"]

    settings = get_settings(guild_id)

    return (
        config.get("verification_channel_id")
        or settings.get("verification_channel_id")
    )
