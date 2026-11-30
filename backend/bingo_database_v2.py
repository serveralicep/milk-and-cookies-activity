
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
    
# ============================================================
# COLLECTION CHALLENGE POOL
# ============================================================

def lock_collection(conn, guild_id, collection_id):

    row = conn.execute("""
        SELECT *
        FROM bingo_collections
        WHERE guild_id = %s
        AND collection_id = %s
        FOR UPDATE
    """, (
        str(guild_id),
        str(collection_id)
    )).fetchone()

    if row is None:
        raise ValueError(
            "Bingo collection not found."
        )

    return format_collection(row)


def required_challenges(collection):

    config = collection["config"]

    if config.get("board_size", 5) != 5:
        raise ValueError(
            "Only 5 x 5 boards are currently supported."
        )

    return (
        24
        if config.get("free_space", True)
        else 25
    )


# ============================================================
# GET COLLECTION CHALLENGES
# ============================================================

def get_challenges(guild_id, collection_id):

    with connect() as conn:

        rows = conn.execute("""
            SELECT challenge_id, challenge
            FROM bingo_challenges

            WHERE guild_id = %s
            AND collection_id = %s

            ORDER BY challenge_id

        """, (
            str(guild_id),
            str(collection_id)
        )).fetchall()

        return [
            {
                "id": row["challenge_id"],
                "text": row["challenge"]
            }
            for row in rows
        ]


# ============================================================
# VALIDATE CHALLENGE TEXT
# ============================================================

def clean_challenge(text):

    text = text.strip()

    if not 1 <= len(text) <= 80:

        raise ValueError(
            "Challenges must contain "
            "between 1 and 80 characters."
        )

    if "\n" in text or "\r" in text:

        raise ValueError(
            "Enter one challenge per line."
        )

    return text


# ============================================================
# ADD COLLECTION CHALLENGES
# ============================================================

def add_challenges(
    guild_id,
    collection_id,
    challenges
):

    guild_id = str(guild_id)
    collection_id = str(collection_id)

    challenges = [
        clean_challenge(text)
        for text in challenges
    ]

    added = 0

    with connect() as conn:

        lock_collection(
            conn,
            guild_id,
            collection_id
        )

        rows = conn.execute("""
            SELECT challenge
            FROM bingo_challenges
            WHERE guild_id = %s
            AND collection_id = %s
        """, (
            guild_id,
            collection_id
        )).fetchall()

        existing = {
            row["challenge"].casefold()
            for row in rows
        }

        for text in challenges:

            if text.casefold() in existing:
                continue

            conn.execute("""
                INSERT INTO bingo_challenges (
                    guild_id,
                    collection_id,
                    challenge
                )

                VALUES (%s, %s, %s)

            """, (
                guild_id,
                collection_id,
                text
            ))

            existing.add(text.casefold())

            added += 1

    return added


# ============================================================
# EDIT COLLECTION CHALLENGE
# ============================================================

def edit_challenge(
    guild_id,
    collection_id,
    challenge_id,
    text
):

    text = clean_challenge(text)

    guild_id = str(guild_id)
    collection_id = str(collection_id)
    challenge_id = int(challenge_id)

    with connect() as conn:

        lock_collection(
            conn,
            guild_id,
            collection_id
        )

        rows = conn.execute("""
            SELECT challenge_id, challenge
            FROM bingo_challenges

            WHERE guild_id = %s
            AND collection_id = %s

        """, (
            guild_id,
            collection_id
        )).fetchall()

        for row in rows:

            if (
                row["challenge_id"] != challenge_id

                and row["challenge"].casefold()
                == text.casefold()
            ):

                raise ValueError(
                    "This challenge already exists "
                    "in the collection."
                )

        result = conn.execute("""
            UPDATE bingo_challenges

            SET challenge = %s

            WHERE guild_id = %s
            AND collection_id = %s
            AND challenge_id = %s

        """, (
            text,
            guild_id,
            collection_id,
            challenge_id
        ))

        return result.rowcount == 1


# ============================================================
# DELETE COLLECTION CHALLENGE
# ============================================================

def delete_challenge(
    guild_id,
    collection_id,
    challenge_id
):

    guild_id = str(guild_id)
    collection_id = str(collection_id)

    with connect() as conn:

        collection = lock_collection(
            conn,
            guild_id,
            collection_id
        )

        row = conn.execute("""
            SELECT COUNT(*) AS total
            FROM bingo_challenges

            WHERE guild_id = %s
            AND collection_id = %s

        """, (
            guild_id,
            collection_id
        )).fetchone()

        required = required_challenges(
            collection
        )

        if (
            collection["is_published"]
            and row["total"] <= required
        ):

            raise ValueError(
                f"Published collections must retain "
                f"at least {required} challenges. "
                f"Add another challenge before deleting."
            )

        result = conn.execute("""
            DELETE FROM bingo_challenges

            WHERE guild_id = %s
            AND collection_id = %s
            AND challenge_id = %s

        """, (
            guild_id,
            collection_id,
            int(challenge_id)
        ))

        return result.rowcount == 1


# ============================================================
# GENERATE COLLECTION BOARD
# ============================================================

def generate_board(guild_id, collection_id):

    with connect() as conn:

        collection = lock_collection(
            conn,
            guild_id,
            collection_id
        )

        rows = conn.execute("""
            SELECT challenge
            FROM bingo_challenges

            WHERE guild_id = %s
            AND collection_id = %s

            ORDER BY challenge_id

        """, (
            str(guild_id),
            str(collection_id)
        )).fetchall()

        challenges = [
            row["challenge"]
            for row in rows
        ]

        required = required_challenges(
            collection
        )

        if len(challenges) < required:

            raise ValueError(
                f"This collection needs at least "
                f"{required} challenges."
            )

        board = random.sample(
            challenges,
            required
        )

        completed = []

        if collection["config"].get(
            "free_space",
            True
        ):

            board.insert(12, None)

            completed.append(12)

        return {
            "board": board,
            "completed": completed
        }

