
import io

from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont


# ============================================================
# FONT CACHE
# ============================================================

@lru_cache(maxsize=128)
def font(size):

    try:

        return ImageFont.truetype(
            "DejaVuSans.ttf",
            size
        )

    except OSError:

        return ImageFont.load_default(
            size=size
        )


# ============================================================
# RENDER COLLECTION BINGO CARD
# ============================================================

def render_bingo_card(
    card,
    username,
    collection_name,
    verified_count=0,
    show_verified=True
):

    width = 1100
    height = 1380

    ivory = "#F7F5F0"
    pearl = "#DCD9D7"
    border = "#C9C7C5"
    dark = "#4D4B4E"
    muted = "#777477"
    white = "#FFFEFC"

    image = Image.new(
        "RGB",
        (width, height),
        ivory
    )

    draw = ImageDraw.Draw(image)

    completed = set(card["completed"])

    detected_count = int(card["lines"])

    verified_count = int(verified_count)

    username = str(
        username or "Bingo Player"
    )

    collection_name = str(
        collection_name or "Bingo"
    )


    # ========================================================
    # TEXT FITTING
    # ========================================================

    def wrap_text(text, selected_font, max_width):

        lines = []
        current = ""

        for character in str(text):

            candidate = current + character

            if (
                current

                and draw.textlength(
                    candidate,
                    font=selected_font
                ) > max_width
            ):

                split_at = current.rfind(" ")

                if split_at > 0:

                    lines.append(
                        current[:split_at]
                    )

                    current = (
                        current[split_at + 1:]
                        + character
                    )

                else:

                    lines.append(current)

                    current = character

            else:

                current = candidate

        if current:

            lines.append(current)

        return "\n".join(lines)


    def fit_text(
        text,
        max_width,
        max_height,
        largest,
        smallest
    ):

        for size in range(
            largest,
            smallest - 1,
            -1
        ):

            selected_font = font(size)

            wrapped = wrap_text(
                text,
                selected_font,
                max_width
            )

            bounds = draw.multiline_textbbox(
                (0, 0),
                wrapped,
                font=selected_font,
                spacing=4,
                align="center"
            )

            if (
                bounds[2] - bounds[0]
                <= max_width

                and bounds[3] - bounds[1]
                <= max_height
            ):

                return wrapped, selected_font

        return wrapped, selected_font


    # ========================================================
    # OUTER FRAME
    # ========================================================

    draw.rounded_rectangle(
        (20, 20, width - 20, height - 20),
        radius=24,
        outline=border,
        width=4
    )

    draw.rounded_rectangle(
        (32, 32, width - 32, height - 32),
        radius=20,
        outline=border,
        width=2
    )


    # ========================================================
    # DELICATE DECORATIVE TRIM
    # ========================================================

    for y in (48, height - 78):

        for x in range(60, width - 75, 30):

            draw.arc(
                (x, y, x + 30, y + 25),
                start=0,
                end=180,
                fill=border,
                width=1
            )

            draw.ellipse(
                (
                    x + 12,
                    y + 8,
                    x + 18,
                    y + 14
                ),
                outline=border,
                width=1
            )


    # ========================================================
    # COLLECTION HEADER
    # ========================================================

    draw.text(
        (width // 2, 100),
        "Milk and Cookies",
        font=font(28),
        fill=muted,
        anchor="mm"
    )

    title, title_font = fit_text(
        collection_name.upper(),
        max_width=960,
        max_height=100,
        largest=68,
        smallest=20
    )

    draw.multiline_text(
        (width // 2, 170),
        title,
        font=title_font,
        fill=dark,
        anchor="mm",
        align="center",
        spacing=4
    )

    name, name_font = fit_text(
        username,
        max_width=920,
        max_height=45,
        largest=32,
        smallest=16
    )

    draw.multiline_text(
        (width // 2, 245),
        name,
        font=name_font,
        fill=muted,
        anchor="mm",
        align="center"
    )


    # ========================================================
    # BINGO BOARD
    # ========================================================

    cell_width = 190
    cell_height = 165

    gap = 10

    start_x = 55
    start_y = 340

    for column, letter in enumerate("BINGO"):

        x = (
            start_x
            + column * (cell_width + gap)
            + cell_width // 2
        )

        draw.text(
            (x, 300),
            letter,
            font=font(32),
            fill=dark,
            anchor="mm"
        )

    for index, challenge in enumerate(
        card["board"]
    ):

        row = index // 5

        column = index % 5

        x = start_x + column * (
            cell_width + gap
        )

        y = start_y + row * (
            cell_height + gap
        )

        is_completed = index in completed

        draw.rounded_rectangle(

            (
                x,
                y,
                x + cell_width,
                y + cell_height
            ),

            radius=12,

            fill=(
                pearl
                if is_completed
                else white
            ),

            outline=border,

            width=2
        )

        challenge_text = (
            "FREE SPACE"
            if challenge is None
            else str(challenge)
        )

        wrapped, selected_font = fit_text(

            challenge_text,

            max_width=cell_width - 24,

            max_height=110,

            largest=24,

            smallest=12
        )

        draw.multiline_text(

            (
                x + cell_width // 2,
                y + 70
            ),

            wrapped,

            font=selected_font,

            fill=dark,

            anchor="mm",

            align="center",

            spacing=4
        )

        if is_completed:

            draw.text(

                (
                    x + cell_width - 20,
                    y + cell_height - 19
                ),

                "♥",

                font=font(23),

                fill=muted,

                anchor="mm"
            )


    # ========================================================
    # CARD STATISTICS
    # ========================================================

    draw.text(

        (width // 2, 1240),

        (
            f"{detected_count}/12 Detected Bingos"
            + (f"   |   {verified_count}/12 Verified Bingos" if show_verified else "")
        ),

        font=font(25),

        fill=dark,

        anchor="mm"
    )

    draw.text(

        (width // 2, 1280),

        f"{len(completed)}/25 Completed Squares",

        font=font(23),

        fill=muted,

        anchor="mm"
    )

    draw.text(

        (width // 2, 1320),

        "Only approved Bingos count toward the leaderboard.",

        font=font(18),

        fill=muted,

        anchor="mm"
    )


    # ========================================================
    # EXPORT IMAGE
    # ========================================================

    buffer = io.BytesIO()

    image.save(
        buffer,
        format="PNG"
    )

    buffer.seek(0)

    return buffer
