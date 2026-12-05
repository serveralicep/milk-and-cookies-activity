import os
import uuid
import random

import psycopg

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from backend import bingo_generation_limits as generation_limits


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
        
# ============================================================
# BINGO LINE DEFINITIONS
# ============================================================

BINGO_LINES = [
    [0, 1, 2, 3, 4],
    [5, 6, 7, 8, 9],
    [10, 11, 12, 13, 14],
    [15, 16, 17, 18, 19],
    [20, 21, 22, 23, 24],

    [0, 5, 10, 15, 20],
    [1, 6, 11, 16, 21],
    [2, 7, 12, 17, 22],
    [3, 8, 13, 18, 23],
    [4, 9, 14, 19, 24],

    [0, 6, 12, 18, 24],
    [4, 8, 12, 16, 20]
]


def get_bingo_lines(completed):

    completed = set(completed)

    return [
        index
        for index, line in enumerate(BINGO_LINES)
        if all(
            square in completed
            for square in line
        )
    ]


def count_bingo_lines(completed):

    return len(
        get_bingo_lines(completed)
    )


# ============================================================
# FORMAT PERSONAL CARD
# ============================================================

def format_card(row):

    if row is None:
        return None

    completed = sorted(
        set(row["completed"])
    )

    detected = get_bingo_lines(
        completed
    )

    return {
        "card_id": str(row["card_id"]),

        "collection_id": str(
            row["collection_id"]
        ),

        "board": row["board"],

        "completed": completed,

        "published_lines": row["published_lines"],

        "detected_lines": detected,

        "lines": len(detected),

        "blackout": len(completed) == 25
    }


# ============================================================
# GET VERIFIED LINES FOR A CARD
# ============================================================

def attach_verified_lines(
    conn,
    guild_id,
    collection_id,
    user_id,
    card
):

    if card is None:
        return None

    rows = conn.execute("""
        SELECT line_index
        FROM bingo_verified_lines

        WHERE guild_id = %s
        AND collection_id = %s
        AND user_id = %s
        AND card_id = %s

        ORDER BY line_index

    """, (
        str(guild_id),
        str(collection_id),
        str(user_id),
        card["card_id"]
    )).fetchall()

    verified = [
        row["line_index"]
        for row in rows
    ]

    card["verified_lines"] = verified

    card["verified_count"] = len(verified)

    return card


# ============================================================
# REQUIRE PUBLISHED COLLECTION
# ============================================================

def require_published_collection(
    conn,
    guild_id,
    collection_id,
    *,
    for_update=True
):

    if for_update:
        collection = lock_collection(conn, guild_id, collection_id)
    else:
        collection = format_collection(conn.execute("""
            SELECT * FROM bingo_collections
            WHERE guild_id = %s AND collection_id = %s
            FOR SHARE
        """, (str(guild_id), str(collection_id))).fetchone())

    if collection is None or not collection["is_published"]:

        raise ValueError(
            "This Bingo collection is not available."
        )

    return collection


# ============================================================
# GENERATE BOARD INSIDE TRANSACTION
# ============================================================

