import os
import uuid
import psycopg

from psycopg.types.json import Jsonb


DATABASE_URL = os.environ.get("SUPABASE_DB_URL")


# ============================================================
# DATABASE CONNECTION
# ============================================================

def connect():
    return psycopg.connect(
        DATABASE_URL,
        connect_timeout=5,
        options="-c statement_timeout=5000 -c lock_timeout=3000"
    )


# ============================================================
# INITIALIZE BINGO DATABASE
# ============================================================


def init_bingo_db():

    with connect() as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS bingo_settings (
                guild_id TEXT PRIMARY KEY,
                config JSONB NOT NULL DEFAULT '{}'::jsonb,
                updated_at TIMESTAMPTZ NOT NULL
                    DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS bingo_challenges (
                guild_id TEXT NOT NULL,
                challenge_id BIGSERIAL,
                challenge TEXT NOT NULL,
                PRIMARY KEY (guild_id, challenge_id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS bingo_cards (
                guild_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                board JSONB NOT NULL,
                completed JSONB NOT NULL DEFAULT '[]'::jsonb,
                published_lines INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMPTZ NOT NULL
                    DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMPTZ NOT NULL
                    DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (guild_id, user_id)
            )
        """)

        # Assign a unique identity to every Bingo card.

        conn.execute("""
            ALTER TABLE bingo_cards
            ADD COLUMN IF NOT EXISTS card_id UUID
            DEFAULT gen_random_uuid()
        """)

        conn.execute("""
            UPDATE bingo_cards
            SET card_id = gen_random_uuid()
            WHERE card_id IS NULL
        """)

        conn.execute("""
            ALTER TABLE bingo_cards
            ALTER COLUMN card_id SET NOT NULL
        """)

        # Preserve previous Bingo cards.

        conn.execute("""
            CREATE TABLE IF NOT EXISTS bingo_card_history (

                card_id UUID PRIMARY KEY,

                guild_id TEXT NOT NULL,

                user_id TEXT NOT NULL,

                board JSONB NOT NULL,

                completed JSONB NOT NULL,

                published_lines INTEGER NOT NULL DEFAULT 0,

                created_at TIMESTAMPTZ NOT NULL,

                archived_at TIMESTAMPTZ NOT NULL
                    DEFAULT CURRENT_TIMESTAMP

            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS
                bingo_card_history_player_idx
            ON bingo_card_history (
                guild_id,
                user_id
            )
        """)



# ============================================================
# SERVER SETTINGS
# ============================================================

def get_settings(guild_id):

    with connect() as conn:

        row = conn.execute("""
            SELECT config
            FROM bingo_settings
            WHERE guild_id = %s
        """, (str(guild_id),)).fetchone()

        return row[0] if row else {}


def save_settings(guild_id, config):

    with connect() as conn:

        conn.execute("""
            INSERT INTO bingo_settings (
                guild_id,
                config
            )
            VALUES (%s, %s)
            ON CONFLICT (guild_id)
            DO UPDATE SET
                config = EXCLUDED.config,
                updated_at = CURRENT_TIMESTAMP
        """, (
            str(guild_id),
            Jsonb(config)
        ))
        
# ============================================================
# CHALLENGE POOL
# ============================================================

def get_challenges(guild_id):

    with connect() as conn:

        rows = conn.execute("""
            SELECT challenge_id, challenge
            FROM bingo_challenges
            WHERE guild_id = %s
            ORDER BY challenge_id
        """, (str(guild_id),)).fetchall()

        return [
            {
                "id": row[0],
                "text": row[1]
            }
            for row in rows
        ]


def add_challenges(guild_id, challenges):

    guild_id = str(guild_id)
    added = 0

    with connect() as conn:

        conn.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s)::bigint)",
            ("bingo_challenges:" + guild_id,)
        )

        rows = conn.execute("""
            SELECT challenge
            FROM bingo_challenges
            WHERE guild_id = %s
        """, (guild_id,)).fetchall()

        existing = {
            row[0].casefold()
            for row in rows
        }

        for challenge in challenges:

            challenge = challenge.strip()

            if not challenge:
                continue

            if challenge.casefold() in existing:
                continue

            conn.execute("""
                INSERT INTO bingo_challenges (
                    guild_id,
                    challenge
                )
                VALUES (%s, %s)
            """, (
                guild_id,
                challenge
            ))

            existing.add(challenge.casefold())
            added += 1

    return added


def edit_challenge(guild_id, challenge_id, text):

    text = text.strip()

    if not text:
        return False

    guild_id = str(guild_id)

    with connect() as conn:

        conn.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s)::bigint)",
            ("bingo_challenges:" + guild_id,)
        )

        rows = conn.execute("""
            SELECT challenge_id, challenge
            FROM bingo_challenges
            WHERE guild_id = %s
        """, (guild_id,)).fetchall()

        if any(
            row[0] != int(challenge_id)
            and row[1].casefold() == text.casefold()
            for row in rows
        ):
            return False

        result = conn.execute("""
            UPDATE bingo_challenges
            SET challenge = %s
            WHERE guild_id = %s
            AND challenge_id = %s
        """, (
            text,
            guild_id,
            int(challenge_id)
        ))

        return result.rowcount > 0


def delete_challenge(guild_id, challenge_id):

    with connect() as conn:

        result = conn.execute("""
            DELETE FROM bingo_challenges
            WHERE guild_id = %s
            AND challenge_id = %s
        """, (
            str(guild_id),
            int(challenge_id)
        ))

        return result.rowcount > 0


# ============================================================
# PERSONAL BINGO CARDS
# ============================================================


def format_card(row):

    if not row:
        return None

    return {
        "board": row[0],
        "completed": row[1],
        "published_lines": row[2],
        "card_id": str(row[3])
    }


def get_card(guild_id, user_id):

    with connect() as conn:

        row = conn.execute("""
            SELECT board, completed, published_lines, card_id
            FROM bingo_cards
            WHERE guild_id = %s
            AND user_id = %s
        """, (
            str(guild_id),
            str(user_id)
        )).fetchone()

        return format_card(row)


def create_card(guild_id, user_id, board, completed=None):

    if completed is None:
        completed = []

    if len(board) != 25:
        raise ValueError("Bingo cards must contain 25 squares.")

    with connect() as conn:

        conn.execute("""
            INSERT INTO bingo_cards (
                guild_id,
                user_id,
                board,
                completed
            )
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (guild_id, user_id)
            DO NOTHING
        """, (
            str(guild_id),
            str(user_id),
            Jsonb(board),
            Jsonb(completed)
        ))

        row = conn.execute("""
            SELECT board, completed, published_lines, card_id
            FROM bingo_cards
            WHERE guild_id = %s
            AND user_id = %s
        """, (
            str(guild_id),
            str(user_id)
        )).fetchone()

        return format_card(row)
        


# ============================================================
# REGENERATE BINGO CARD
# ============================================================

def regenerate_card(
    guild_id,
    user_id,
    board,
    completed,
    expected_card_id
):

    guild_id = str(guild_id)
    user_id = str(user_id)

    if len(board) != 25:
        raise ValueError(
            "Bingo cards must contain 25 squares."
        )

    new_card_id = str(uuid.uuid4())

    with connect() as conn:

        # Lock the player's current card.

        row = conn.execute("""
            SELECT board, completed, published_lines, card_id
            FROM bingo_cards
            WHERE guild_id = %s
            AND user_id = %s
            FOR UPDATE
        """, (
            guild_id,
            user_id
        )).fetchone()

        current_card = format_card(row)

        if current_card is None:
            raise ValueError(
                "You do not have a Bingo card yet."
            )

        if current_card["card_id"] != str(expected_card_id):
            raise ValueError(
                "Your Bingo card has already changed. "
                "Please reload your card."
            )

        # Prevent regeneration during publication
        # of the current Bingo card.

        active_publication = conn.execute("""
            SELECT status
            FROM bingo_publications
            WHERE guild_id = %s
            AND user_id = %s
            AND card_id = %s
            AND status IN ('pending', 'uncertain')
            LIMIT 1
        """, (
            guild_id,
            user_id,
            current_card["card_id"]
        )).fetchone()
        if active_publication:
            raise ValueError(
                "A publication is still being processed."
            )

        # Archive the previous card.

        conn.execute("""
            INSERT INTO bingo_card_history (
                card_id,
                guild_id,
                user_id,
                board,
                completed,
                published_lines,
                created_at
            )
            SELECT
                card_id,
                guild_id,
                user_id,
                board,
                completed,
                published_lines,
                created_at
            FROM bingo_cards
            WHERE guild_id = %s
            AND user_id = %s
        """, (
            guild_id,
            user_id
        ))

        # Replace the active card.

        row = conn.execute("""
            UPDATE bingo_cards
            SET
                card_id = %s,
                board = %s,
                completed = %s,
                published_lines = 0,
                created_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE guild_id = %s
            AND user_id = %s
            RETURNING
                board,
                completed,
                published_lines,
                card_id
        """, (
            new_card_id,
            Jsonb(board),
            Jsonb(completed),
            guild_id,
            user_id
        )).fetchone()

        return format_card(row)

# ============================================================
# TOGGLE COMPLETED SQUARE
# ============================================================

def toggle_square(guild_id, user_id, square):

    square = int(square)

    if square < 0 or square > 24:
        raise ValueError("Invalid Bingo square.")

    with connect() as conn:

        row = conn.execute("""
            SELECT board, completed, published_lines, card_id
            FROM bingo_cards
            WHERE guild_id = %s
            AND user_id = %s
            FOR UPDATE
        """, (
            str(guild_id),
            str(user_id)
        )).fetchone()

        card = format_card(row)

        if card is None:
            return None

        if card["board"][square] is None:
            return card

        completed = set(card["completed"])

        if square in completed:
            completed.remove(square)
        else:
            completed.add(square)

        completed = sorted(completed)

        conn.execute("""
            UPDATE bingo_cards
            SET completed = %s,
                updated_at = CURRENT_TIMESTAMP
            WHERE guild_id = %s
            AND user_id = %s
        """, (
            Jsonb(completed),
            str(guild_id),
            str(user_id)
        ))

        card["completed"] = completed

        return card


# ============================================================
# SET SQUARE COMPLETION (ACTIVITY)
# ============================================================


def set_square_completion(
    guild_id,
    user_id,
    square,
    is_completed,
    expected_card_id
):

    if type(square) is not int or not 0 <= square <= 24:
        raise ValueError("Invalid Bingo square.")

    if not isinstance(is_completed, bool):
        raise ValueError("Invalid completion state.")

    with connect() as conn:

        row = conn.execute("""
            SELECT board, completed, published_lines, card_id
            FROM bingo_cards
            WHERE guild_id = %s
            AND user_id = %s
            FOR UPDATE
        """, (
            str(guild_id),
            str(user_id)
        )).fetchone()

        card = format_card(row)

        if card is None:
            return None

        # Prevent changes intended for an older card.

        if card["card_id"] != str(expected_card_id):
            raise ValueError(
                "This Bingo card is no longer active."
            )

        # Free squares cannot be modified.

        if card["board"][square] is None:
            return card

        completed = set(card["completed"])

        if is_completed:

            completed.add(square)

        else:

            completed.discard(square)

        completed = sorted(completed)

        conn.execute("""
            UPDATE bingo_cards
            SET completed = %s,
                updated_at = CURRENT_TIMESTAMP
            WHERE guild_id = %s
            AND user_id = %s
            AND card_id = %s
        """, (
            Jsonb(completed),
            str(guild_id),
            str(user_id),
            card["card_id"]
        ))

        card["completed"] = completed

        return card

# ============================================================
# BINGO DETECTION
# ============================================================

BINGO_LINES = [

    # Horizontal
    [0, 1, 2, 3, 4],
    [5, 6, 7, 8, 9],
    [10, 11, 12, 13, 14],
    [15, 16, 17, 18, 19],
    [20, 21, 22, 23, 24],

    # Vertical
    [0, 5, 10, 15, 20],
    [1, 6, 11, 16, 21],
    [2, 7, 12, 17, 22],
    [3, 8, 13, 18, 23],
    [4, 9, 14, 19, 24],

    # Diagonal
    [0, 6, 12, 18, 24],
    [4, 8, 12, 16, 20]

]


def get_bingo_lines(completed):

    completed = set(completed)

    return [
        line
        for line in BINGO_LINES
        if all(square in completed for square in line)
    ]


def count_bingo_lines(completed):

    return len(get_bingo_lines(completed))


# ============================================================
# PUBLICATION TRACKING
# ============================================================

def mark_published(guild_id, user_id, lines):

    with connect() as conn:

        conn.execute("""
            UPDATE bingo_cards
            SET published_lines = GREATEST(
                    published_lines, %s
                ),
                updated_at = CURRENT_TIMESTAMP
            WHERE guild_id = %s
            AND user_id = %s
        """, (
            int(lines),
            str(guild_id),
            str(user_id)
        ))


# ============================================================
# LEADERBOARD
# ============================================================

def get_leaderboard(guild_id):

    with connect() as conn:

        rows = conn.execute("""
            SELECT user_id, completed, created_at
            FROM bingo_cards
            WHERE guild_id = %s
        """, (
            str(guild_id),
        )).fetchall()

    leaderboard = []

    for user_id, completed, created_at in rows:

        leaderboard.append({
            "user_id": user_id,
            "completed": len(completed),
            "lines": count_bingo_lines(completed),
            "blackout": len(completed) == 25,
            "created_at": created_at
        })

    leaderboard.sort(
        key=lambda entry: (
            -entry["lines"],
            -entry["completed"],
            entry["created_at"],
            entry["user_id"]
        )
    )

    return leaderboard
    
# ============================================================
# SHARED PUBLICATION TRACKING
# ============================================================


def init_publication_db():

    with connect() as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS bingo_publications (

                guild_id TEXT NOT NULL,

                user_id TEXT NOT NULL,

                card_id UUID NOT NULL,

                lines INTEGER NOT NULL
                    CHECK (lines BETWEEN 1 AND 12),

                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (
                        status IN (
                            'pending',
                            'published',
                            'failed',
                            'uncertain'
                        )
                    ),

                channel_id TEXT,

                message_id TEXT,

                created_at TIMESTAMPTZ NOT NULL
                    DEFAULT CURRENT_TIMESTAMP,

                updated_at TIMESTAMPTZ NOT NULL
                    DEFAULT CURRENT_TIMESTAMP,

                PRIMARY KEY (
                    guild_id,
                    user_id,
                    card_id,
                    lines
                )

            )
        """)

# ============================================================
# RESERVE BINGO PUBLICATION
# ============================================================

def reserve_publication(
    guild_id,
    user_id,
    expected_card_id=None
):

    guild_id = str(guild_id)
    user_id = str(user_id)

    with connect() as conn:

        row = conn.execute("""
            SELECT board, completed, published_lines, card_id
            FROM bingo_cards
            WHERE guild_id = %s
            AND user_id = %s
            FOR UPDATE
        """, (
            guild_id,
            user_id
        )).fetchone()

        card = format_card(row)

        if card is None:
            return {
                "status": "no_card"
            }

        card_id = card["card_id"]

        if (
            expected_card_id is not None
            and card_id != str(expected_card_id)
        ):
            return {
                "status": "stale_card"
            }

        lines = count_bingo_lines(
            card["completed"]
        )

        if lines == 0:
            return {
                "status": "no_bingo"
            }

        if lines <= card["published_lines"]:
            return {
                "status": "already_published"
            }

        active = conn.execute("""
            SELECT status
            FROM bingo_publications
            WHERE guild_id = %s
            AND user_id = %s
            AND card_id = %s
            AND status IN ('pending', 'uncertain')
            LIMIT 1
        """, (
            guild_id,
            user_id,
            card_id
        )).fetchone()

        if active:
            return {
                "status": active[0]
            }

        settings_row = conn.execute("""
            SELECT config
            FROM bingo_settings
            WHERE guild_id = %s
        """, (
            guild_id,
        )).fetchone()

        settings = (
            settings_row[0]
            if settings_row
            else {}
        )

        channel_id = settings.get(
            "publication_channel_id"
        )

        if not channel_id:
            return {
                "status": "no_channel"
            }

        result = conn.execute("""
            INSERT INTO bingo_publications (
                guild_id,
                user_id,
                card_id,
                lines,
                status,
                channel_id
            )
            VALUES (%s, %s, %s, %s, 'pending', %s)

            ON CONFLICT (
                guild_id,
                user_id,
                card_id,
                lines
            )

            DO UPDATE SET
                status = 'pending',
                channel_id = EXCLUDED.channel_id,
                message_id = NULL,
                updated_at = CURRENT_TIMESTAMP

            WHERE bingo_publications.status = 'failed'

            RETURNING lines
        """, (
            guild_id,
            user_id,
            card_id,
            lines,
            str(channel_id)
        )).fetchone()

        if result is None:
            return {
                "status": "already_reserved"
            }

        return {
            "status": "reserved",
            "card": card,
            "card_id": card_id,
            "lines": lines,
            "channel_id": str(channel_id)
        }
# ============================================================
# CONFIRM SUCCESSFUL PUBLICATION
# ============================================================

def confirm_publication(
    guild_id,
    user_id,
    card_id,
    lines,
    message_id
):

    guild_id = str(guild_id)
    user_id = str(user_id)
    card_id = str(card_id)

    with connect() as conn:

        # Lock the player's active card.

        row = conn.execute("""
            SELECT card_id
            FROM bingo_cards
            WHERE guild_id = %s
            AND user_id = %s
            FOR UPDATE
        """, (
            guild_id,
            user_id
        )).fetchone()

        if row is None:
            return False

        if str(row[0]) != card_id:
            return False

        # Confirm the specific publication.

        result = conn.execute("""
            UPDATE bingo_publications
            SET status = 'published',
                message_id = %s,
                updated_at = CURRENT_TIMESTAMP
            WHERE guild_id = %s
            AND user_id = %s
            AND card_id = %s
            AND lines = %s
            AND status IN ('pending', 'uncertain')
        """, (
            str(message_id),
            guild_id,
            user_id,
            card_id,
            int(lines)
        ))

        if result.rowcount != 1:
            return False

        # Update only the matching Bingo card.

        conn.execute("""
            UPDATE bingo_cards
            SET published_lines = GREATEST(
                    published_lines, %s
                ),
                updated_at = CURRENT_TIMESTAMP
            WHERE guild_id = %s
            AND user_id = %s
            AND card_id = %s
        """, (
            int(lines),
            guild_id,
            user_id,
            card_id
        ))

        return True

# ============================================================
# RECORD PUBLICATION FAILURE
# ============================================================

def fail_publication(
    guild_id,
    user_id,
    card_id,
    lines,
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
            WHERE guild_id = %s
            AND user_id = %s
            AND card_id = %s
            AND lines = %s
            AND status = 'pending'
        """, (
            status,
            str(guild_id),
            str(user_id),
            str(card_id),
            int(lines)
        ))

        return result.rowcount == 1
