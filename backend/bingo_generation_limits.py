from datetime import timedelta


DEFAULT_GENERATION_SETTINGS = {
    "enabled": False,
    "max_generations": 3,
    "reset_hours": 6,
    "reset_mode": "rolling",
    "first_card_free": True,
    "show_remaining": True,
    "show_reset_time": True,
    "enabled_since": None
}


class GenerationLimitReached(ValueError):
    pass


def get_settings(conn, guild_id, collection_id):

    row = conn.execute("""
        SELECT *
        FROM bingo_generation_settings
        WHERE guild_id = %s
        AND collection_id = %s
    """, (
        str(guild_id),
        str(collection_id)
    )).fetchone()

    settings = dict(DEFAULT_GENERATION_SETTINGS)

    if row:
        settings.update({
            key: row[key]
            for key in DEFAULT_GENERATION_SETTINGS
        })

    return settings


def get_allowance(
    conn,
    guild_id,
    collection_id,
    user_id
):

    settings = get_settings(
        conn,
        guild_id,
        collection_id
    )

    now = conn.execute("""
        SELECT clock_timestamp() AS now
    """).fetchone()["now"]

    result = {
        "enabled": settings["enabled"],
        "max_generations": settings["max_generations"],
        "reset_hours": settings["reset_hours"],
        "reset_mode": settings["reset_mode"],
        "first_card_free": settings["first_card_free"],
        "show_remaining": settings["show_remaining"],
        "show_reset_time": settings["show_reset_time"],
        "used": 0,
        "remaining": None,
        "next_reset_at": None,
        "server_time": now.isoformat(),
        "can_generate": True
    }

    if not settings["enabled"]:
        return result

    anchor = settings["enabled_since"]

    if anchor is None:
        raise RuntimeError(
            "Generation limit activation time is missing."
        )

    interval = timedelta(
        hours=settings["reset_hours"]
    )

    if settings["reset_mode"] == "fixed":

        elapsed = max(
            timedelta(0),
            now - anchor
        )

        window_number = elapsed // interval

        cutoff = anchor + (
            window_number * interval
        )

        fixed_reset = cutoff + interval

    else:

        cutoff = max(
            anchor,
            now - interval
        )

        fixed_reset = None

    rows = conn.execute("""
        SELECT generated_at
        FROM bingo_generation_events
        WHERE guild_id = %s
        AND collection_id = %s
        AND user_id = %s
        AND generated_at >= %s
        AND generated_at <= %s
        ORDER BY generated_at ASC
    """, (
        str(guild_id),
        str(collection_id),
        str(user_id),
        cutoff,
        now
    )).fetchall()

    events = [
        row["generated_at"]
        for row in rows
    ]

    if settings["reset_mode"] == "rolling":

        events = [
            event for event in events
            if event + interval > now
        ]

    used = len(events)

    maximum = settings["max_generations"]

    remaining = max(
        0,
        maximum - used
    )

    next_reset = None

    if events:

        if fixed_reset is not None:

            next_reset = fixed_reset

        else:

            index = max(
                0,
                used - maximum
            )

            next_reset = events[index] + interval

    result.update({
        "used": used,
        "remaining": remaining,
        "next_reset_at": (
            next_reset.isoformat()
            if next_reset else None
        ),
        "can_generate": remaining > 0
    })

    return result


def check_generation(
    conn,
    guild_id,
    collection_id,
    user_id,
    *,
    initial=False
):

    allowance = get_allowance(
        conn,
        guild_id,
        collection_id,
        user_id
    )

    if not allowance["enabled"]:
        return False

    if initial and allowance["first_card_free"]:
        return False

    if not allowance["can_generate"]:

        raise GenerationLimitReached(
            "You have reached your card generation limit. "
            "Please wait for your next available generation."
        )

    return True


def record_generation(
    conn,
    guild_id,
    collection_id,
    user_id,
    card_id
):

    conn.execute("""
        INSERT INTO bingo_generation_events (
            guild_id,
            collection_id,
            user_id,
            card_id,
            generated_at
        )
        VALUES (
            %s, %s, %s, %s, clock_timestamp()
        )
    """, (
        str(guild_id),
        str(collection_id),
        str(user_id),
        str(card_id)
    ))


# ============================================================
# ADMINISTRATOR GENERATION SETTINGS
# ============================================================

def update_settings(
    conn,
    guild_id,
    collection_id,
    settings
):

    guild_id = str(guild_id)
    collection_id = str(collection_id)

    previous = get_settings(
        conn,
        guild_id,
        collection_id
    )

    anchor = previous["enabled_since"]

    if settings["enabled"] and (
        not previous["enabled"]
        or anchor is None
    ):

        anchor = conn.execute("""
            SELECT clock_timestamp() AS now
        """).fetchone()["now"]

    elif not settings["enabled"]:

        anchor = None

    conn.execute("""
        INSERT INTO bingo_generation_settings (
            guild_id,
            collection_id,
            enabled,
            max_generations,
            reset_hours,
            reset_mode,
            first_card_free,
            show_remaining,
            show_reset_time,
            enabled_since,
            updated_at
        )
        VALUES (
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s,
            clock_timestamp()
        )
        ON CONFLICT (guild_id, collection_id)
        DO UPDATE SET
            enabled = EXCLUDED.enabled,
            max_generations = EXCLUDED.max_generations,
            reset_hours = EXCLUDED.reset_hours,
            reset_mode = EXCLUDED.reset_mode,
            first_card_free = EXCLUDED.first_card_free,
            show_remaining = EXCLUDED.show_remaining,
            show_reset_time = EXCLUDED.show_reset_time,
            enabled_since = EXCLUDED.enabled_since,
            updated_at = clock_timestamp()
    """, (
        guild_id,
        collection_id,
        settings["enabled"],
        settings["max_generations"],
        settings["reset_hours"],
        settings["reset_mode"],
        settings["first_card_free"],
        settings["show_remaining"],
        settings["show_reset_time"],
        anchor
    ))

    return get_settings(
        conn,
        guild_id,
        collection_id
    )


def reset_member_allowance(
    conn,
    guild_id,
    collection_id,
    user_id
):

    result = conn.execute("""
        DELETE FROM bingo_generation_events
        WHERE guild_id = %s
        AND collection_id = %s
        AND user_id = %s
    """, (
        str(guild_id),
        str(collection_id),
        str(user_id)
    ))

    return {
        "reset": True,
        "removed_events": result.rowcount,
        "allowance": get_allowance(
            conn,
            guild_id,
            collection_id,
            user_id
        )
    }


def list_generation_members(
    conn,
    guild_id,
    collection_id
):

    rows = conn.execute("""
        SELECT user_id
        FROM bingo_cards
        WHERE guild_id = %s
        AND collection_id = %s

        UNION

        SELECT user_id
        FROM bingo_generation_events
        WHERE guild_id = %s
        AND collection_id = %s

        ORDER BY user_id
    """, (
        str(guild_id),
        str(collection_id),
        str(guild_id),
        str(collection_id)
    )).fetchall()

    members = []

    for row in rows:

        user_id = str(row["user_id"])

        allowance = get_allowance(
            conn,
            guild_id,
            collection_id,
            user_id
        )

        members.append({
            "user_id": user_id,
            "enabled": allowance["enabled"],
            "remaining": allowance["remaining"],
            "maximum": allowance["max_generations"],
            "next_reset_at": allowance["next_reset_at"]
        })

    return members