def build_personal_board(
    conn,
    guild_id,
    collection
):

    rows = conn.execute("""
        SELECT challenge
        FROM bingo_challenges

        WHERE guild_id = %s
        AND collection_id = %s

        ORDER BY challenge_id

    """, (
        str(guild_id),
        collection["collection_id"]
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

    return board, completed


# ============================================================
# GET PERSONAL CARD
# ============================================================

def get_card(
    guild_id,
    collection_id,
    user_id
):

    with connect() as conn:

        row = conn.execute("""
            SELECT b.*
            FROM bingo_cards b

            JOIN bingo_collections c
            ON c.guild_id = b.guild_id
            AND c.collection_id = b.collection_id

            WHERE b.guild_id = %s
            AND b.collection_id = %s
            AND b.user_id = %s
            AND c.is_published = TRUE

        """, (
            str(guild_id),
            str(collection_id),
            str(user_id)
        )).fetchone()

        return attach_verified_lines(
            conn,
            guild_id,
            collection_id,
            user_id,
            format_card(row)
        )


# ============================================================
# CREATE PERSONAL CARD
# ============================================================

def create_card(
    guild_id,
    collection_id,
    user_id
):

    guild_id = str(guild_id)
    collection_id = str(collection_id)
    user_id = str(user_id)

    with connect() as conn:

        collection = require_published_collection(
            conn,
            guild_id,
            collection_id
        )

        existing = conn.execute("""
            SELECT *
            FROM bingo_cards

            WHERE guild_id = %s
            AND collection_id = %s
            AND user_id = %s

        """, (
            guild_id,
            collection_id,
            user_id
        )).fetchone()

        if existing:

            return attach_verified_lines(
                conn,
                guild_id,
                collection_id,
                user_id,
                format_card(existing)
            )

        counted_generation = generation_limits.check_generation(
            conn,
            guild_id,
            collection_id,
            user_id,
            initial=True
        )

        board, completed = build_personal_board(
            conn,
            guild_id,
            collection
        )

        row = conn.execute("""
            INSERT INTO bingo_cards (

                guild_id,
                collection_id,
                user_id,
                card_id,
                board,
                completed,
                published_lines

            )

            VALUES (
                %s, %s, %s, %s,
                %s, %s, 0
            )

            RETURNING *

        """, (
            guild_id,
            collection_id,
            user_id,
            str(uuid.uuid4()),
            Jsonb(board),
            Jsonb(completed)
        )).fetchone()

        if counted_generation:
            generation_limits.record_generation(
                conn,
                guild_id,
                collection_id,
                user_id,
                row["card_id"]
            )

        return attach_verified_lines(
            conn,
            guild_id,
            collection_id,
            user_id,
            format_card(row)
        )


# ============================================================
# LOCK ACTIVE PERSONAL CARD
# ============================================================

def lock_personal_card(
    conn,
    guild_id,
    collection_id,
    user_id,
    expected_card_id
):

    row = conn.execute("""
        SELECT *
        FROM bingo_cards

        WHERE guild_id = %s
        AND collection_id = %s
        AND user_id = %s

        FOR UPDATE

    """, (
        str(guild_id),
        str(collection_id),
        str(user_id)
    )).fetchone()

    if row is None:

        raise ValueError(
            "You do not have a Bingo card yet."
        )

    if str(row["card_id"]) != str(
        expected_card_id
    ):

        raise ValueError(
            "Your Bingo card has changed. "
            "Please reload your card."
        )

    return row


# ============================================================
# SAVE SQUARE COMPLETION
# ============================================================

def set_square_completion(
    guild_id,
    collection_id,
    user_id,
    square,
    is_completed,
    expected_card_id
):

    if type(square) is not int or not 0 <= square <= 24:

        raise ValueError(
            "Invalid Bingo square."
        )

    if type(is_completed) is not bool:

        raise ValueError(
            "Invalid completion state."
        )

    with connect() as conn:

        require_published_collection(
            conn,
            guild_id,
            collection_id
        )

        row = lock_personal_card(
            conn,
            guild_id,
            collection_id,
            user_id,
            expected_card_id
        )

        card = format_card(row)

        # Free spaces cannot be unchecked.

        if card["board"][square] is None:

            return attach_verified_lines(
                conn,
                guild_id,
                collection_id,
                user_id,
                card
            )

        completed = set(
            card["completed"]
        )

        if is_completed:

            completed.add(square)

        else:

            completed.discard(square)

        row = conn.execute("""
            UPDATE bingo_cards

            SET completed = %s,
                updated_at = CURRENT_TIMESTAMP

            WHERE guild_id = %s
            AND collection_id = %s
            AND user_id = %s
            AND card_id = %s

            RETURNING *

        """, (
            Jsonb(sorted(completed)),
            str(guild_id),
            str(collection_id),
            str(user_id),
            str(expected_card_id)
        )).fetchone()

        return attach_verified_lines(
            conn,
            guild_id,
            collection_id,
            user_id,
            format_card(row)
        )


# ============================================================
# REGENERATE PERSONAL CARD
# ============================================================

def regenerate_card(
    guild_id,
    collection_id,
    user_id,
    expected_card_id
):

    guild_id = str(guild_id)
    collection_id = str(collection_id)
    user_id = str(user_id)

    with connect() as conn:

        collection = require_published_collection(
            conn,
            guild_id,
            collection_id
        )

        current = lock_personal_card(
            conn,
            guild_id,
            collection_id,
            user_id,
            expected_card_id
        )

        active_publication = conn.execute("""
            SELECT publication_id
            FROM bingo_publications

            WHERE guild_id = %s
            AND collection_id = %s
            AND user_id = %s
            AND card_id = %s

            AND status IN (
                'pending',
                'uncertain'
            )

            LIMIT 1

        """, (
            guild_id,
            collection_id,
            user_id,
            str(current["card_id"])
        )).fetchone()

        if active_publication:

            raise ValueError(
                "A card publication is still "
                "being processed."
            )

        counted_generation = generation_limits.check_generation(
            conn,
            guild_id,
            collection_id,
            user_id,
            initial=False
        )

        board, completed = build_personal_board(
            conn,
            guild_id,
            collection
        )

        # Preserve the previous card.

        conn.execute("""
            INSERT INTO bingo_card_history (

                card_id,
                guild_id,
                collection_id,
                user_id,
                board,
                completed,
                published_lines,
                created_at

            )

            SELECT

                card_id,
                guild_id,
                collection_id,
                user_id,
                board,
                completed,
                published_lines,
                created_at

            FROM bingo_cards

            WHERE guild_id = %s
            AND collection_id = %s
            AND user_id = %s
            AND card_id = %s

        """, (
            guild_id,
            collection_id,
            user_id,
            str(current["card_id"])
        ))

        # Generate a new independent card.

        row = conn.execute("""
            UPDATE bingo_cards

            SET card_id = %s,
                board = %s,
                completed = %s,
                published_lines = 0,
                created_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP

            WHERE guild_id = %s
            AND collection_id = %s
            AND user_id = %s

            RETURNING *

        """, (
            str(uuid.uuid4()),
            Jsonb(board),
            Jsonb(completed),
            guild_id,
            collection_id,
            user_id
        )).fetchone()

        if counted_generation:
            generation_limits.record_generation(
                conn,
                guild_id,
                collection_id,
                user_id,
                row["card_id"]
            )

        return attach_verified_lines(
            conn,
            guild_id,
            collection_id,
            user_id,
            format_card(row)
        )
        
# ============================================================
# UPDATE COLLECTION DETAILS
# ============================================================

def update_collection_details(
    guild_id,
    collection_id,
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

    with connect() as conn:

        lock_collection(
            conn,
            guild_id,
            collection_id
        )

        row = conn.execute("""
            UPDATE bingo_collections

            SET name = %s,
                description = %s,
                updated_at = CURRENT_TIMESTAMP

            WHERE guild_id = %s
            AND collection_id = %s

            RETURNING *

        """, (
            name,
            description,
            str(guild_id),
            str(collection_id)
        )).fetchone()

        return format_collection(row)


# ============================================================
# COUNT COLLECTION CHALLENGES
# ============================================================

def count_collection_challenges(
    conn,
    guild_id,
    collection_id
):

    row = conn.execute("""
        SELECT COUNT(*) AS total
        FROM bingo_challenges

        WHERE guild_id = %s
        AND collection_id = %s

    """, (
        str(guild_id),
        str(collection_id)
    )).fetchone()

    return row["total"]


# ============================================================
# VALIDATE COLLECTION SETTINGS
# ============================================================

def validate_collection_settings(changes):

    allowed = {
        "free_space",
        "board_size",
        "theme",
        "completion_symbol",
        "publication_enabled",
        "verification_required",
        "publication_channel_id",
        "verification_channel_id"
    }

    if set(changes) - allowed:

        raise ValueError(
            "Unsupported collection setting."
        )

    changes = dict(changes)

    for key in (
        "free_space",
        "publication_enabled",
        "verification_required"
    ):

        if key in changes:

            if type(changes[key]) is not bool:

                raise ValueError(
                    f"Invalid value for {key}."
                )

    if changes.get(
        "verification_required",
        True
    ) is not True:

        raise ValueError(
            "Bingo verification must remain enabled."
        )

    if "board_size" in changes:

        if (
            type(changes["board_size"]) is not int
            or changes["board_size"] != 5
        ):

            raise ValueError(
                "Only 5 x 5 boards are "
                "currently supported."
            )

    for key in (
        "publication_channel_id",
        "verification_channel_id"
    ):

        if key not in changes:
            continue

        value = changes[key]

        if value is None:
            continue

        value = str(value)

        if (
            not value.isascii()
            or not value.isdigit()
            or not 17 <= len(value) <= 20
        ):

            raise ValueError(
                "Invalid Discord channel ID."
            )

        changes[key] = value

    if "theme" in changes:

        theme = changes["theme"]

        if (
            not isinstance(theme, str)
            or not 1 <= len(theme.strip()) <= 60
        ):

            raise ValueError(
                "Invalid collection theme."
            )

        changes["theme"] = theme.strip()

    if "completion_symbol" in changes:

        symbol = changes["completion_symbol"]

        if (
            not isinstance(symbol, str)
            or not 1 <= len(symbol.strip()) <= 16
        ):

            raise ValueError(
                "Invalid completion symbol."
            )

        changes["completion_symbol"] = symbol.strip()

    return changes


# ============================================================
# UPDATE COLLECTION SETTINGS
# ============================================================

def update_collection_settings(
    guild_id,
    collection_id,
    changes
):

    changes = validate_collection_settings(
        changes
    )

    with connect() as conn:

        collection = lock_collection(
            conn,
            guild_id,
            collection_id
        )

        config = {
            **collection["config"],
            **changes
        }

        proposed = {
            **collection,
            "config": config
        }

        required = required_challenges(
            proposed
        )

        total = count_collection_challenges(
            conn,
            guild_id,
            collection_id
        )

        if (
            collection["is_published"]
            and total < required
        ):

            raise ValueError(
                f"Add at least {required} "
                f"challenges before changing "
                f"these settings."
            )

        row = conn.execute("""
            UPDATE bingo_collections

            SET config = %s,
                updated_at = CURRENT_TIMESTAMP

            WHERE guild_id = %s
            AND collection_id = %s

            RETURNING *

        """, (
            Jsonb(config),
            str(guild_id),
            str(collection_id)
        )).fetchone()

        return format_collection(row)


# ============================================================
# PUBLISH OR UNPUBLISH COLLECTION
# ============================================================

def set_collection_published(
    guild_id,
    collection_id,
    is_published
):

    if type(is_published) is not bool:

        raise ValueError(
            "Invalid publication state."
        )

    with connect() as conn:

        collection = lock_collection(
            conn,
            guild_id,
            collection_id
        )

        if is_published:

            required = required_challenges(
                collection
            )

            total = count_collection_challenges(
                conn,
                guild_id,
                collection_id
            )

            if total < required:

                raise ValueError(
                    f"This collection needs at "
                    f"least {required} challenges "
                    f"before it can be published."
                )

        row = conn.execute("""
            UPDATE bingo_collections

            SET is_published = %s,
                updated_at = CURRENT_TIMESTAMP

            WHERE guild_id = %s
            AND collection_id = %s

            RETURNING *

        """, (
            is_published,
            str(guild_id),
            str(collection_id)
        )).fetchone()

        return format_collection(row)


# ============================================================
# CONTROL HUB VISIBILITY
# ============================================================

def set_collection_hub_visibility(
    guild_id,
    collection_id,
    show_on_hub
):

    if type(show_on_hub) is not bool:

        raise ValueError(
            "Invalid hub visibility state."
        )

    with connect() as conn:

        lock_collection(
            conn,
            guild_id,
            collection_id
        )

        row = conn.execute("""
            UPDATE bingo_collections

            SET show_on_hub = %s,
                updated_at = CURRENT_TIMESTAMP

            WHERE guild_id = %s
            AND collection_id = %s

            RETURNING *

        """, (
            show_on_hub,
            str(guild_id),
            str(collection_id)
        )).fetchone()

        return format_collection(row)


# ============================================================
# GET COLLECTIONS FOR PERMANENT HUB
# ============================================================

def get_hub_collections(guild_id):

    with connect() as conn:

        rows = conn.execute("""
            SELECT *
            FROM bingo_collections

            WHERE guild_id = %s
            AND is_published = TRUE
            AND show_on_hub = TRUE

            ORDER BY
                display_order,
                created_at,
                collection_id

        """, (
            str(guild_id),
        )).fetchall()

        return [
            format_collection(row)
            for row in rows
        ]


# ============================================================
# UPDATE COLLECTION DISPLAY ORDER
# ============================================================

def set_collection_display_order(
    guild_id,
    collection_id,
    display_order
):

    if (
        type(display_order) is not int
        or not 0 <= display_order <= 10000
    ):

        raise ValueError(
            "Invalid collection display order."
        )

    with connect() as conn:

        lock_collection(
            conn,
            guild_id,
            collection_id
        )

        row = conn.execute("""
            UPDATE bingo_collections

            SET display_order = %s,
                updated_at = CURRENT_TIMESTAMP

            WHERE guild_id = %s
            AND collection_id = %s

            RETURNING *

        """, (
            display_order,
            str(guild_id),
            str(collection_id)
        )).fetchone()

        return format_collection(row)
        
# ============================================================
# RESERVE PERSONAL CARD PUBLICATION
# ============================================================

def reserve_publication(
    guild_id,
    collection_id,
    user_id,
    expected_card_id
):

    guild_id = str(guild_id)
    collection_id = str(collection_id)
    user_id = str(user_id)

    with connect() as conn:

        # Serialize publication reservations per server and member.
        conn.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            (f"bingo_publication:{guild_id}:{user_id}",)
        )

        collection = require_published_collection(
            conn,
            guild_id,
            collection_id
        )

        config = collection["config"]

        if not config.get(
            "publication_enabled",
            True
        ):

            return {
                "status": "disabled"
            }

        row = lock_personal_card(
            conn,
            guild_id,
            collection_id,
            user_id,
            expected_card_id
        )

        card = attach_verified_lines(
            conn,
            guild_id,
            collection_id,
            user_id,
            format_card(row)
        )

        card_id = card["card_id"]

        # Resolve the designated publication channel.

        settings_row = conn.execute("""
            SELECT config
            FROM bingo_settings
            WHERE guild_id = %s

        """, (
            guild_id,
        )).fetchone()

        settings = (
            settings_row["config"]
            if settings_row
            else {}
        )

        channel_id = (
            config.get("publication_channel_id")
            or settings.get("publication_channel_id")
        )

        if not channel_id:

            return {
                "status": "no_channel"
            }

        channel_id = str(channel_id)

        # Prevent simultaneous publications.

        active = conn.execute("""
            SELECT publication_id, status
            FROM bingo_publications

            WHERE guild_id = %s
            AND user_id = %s

            AND status IN (
                'pending',
                'uncertain'
            )

            LIMIT 1

        """, (
            guild_id,
            user_id
        )).fetchone()

        if active:

            return {
                "status": active["status"],
                "publication_id": str(
                    active["publication_id"]
                )
            }

        # Calculate the current snapshot statistics.

        detected_count = card["lines"]

        verified_count = len(
            set(card["verified_lines"])
            & set(card["detected_lines"])
        )

        # Enforce a 60-second cooldown across all collections.
        # Successful publication confirmation starts the cooldown.
        recent = conn.execute("""
            SELECT GREATEST(0, CEIL(EXTRACT(EPOCH FROM (
                MAX(updated_at) + INTERVAL '60 seconds'
                - clock_timestamp()
            ))))::integer AS retry_after
            FROM bingo_publications
            WHERE guild_id = %s
            AND user_id = %s
            AND status = 'published'
        """, (guild_id, user_id)).fetchone()

        retry_after = int(recent["retry_after"] or 0)

        if retry_after > 0:
            return {
                "status": "cooldown",
                "retry_after": retry_after
            }

        # Create an independent publication record.

        publication_id = str(uuid.uuid4())

        conn.execute("""
            INSERT INTO bingo_publications (

                publication_id,
                guild_id,
                collection_id,
                user_id,
                card_id,

                lines,
                status,
                channel_id,

                board_snapshot,
                completed_snapshot,
                verified_lines_snapshot,
                collection_name_snapshot

            )

            VALUES (

                %s, %s, %s, %s, %s,

                %s, 'pending', %s,

                %s, %s, %s, %s

            )

        """, (
            publication_id,
            guild_id,
            collection_id,
            user_id,
            card_id,

            detected_count,
            channel_id,

            Jsonb(card["board"]),
            Jsonb(card["completed"]),
            verified_count,
            collection["name"]
        ))

        return {

            "status": "reserved",

            "publication_id": publication_id,

            "guild_id": guild_id,

            "collection_id": collection_id,

            "collection_name": collection["name"],

            "user_id": user_id,

            "card_id": card_id,

            "channel_id": channel_id,

            "card": card,

            "lines": detected_count,

            "verified_count": verified_count
        }


# ============================================================
# CONFIRM SUCCESSFUL PUBLICATION
# ============================================================

def confirm_publication(
    guild_id,
    collection_id,
    user_id,
    publication_id,
    message_id
):

    guild_id = str(guild_id)
    collection_id = str(collection_id)
    user_id = str(user_id)

    with connect() as conn:

        lock_collection(
            conn,
            guild_id,
            collection_id
        )

        row = conn.execute("""
            UPDATE bingo_publications

            SET status = 'published',
                message_id = %s,
                updated_at = CURRENT_TIMESTAMP

            WHERE publication_id = %s
            AND guild_id = %s
            AND collection_id = %s
            AND user_id = %s

            AND status IN (
                'pending',
                'uncertain'
            )

            RETURNING card_id, lines

        """, (
            str(message_id),
            str(publication_id),
            guild_id,
            collection_id,
            user_id
        )).fetchone()

        if row is None:

            return False

        # Preserve legacy publication statistics.
        # These do not award leaderboard points.

        conn.execute("""
            UPDATE bingo_cards

            SET published_lines = GREATEST(
                    published_lines,
                    %s
                ),

                updated_at = CURRENT_TIMESTAMP

            WHERE guild_id = %s
            AND collection_id = %s
            AND user_id = %s
            AND card_id = %s

        """, (
            row["lines"],
            guild_id,
            collection_id,
            user_id,
            str(row["card_id"])
        ))

        return True


# ============================================================
# RECORD PUBLICATION FAILURE
# ============================================================

def fail_publication(
    guild_id,
    collection_id,
    user_id,
    publication_id,
    uncertain=True
):

    status = (
        "uncertain"
        if uncertain
        else "failed"
    )

    with connect() as conn:

        result = conn.execute("""
            UPDATE bingo_publications

            SET status = %s,
                updated_at = CURRENT_TIMESTAMP

            WHERE publication_id = %s
            AND guild_id = %s
            AND collection_id = %s
            AND user_id = %s

            AND status = 'pending'

        """, (
            status,
            str(publication_id),
            str(guild_id),
            str(collection_id),
            str(user_id)
        ))

        return result.rowcount == 1


# ============================================================
# GET PERSONAL PUBLICATION HISTORY
# ============================================================

def get_publication_history(
    guild_id,
    collection_id,
    user_id,
    limit=20
):

    limit = max(
        1,
        min(int(limit), 100)
    )

    with connect() as conn:

        rows = conn.execute("""
            SELECT

                publication_id,
                collection_id,
                card_id,

                collection_name_snapshot,
                board_snapshot,
                completed_snapshot,

                lines,
                verified_lines_snapshot,

                channel_id,
                message_id,
                created_at

            FROM bingo_publications

            WHERE guild_id = %s
            AND collection_id = %s
            AND user_id = %s

            AND status = 'published'

            ORDER BY
                created_at DESC,
                publication_id

            LIMIT %s

        """, (
            str(guild_id),
            str(collection_id),
            str(user_id),
            limit
        )).fetchall()

        publications = []

        for row in rows:

            publication = dict(row)

            for key in (
                "publication_id",
                "collection_id",
                "card_id"
            ):

                publication[key] = str(
                    publication[key]
                )

            publications.append(
                publication
            )

        return publications
        
# ============================================================
# FORMAT VERIFICATION REQUEST
# ============================================================

def format_verification_request(row):

    if row is None:
        return None

    request = dict(row)

    for key in (
        "request_id",
        "collection_id",
        "card_id"
    ):

        request[key] = str(request[key])

    return request


# ============================================================
# CREATE VERIFICATION REQUEST
# ============================================================

def create_verification_request(
    guild_id,
    collection_id,
    user_id,
    expected_card_id
):

    guild_id = str(guild_id)
    collection_id = str(collection_id)
    user_id = str(user_id)

    with connect() as conn:

        collection = require_published_collection(
            conn,
            guild_id,
            collection_id
        )

        row = lock_personal_card(
            conn,
            guild_id,
            collection_id,
            user_id,
            expected_card_id
        )

        card = attach_verified_lines(
            conn,
            guild_id,
            collection_id,
            user_id,
            format_card(row)
        )

        detected = set(
            card["detected_lines"]
        )

        verified = set(
            card["verified_lines"]
        )

        if not detected:

            return {
                "status": "no_bingo"
            }

        # Exclude lines that have already
        # received leaderboard credit.

        eligible = detected - verified

        if not eligible:

            return {
                "status": "already_verified"
            }

        # Exclude lines awaiting verification.

        pending_rows = conn.execute("""
            SELECT requested_lines
            FROM bingo_verification_requests

            WHERE guild_id = %s
            AND collection_id = %s
            AND user_id = %s
            AND card_id = %s
            AND status = 'pending'

        """, (
            guild_id,
            collection_id,
            user_id,
            card["card_id"]
        )).fetchall()

        pending_lines = set()

        for pending in pending_rows:

            pending_lines.update(
                pending["requested_lines"]
            )

        eligible -= pending_lines

        if not eligible:

            return {
                "status": "already_pending"
            }

        # Resolve the private verification channel.

        settings_row = conn.execute("""
            SELECT config
            FROM bingo_settings
            WHERE guild_id = %s

        """, (
            guild_id,
        )).fetchone()

        settings = (
            settings_row["config"]
            if settings_row
            else {}
        )

        channel_id = (
            collection["config"].get(
                "verification_channel_id"
            )

            or settings.get(
                "verification_channel_id"
            )
        )

        if not channel_id:

            return {
                "status": "no_channel"
            }

        request_id = str(uuid.uuid4())

        # Preserve the original card snapshot.

        request = conn.execute("""
            INSERT INTO bingo_verification_requests (

                request_id,
                guild_id,
                collection_id,
                user_id,
                card_id,

                board,
                completed,
                requested_lines,

                status,
                channel_id

            )

            VALUES (

                %s, %s, %s, %s, %s,

                %s, %s, %s,

                'pending', %s

            )

            RETURNING *

        """, (
            request_id,
            guild_id,
            collection_id,
            user_id,
            card["card_id"],

            Jsonb(card["board"]),
            Jsonb(card["completed"]),
            Jsonb(sorted(eligible)),

            str(channel_id)
        )).fetchone()

        return {
            "status": "created",

            "collection_name": collection["name"],

            "request": format_verification_request(
                request
            )
        }


# ============================================================
# ATTACH DISCORD VERIFICATION MESSAGE
# ============================================================

def attach_verification_message(
    guild_id,
    collection_id,
    request_id,
    message_id
):

    with connect() as conn:

        result = conn.execute("""
            UPDATE bingo_verification_requests

            SET message_id = %s

            WHERE guild_id = %s
            AND collection_id = %s
            AND request_id = %s
            AND message_id IS NULL

        """, (
            str(message_id),
            str(guild_id),
            str(collection_id),
            str(request_id)
        ))

        return result.rowcount == 1


# ============================================================
# GET INDIVIDUAL VERIFICATION REQUEST
# ============================================================

def get_verification_request(
    guild_id,
    collection_id,
    request_id
):

    with connect() as conn:

        row = conn.execute("""
            SELECT *
            FROM bingo_verification_requests

            WHERE guild_id = %s
            AND collection_id = %s
            AND request_id = %s

        """, (
            str(guild_id),
            str(collection_id),
            str(request_id)
        )).fetchone()

        return format_verification_request(row)


# ============================================================
# GET PENDING VERIFICATION REQUESTS
# ============================================================

def get_pending_verifications(
    guild_id,
    collection_id,
    limit=50
):

    limit = max(
        1,
        min(int(limit), 100)
    )

    with connect() as conn:

        rows = conn.execute("""
            SELECT *
            FROM bingo_verification_requests

            WHERE guild_id = %s
            AND collection_id = %s
            AND status = 'pending'

            ORDER BY created_at, request_id

            LIMIT %s

        """, (
            str(guild_id),
            str(collection_id),
            limit
        )).fetchall()

        return [
            format_verification_request(row)
            for row in rows
        ]


# ============================================================
# GET PERSONAL VERIFICATION HISTORY
# ============================================================

def get_personal_verifications(
    guild_id,
    collection_id,
    user_id,
    limit=50
):

    limit = max(
        1,
        min(int(limit), 100)
    )

    with connect() as conn:

        rows = conn.execute("""
            SELECT *
            FROM bingo_verification_requests

            WHERE guild_id = %s
            AND collection_id = %s
            AND user_id = %s

            ORDER BY
                created_at DESC,
                request_id

            LIMIT %s

        """, (
            str(guild_id),
            str(collection_id),
            str(user_id),
            limit
        )).fetchall()

        return [
            format_verification_request(row)
            for row in rows
        ]


# ============================================================
# REVIEW VERIFICATION REQUEST
# ============================================================

def review_verification_request(
    guild_id,
    collection_id,
    request_id,
    reviewer_id,
    approved,
    review_note="",
    *, channel_id, message_id, reviewer_is_owner=False
):

    # IMPORTANT:
    # The calling API must authenticate the reviewer
    # and verify their review permissions first.

    guild_id = str(guild_id)
    collection_id = str(collection_id)
    reviewer_id = str(reviewer_id)

    if type(approved) is not bool:

        raise ValueError(
            "Invalid verification decision."
        )

    if not isinstance(review_note, str):

        raise ValueError(
            "Invalid review note."
        )

    review_note = review_note.strip()

    if len(review_note) > 1000:

        raise ValueError(
            "Review notes cannot exceed "
            "1000 characters."
        )

    with connect() as conn:

        lock_collection(
            conn,
            guild_id,
            collection_id
        )

        request = conn.execute("""
            SELECT *
            FROM bingo_verification_requests

            WHERE guild_id = %s
            AND collection_id = %s
            AND request_id = %s

            FOR UPDATE

        """, (
            guild_id,
            collection_id,
            str(request_id)
        )).fetchone()

        if request is None:

            raise ValueError(
                "Verification request not found."
            )

        if (request.get("delivery_status") != "delivered"
            or str(request.get("channel_id")) != str(channel_id)
            or str(request.get("message_id")) != str(message_id)):
            raise ValueError("Invalid verification message binding.")

        if request["status"] != "pending":

            return {
                "status": "already_reviewed",

                "request": format_verification_request(
                    request
                )
            }

        if not request.get("buttons_activated"):
            raise ValueError("Verification buttons are not ready.")

        # Activation and review must not overlap. Do not wait while holding row locks.
        activation_lock = conn.execute(
            "SELECT pg_try_advisory_xact_lock(hashtextextended(%s, 0)) AS acquired",
            (f"bingo_activation:{guild_id}:{collection_id}:{request_id}",)
        ).fetchone()
        if not activation_lock["acquired"]:
            raise ValueError("Verification is being prepared. Please try again.")

        # Prevent self-approval except for the freshly authenticated server owner.

        if (
            approved
            and request["user_id"] == reviewer_id
            and reviewer_is_owner is not True
        ):

            raise ValueError(
                "You cannot approve your own "
                "Bingo verification request."
            )

        awarded = 0

        if approved:

            # Validate the original saved snapshot,
            # not the member's current active card.

            board = request["board"]
            completed = request["completed"]
            requested = request["requested_lines"]

            if (
                not isinstance(board, list)
                or len(board) != 25
            ):

                raise ValueError(
                    "Invalid verification board."
                )

            if (
                not isinstance(completed, list)

                or any(
                    type(square) is not int
                    or not 0 <= square <= 24
                    for square in completed
                )
            ):

                raise ValueError(
                    "Invalid completed squares."
                )

            if (
                not isinstance(requested, list)

                or not requested

                or any(
                    type(line) is not int
                    or not 0 <= line <= 11
                    for line in requested
                )
            ):

                raise ValueError(
                    "Invalid requested Bingo lines."
                )

            detected = set(
                get_bingo_lines(completed)
            )

            requested = set(requested)

            if not requested.issubset(detected):

                raise ValueError(
                    "The saved card does not "
                    "contain every requested line."
                )

            # Award each unique line only once.

            for line_index in sorted(requested):

                result = conn.execute("""
                    INSERT INTO bingo_verified_lines (

                        guild_id,
                        collection_id,
                        user_id,
                        card_id,
                        line_index,
                        request_id,
                        approved_by

                    )

                    VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s
                    )

                    ON CONFLICT (

                        guild_id,
                        collection_id,
                        user_id,
                        card_id,
                        line_index

                    )

                    DO NOTHING

                """, (
                    guild_id,
                    collection_id,
                    request["user_id"],
                    str(request["card_id"]),
                    line_index,
                    str(request_id),
                    reviewer_id
                ))

                awarded += result.rowcount

        status = (
            "approved"
            if approved
            else "rejected"
        )

        updated = conn.execute("""
            UPDATE bingo_verification_requests

            SET status = %s,
                reviewer_id = %s,
                review_note = %s,
                reviewed_at = CURRENT_TIMESTAMP

            WHERE guild_id = %s
            AND collection_id = %s
            AND request_id = %s
            AND status = 'pending'

            RETURNING *

        """, (
            status,
            reviewer_id,
            review_note,
            guild_id,
            collection_id,
            str(request_id)
        )).fetchone()

        return {
            "status": status,

            "awarded_lines": awarded,

            "request": format_verification_request(
                updated
            )
        }
        
# ============================================================
# VERIFIED COLLECTION LEADERBOARD
# ============================================================

def get_leaderboard(
    guild_id,
    collection_id
):

    guild_id = str(guild_id)
    collection_id = str(collection_id)

    with connect() as conn:

        require_published_collection(
            conn,
            guild_id,
            collection_id,
            for_update=False
        )

        rows = conn.execute("""
            SELECT

                user_id,

                COUNT(*) AS verified_lines,

                COUNT(DISTINCT card_id)
                    AS verified_cards,

                MIN(approved_at)
                    AS first_approval,

                MAX(approved_at)
                    AS latest_approval

            FROM bingo_verified_lines

            WHERE guild_id = %s
            AND collection_id = %s

            GROUP BY user_id

            ORDER BY
                verified_lines DESC,
                latest_approval ASC,
                user_id ASC

        """, (
            guild_id,
            collection_id
        )).fetchall()

        leaderboard = []

        previous_score = None
        rank = 0

        for position, row in enumerate(
            rows,
            start=1
        ):

            score = int(
                row["verified_lines"]
            )

            if score != previous_score:

                rank = position

            leaderboard.append({

                "rank": rank,

                "user_id": row["user_id"],

                "collection_id": collection_id,

                "lines": score,

                "verified_lines": score,

                "verified_cards": int(
                    row["verified_cards"]
                ),

                "first_approval": row[
                    "first_approval"
                ],

                "latest_approval": row[
                    "latest_approval"
                ]
            })

            previous_score = score

        return leaderboard


# ============================================================
# PERSONAL VERIFIED STATISTICS
# ============================================================

def get_personal_statistics(
    guild_id,
    collection_id,
    user_id
):

    guild_id = str(guild_id)
    collection_id = str(collection_id)
    user_id = str(user_id)

    with connect() as conn:

        require_published_collection(
            conn,
            guild_id,
            collection_id,
            for_update=False
        )

        verified = conn.execute("""
            SELECT

                COUNT(*) AS total,

                COUNT(DISTINCT card_id)
                    AS cards

            FROM bingo_verified_lines

            WHERE guild_id = %s
            AND collection_id = %s
            AND user_id = %s

        """, (
            guild_id,
            collection_id,
            user_id
        )).fetchone()

        requests = conn.execute("""
            SELECT

                COUNT(*) FILTER (
                    WHERE status = 'pending'
                ) AS pending,

                COUNT(*) FILTER (
                    WHERE status = 'approved'
                ) AS approved,

                COUNT(*) FILTER (
                    WHERE status = 'rejected'
                ) AS rejected

            FROM bingo_verification_requests

            WHERE guild_id = %s
            AND collection_id = %s
            AND user_id = %s

        """, (
            guild_id,
            collection_id,
            user_id
        )).fetchone()

        publications = conn.execute("""
            SELECT COUNT(*) AS total,
                   COUNT(DISTINCT card_id) AS cards

            FROM bingo_publications

            WHERE guild_id = %s
            AND collection_id = %s
            AND user_id = %s
            AND status = 'published'

        """, (
            guild_id,
            collection_id,
            user_id
        )).fetchone()

        history = conn.execute("""
            SELECT COUNT(*) AS total

            FROM bingo_card_history

            WHERE guild_id = %s
            AND collection_id = %s
            AND user_id = %s

        """, (
            guild_id,
            collection_id,
            user_id
        )).fetchone()

        active = conn.execute("""
            SELECT *
            FROM bingo_cards

            WHERE guild_id = %s
            AND collection_id = %s
            AND user_id = %s

        """, (
            guild_id,
            collection_id,
            user_id
        )).fetchone()

        card = attach_verified_lines(
            conn,
            guild_id,
            collection_id,
            user_id,
            format_card(active)
        )

        return {

            "collection_id": collection_id,

            "user_id": user_id,

            "total_verified_lines": int(
                verified["total"]
            ),

            "verified_cards": int(
                verified["cards"]
            ),

            "pending_requests": int(
                requests["pending"]
            ),

            "approved_requests": int(
                requests["approved"]
            ),

            "rejected_requests": int(
                requests["rejected"]
            ),

            "published_cards": int(
                publications["cards"]
            ),

            "publication_count": int(
                publications["total"]
            ),

            "archived_cards": int(
                history["total"]
            ),

            "active_card": card,

            "active_detected_lines": (
                card["lines"]
                if card
                else 0
            ),

            "active_verified_lines": (
                card["verified_count"]
                if card
                else 0
            )
        }


# ============================================================
# PERSONAL LEADERBOARD POSITION
# ============================================================

def get_personal_rank(
    guild_id,
    collection_id,
    user_id
):

    user_id = str(user_id)

    leaderboard = get_leaderboard(
        guild_id,
        collection_id
    )

    for entry in leaderboard:

        if entry["user_id"] == user_id:

            return {

                "rank": entry["rank"],

                "verified_lines": entry[
                    "verified_lines"
                ],

                "verified_cards": entry[
                    "verified_cards"
                ],

                "ranked_members": len(
                    leaderboard
                )
            }

    return {

        "rank": None,

        "verified_lines": 0,

        "verified_cards": 0,

        "ranked_members": len(
            leaderboard
        )
    }
    
# ============================================================
# RESERVE VERIFICATION DELIVERY
# ============================================================

def reserve_verification_delivery(
    guild_id,
    collection_id,
    request_id
):

    with connect() as conn:

        row = conn.execute(

            """
            UPDATE bingo_verification_requests

            SET
                delivery_status = 'sending',
                delivery_attempted_at = CURRENT_TIMESTAMP,
                delivery_error = NULL

            WHERE guild_id = %s

            AND collection_id = %s

            AND request_id = %s

            AND status = 'pending'

            AND message_id IS NULL

            AND delivery_status IN (
                'not_sent',
                'failed'
            )

            RETURNING *
            """,

            (
                str(guild_id),
                str(collection_id),
                str(request_id)
            )

        ).fetchone()

        if row:

            return {

                "status": "reserved",

                "request":
                    format_verification_request(row)
            }

        existing = conn.execute(

            """
            SELECT
                status,
                delivery_status,
                message_id

            FROM bingo_verification_requests

            WHERE guild_id = %s

            AND collection_id = %s

            AND request_id = %s
            """,

            (
                str(guild_id),
                str(collection_id),
                str(request_id)
            )

        ).fetchone()

        if existing is None:

            return {
                "status": "not_found"
            }

        if existing["status"] != "pending":

            return {
                "status": "already_reviewed"
            }

        if existing["message_id"]:

            return {

                "status": "already_delivered",

                "message_id":
                    existing["message_id"]
            }

        return {

            "status":
                existing["delivery_status"]
        }


# ============================================================
# CONFIRM VERIFICATION DELIVERY
# ============================================================

def confirm_verification_delivery(
    guild_id,
    collection_id,
    request_id,
    message_id
):

    with connect() as conn:

        result = conn.execute(

            """
            UPDATE bingo_verification_requests

            SET
                message_id = %s,
                delivery_status = 'delivered',
                delivered_at = CURRENT_TIMESTAMP,
                delivery_error = NULL

            WHERE guild_id = %s

            AND collection_id = %s

            AND request_id = %s

            AND delivery_status = 'sending'

            AND message_id IS NULL
            """,

            (
                str(message_id),
                str(guild_id),
                str(collection_id),
                str(request_id)
            )
        )

        return result.rowcount == 1


# ============================================================
# RECORD VERIFICATION DELIVERY FAILURE
# ============================================================

def fail_verification_delivery(
    guild_id,
    collection_id,
    request_id,
    uncertain=False,
    error_code="delivery_failed"
):

    delivery_status = (

        "uncertain"

        if uncertain

        else "failed"
    )

    error_code = str(error_code)[:200]

    with connect() as conn:

        result = conn.execute(

            """
            UPDATE bingo_verification_requests

            SET
                delivery_status = %s,
                delivery_error = %s

            WHERE guild_id = %s

            AND collection_id = %s

            AND request_id = %s

            AND delivery_status = 'sending'

            AND message_id IS NULL
            """,

            (
                delivery_status,
                error_code,
                str(guild_id),
                str(collection_id),
                str(request_id)
            )
        )

        return result.rowcount == 1


# ============================================================
# RETRIEVE DELIVERY RECOVERY QUEUE
# ============================================================

def get_verification_delivery_recovery(
    guild_id,
    collection_id,
    limit=50
):

    limit = max(
        1,
        min(int(limit), 100)
    )

    with connect() as conn:

        rows = conn.execute(

            """
            SELECT *

            FROM bingo_verification_requests

            WHERE guild_id = %s

            AND collection_id = %s

            AND status = 'pending'

            AND delivery_status IN (
                'failed',
                'uncertain',
                'sending'
            )

            ORDER BY
                created_at ASC,
                request_id ASC

            LIMIT %s
            """,

            (
                str(guild_id),
                str(collection_id),
                limit
            )

        ).fetchall()

        return [

            format_verification_request(row)

            for row in rows
        ]
        
# ============================================================
# FIND VERIFICATION REQUEST BY DISCORD MESSAGE
# ============================================================

def find_verification_by_message(
    guild_id,
    request_id,
    channel_id,
    message_id
):

    with connect() as conn:

        row = conn.execute(

            """
            SELECT *

            FROM bingo_verification_requests

            WHERE guild_id = %s

            AND request_id = %s

            AND channel_id = %s

            AND message_id = %s

            AND delivery_status = 'delivered'
            """,

            (

                str(guild_id),

                str(request_id),

                str(channel_id),

                str(message_id)
            )

        ).fetchone()

        return format_verification_request(row) if row else None
        
# ============================================================
# RECONCILE INTERRUPTED VERIFICATION DELIVERY
# ============================================================

def reconcile_verification_delivery(
    guild_id,
    collection_id,
    request_id,
    channel_id,
    message_id
):

    # IMPORTANT:
    # The calling service must verify the existing
    # Discord message before calling this function.

    with connect() as conn:

        request = conn.execute(

            """
            SELECT *

            FROM bingo_verification_requests

            WHERE guild_id = %s

            AND collection_id = %s

            AND request_id = %s

            AND channel_id = %s

            FOR UPDATE
            """,

            (

                str(guild_id),

                str(collection_id),

                str(request_id),

                str(channel_id)
            )

        ).fetchone()

        if request is None:

            return {
                "status": "not_found"
            }

        if request["status"] != "pending":

            return {
                "status": "already_reviewed"
            }

        if request.get("message_id"):

            if (

                str(request["message_id"])
                == str(message_id)

                and request["delivery_status"]
                == "delivered"
            ):

                return {

                    "status": "already_delivered",

                    "request":
                        format_verification_request(request)
                }

            return {
                "status": "message_conflict"
            }

        if request["delivery_status"] not in (

            "sending",

            "uncertain"
        ):

            return {
                "status": "invalid_delivery_status"
            }

        recovered = conn.execute(

            """
            UPDATE bingo_verification_requests

            SET
                message_id = %s,
                delivery_status = 'delivered',
                delivered_at = CURRENT_TIMESTAMP,
                delivery_error = NULL

            WHERE guild_id = %s

            AND collection_id = %s

            AND request_id = %s

            AND channel_id = %s

            AND status = 'pending'

            AND message_id IS NULL

            AND delivery_status IN (
                'sending',
                'uncertain'
            )

            RETURNING *
            """,

            (

                str(message_id),

                str(guild_id),

                str(collection_id),

                str(request_id),

                str(channel_id)
            )

        ).fetchone()

        if recovered is None:

            return {
                "status": "recovery_conflict"
            }

        return {

            "status": "recovered",

            "request":
                format_verification_request(recovered)
        }
        
# ============================================================
# CONFIRM VERIFICATION BUTTON ACTIVATION
# ============================================================

def confirm_verification_button_activation(
    guild_id,
    collection_id,
    request_id,
    message_id
):

    with connect() as conn:

        result = conn.execute(

            """
            UPDATE bingo_verification_requests

            SET
                buttons_activated = TRUE,

                buttons_activated_at = CURRENT_TIMESTAMP,

                button_activation_error = NULL

            WHERE guild_id = %s

            AND collection_id = %s

            AND request_id = %s

            AND message_id = %s

            AND status = 'pending'

            AND delivery_status = 'delivered'
            """,

            (
                str(guild_id),

                str(collection_id),

                str(request_id),

                str(message_id)
            )
        )

        return result.rowcount == 1


# ============================================================
# RECORD VERIFICATION BUTTON ACTIVATION FAILURE
# ============================================================

def fail_verification_button_activation(
    guild_id,
    collection_id,
    request_id,
    message_id,
    error_code="activation_failed"
):

    with connect() as conn:

        result = conn.execute(

            """
            UPDATE bingo_verification_requests

            SET
                button_activation_error = %s

            WHERE guild_id = %s

            AND collection_id = %s

            AND request_id = %s

            AND message_id = %s

            AND status = 'pending'

            AND delivery_status = 'delivered'

            AND buttons_activated = FALSE
            """,

            (
                str(error_code)[:200],

                str(guild_id),

                str(collection_id),

                str(request_id),

                str(message_id)
            )
        )

        return result.rowcount == 1


# ============================================================
# ADMINISTRATOR VERIFICATION RECOVERY QUEUE
# ============================================================

def get_verification_recovery_queue(
    guild_id,
    collection_id,
    limit=50
):

    limit = max(
        1,
        min(int(limit), 100)
    )

    with connect() as conn:

        rows = conn.execute(

            """
            SELECT

                request_id,

                guild_id,

                collection_id,

                user_id,

                card_id,

                status,

                channel_id,

                message_id,

                delivery_status,

                delivery_attempted_at,

                delivery_error,

                buttons_activated,

                buttons_activated_at,

                button_activation_error,

                created_at,

                CASE

                    WHEN delivery_status = 'not_sent'

                    THEN 'send_request'

                    WHEN delivery_status = 'failed'

                    THEN 'retry_delivery'

                    WHEN delivery_status = 'uncertain'

                    THEN 'recover_message'

                    WHEN delivery_status = 'sending'

                    THEN 'recover_message'

                    WHEN delivery_status = 'delivered'

                    AND buttons_activated = FALSE

                    THEN 'activate_buttons'

                END AS recovery_action

            FROM bingo_verification_requests

            WHERE guild_id = %s

            AND collection_id = %s

            AND status = 'pending'

            AND (

                delivery_status IN (

                    'not_sent',

                    'failed',

                    'uncertain'
                )

                OR (

                    delivery_status = 'sending'

                    AND (

                        delivery_attempted_at IS NULL

                        OR delivery_attempted_at <=

                            CURRENT_TIMESTAMP

                            - INTERVAL '5 minutes'
                    )
                )

                OR (

                    delivery_status = 'delivered'

                    AND buttons_activated = FALSE
                )
            )

            ORDER BY created_at ASC, request_id ASC

            LIMIT %s
            """,

            (
                str(guild_id),

                str(collection_id),

                limit
            )

        ).fetchall()

        return [

            format_verification_request(row)

            for row in rows
        ]
        
# ============================================================
# PERSONAL CARD PENDING VERIFICATION LINES
# ============================================================

def get_pending_verification_lines(
    guild_id,
    collection_id,
    user_id,
    card_id
):

    with connect() as conn:

        rows = conn.execute(

            """
            SELECT requested_lines

            FROM bingo_verification_requests

            WHERE guild_id = %s

            AND collection_id = %s

            AND user_id = %s

            AND card_id = %s

            AND status = 'pending'
            """,

            (
                str(guild_id),

                str(collection_id),

                str(user_id),

                str(card_id)
            )

        ).fetchall()

        pending_lines = set()

        for row in rows:

            for line in row["requested_lines"]:

                if type(line) is int and 0 <= line <= 11:

                    pending_lines.add(line)

        return sorted(pending_lines)
        
# ============================================================
# GET PERSONAL PUBLICATION COOLDOWN STATUS
# ============================================================

def get_publication_status(
    guild_id,
    user_id
):

    guild_id = str(guild_id)
    user_id = str(user_id)

    with connect() as conn:

        row = conn.execute("""
            SELECT

                EXISTS (
                    SELECT 1
                    FROM bingo_publications

                    WHERE guild_id = %s
                    AND user_id = %s

                    AND status IN (
                        'pending',
                        'uncertain'
                    )
                ) AS publication_pending,

                COALESCE(
                    (
                        SELECT GREATEST(
                            0,

                            CEIL(
                                EXTRACT(
                                    EPOCH FROM (
                                        MAX(updated_at)
                                        + INTERVAL '60 seconds'
                                        - CURRENT_TIMESTAMP
                                    )
                                )
                            )
                        )

                        FROM bingo_publications

                        WHERE guild_id = %s
                        AND user_id = %s
                        AND status = 'published'
                    ),
                    0
                ) AS retry_after

        """, (
            guild_id,
            user_id,
            guild_id,
            user_id
        )).fetchone()

        retry_after = int(
            row["retry_after"]
        )

        publication_pending = bool(
            row["publication_pending"]
        )

        return {

            "cooldown_seconds": 60,

            "retry_after": retry_after,

            "publication_pending":
                publication_pending,

            "cooldown_active":
                retry_after > 0,

            "publication_ready": (
                retry_after == 0
                and not publication_pending
            )
        }
        
# ============================================================
# GET INDIVIDUAL PUBLICATION RECORD
# ============================================================

def get_publication(
    guild_id,
    collection_id,
    publication_id
):

    with connect() as conn:

        row = conn.execute("""
            SELECT *
            FROM bingo_publications

            WHERE guild_id = %s
            AND collection_id = %s
            AND publication_id = %s

        """, (
            str(guild_id),
            str(collection_id),
            str(publication_id)
        )).fetchone()

        if row is None:

            return None

        publication = dict(row)

        for key in (
            "publication_id",
            "collection_id",
            "card_id"
        ):

            publication[key] = str(
                publication[key]
            )

        return publication


# ============================================================
# GET ADMINISTRATOR PUBLICATION RECOVERY QUEUE
# ============================================================

def get_publication_recovery_queue(
    guild_id,
    collection_id,
    limit=50
):

    limit = max(
        1,
        min(int(limit), 100)
    )

    with connect() as conn:

        rows = conn.execute("""
            SELECT

                publication_id,
                collection_id,
                user_id,
                card_id,

                collection_name_snapshot,

                channel_id,
                message_id,

                status,
                lines,
                verified_lines_snapshot,

                created_at,
                updated_at,

                CASE

                    WHEN status = 'uncertain'
                    THEN 'recover_message'

                    WHEN status = 'pending'

                    AND updated_at <=
                        CURRENT_TIMESTAMP
                        - INTERVAL '5 minutes'

                    THEN 'recover_message'

                    ELSE 'processing'

                END AS recovery_action

            FROM bingo_publications

            WHERE guild_id = %s
            AND collection_id = %s

            AND status IN (
                'pending',
                'uncertain'
            )

            ORDER BY
                created_at,
                publication_id

            LIMIT %s

        """, (
            str(guild_id),
            str(collection_id),
            limit
        )).fetchall()

        publications = []

        for row in rows:

            publication = dict(row)

            for key in (
                "publication_id",
                "collection_id",
                "card_id"
            ):

                publication[key] = str(
                    publication[key]
                )

            publications.append(
                publication
            )

        return publications

def snapshot_verified_count(guild_id, collection_id, user_id, card_id, completed):
    with connect() as conn:
        rows = conn.execute("""SELECT line_index FROM bingo_verified_lines
            WHERE guild_id=%s AND collection_id=%s AND user_id=%s AND card_id=%s""",
            (str(guild_id), str(collection_id), str(user_id), str(card_id))).fetchall()
        return len({r['line_index'] for r in rows} & set(get_bingo_lines(completed)))


# ============================================================
# ACTIVE BINGO REWARDS
# ============================================================

def get_active_bingo_rewards(guild_id, enabled_since):

    with connect() as conn:

        rows = conn.execute("""
            SELECT
                r.user_id,
                MAX(r.reviewed_at) AS approved_at,
                MAX(r.reviewed_at)
                    + INTERVAL '72 hours' AS expires_at

            FROM bingo_verification_requests r

            WHERE r.guild_id = %s
            AND r.status = 'approved'
            AND r.revoked_at IS NULL
            AND r.reviewed_at >= %s
            AND r.reviewed_at >
                CURRENT_TIMESTAMP - INTERVAL '72 hours'

            AND EXISTS (
                SELECT 1
                FROM bingo_verified_lines v
                WHERE v.guild_id = r.guild_id
                AND v.collection_id = r.collection_id
                AND v.user_id = r.user_id
                AND v.request_id = r.request_id
            )

            GROUP BY r.user_id

        """, (
            str(guild_id),
            enabled_since
        )).fetchall()

        return [
            {
                "user_id": str(row["user_id"]),
                "approved_at": row["approved_at"].isoformat(),
                "expires_at": row["expires_at"].isoformat()
            }
            for row in rows
        ]


# ============================================================
# BINGO REWARD SETTINGS
# ============================================================

def get_reward_settings(guild_id):

    with connect() as conn:
        row = conn.execute("""
            SELECT enabled, role_id, duration_hours,
                   notify_members, enabled_since,
                   updated_at, reward_mode
            FROM bingo_reward_settings
            WHERE guild_id = %s
        """, (str(guild_id),)).fetchone()

    if row is None:
        return {
            "enabled": False,
            "role_id": None,
            "duration_hours": 72,
            "notify_members": True,
            "enabled_since": None,
            "updated_at": None,
            "reward_mode": "timed"
        }

    return dict(row)


def save_reward_settings(
    guild_id,
    enabled,
    role_id,
    duration_hours,
    notify_members,
    reward_mode="timed"
):

    if enabled and not role_id:
        raise ValueError("Select a reward role first.")

    if not 1 <= duration_hours <= 720:
        raise ValueError("Invalid reward duration.")

    if reward_mode not in (
        "timed", "exclusive", "permanent"
    ):
        raise ValueError("Invalid reward mode.")

    with connect() as conn:

        row = conn.execute("""
            INSERT INTO bingo_reward_settings (
                guild_id,
                enabled,
                role_id,
                duration_hours,
                notify_members,
                reward_mode,
                enabled_since,
                updated_at
            )
            VALUES (
                %s, %s, %s, %s, %s, %s,
                CASE WHEN %s THEN NOW() ELSE NULL END,
                NOW()
            )

            ON CONFLICT (guild_id)
            DO UPDATE SET
                enabled = EXCLUDED.enabled,
                role_id = EXCLUDED.role_id,
                duration_hours = EXCLUDED.duration_hours,
                notify_members = EXCLUDED.notify_members,
                reward_mode = EXCLUDED.reward_mode,

                enabled_since = CASE
                    WHEN NOT EXCLUDED.enabled
                    THEN NULL

                    WHEN NOT bingo_reward_settings.enabled
                    THEN NOW()

                    WHEN bingo_reward_settings.role_id
                         IS DISTINCT FROM EXCLUDED.role_id
                    THEN NOW()

                    ELSE COALESCE(
                        bingo_reward_settings.enabled_since,
                        NOW()
                    )
                END,

                updated_at = NOW()

            RETURNING enabled, role_id, duration_hours,
                      notify_members, enabled_since,
                      updated_at, reward_mode

        """, (
            str(guild_id),
            enabled,
            role_id,
            duration_hours,
            notify_members,
            reward_mode,
            enabled
        )).fetchone()

    return dict(row)


def get_configured_bingo_rewards(guild_id):

    guild_id = str(guild_id)

    with connect() as conn:

        conn.execute(
            "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"
        )

        settings = conn.execute("""
            SELECT enabled, role_id, duration_hours,
                   notify_members, enabled_since,
                   reward_mode
            FROM bingo_reward_settings
            WHERE guild_id = %s
        """, (guild_id,)).fetchone()

        if (
            settings is None
            or not settings["enabled"]
            or not settings["role_id"]
            or settings["enabled_since"] is None
        ):
            return {
                "enabled": False,
                "role_id": None,
                "rewards": []
            }

        duration = int(settings["duration_hours"])
        mode = settings["reward_mode"]

        rows = conn.execute("""
            SELECT
                r.user_id,
                MAX(r.reviewed_at) AS approved_at,

                CASE WHEN %s = 'timed'
                    THEN MAX(r.reviewed_at)
                        + (%s * INTERVAL '1 hour')
                    ELSE NULL
                END AS expires_at

            FROM bingo_verification_requests r

            WHERE r.guild_id = %s
            AND r.status = 'approved'
            AND r.revoked_at IS NULL
            AND r.reviewed_at >= %s

            AND (
                %s <> 'timed'
                OR r.reviewed_at >
                    CURRENT_TIMESTAMP
                    - (%s * INTERVAL '1 hour')
            )

            AND EXISTS (
                SELECT 1
                FROM bingo_verified_lines v
                WHERE v.guild_id = r.guild_id
                AND v.collection_id = r.collection_id
                AND v.user_id = r.user_id
                AND v.request_id = r.request_id
                AND v.card_id = r.card_id
            )

            GROUP BY r.user_id

            ORDER BY
                MAX(r.reviewed_at) DESC,
                r.user_id ASC

        """, (
            mode,
            duration,
            guild_id,
            settings["enabled_since"],
            mode,
            duration
        )).fetchall()

        if mode == "exclusive":
            rows = rows[:1]

        return {
            "enabled": True,
            "role_id": str(settings["role_id"]),
            "duration_hours": duration,
            "reward_mode": mode,
            "notify_members": settings["notify_members"],
            "rewards": [
                {
                    "user_id": str(row["user_id"]),
                    "approved_at":
                        row["approved_at"].isoformat(),
                    "expires_at":
                        row["expires_at"].isoformat()
                        if row["expires_at"] is not None
                        else None
                }
                for row in rows
            ]
        }
