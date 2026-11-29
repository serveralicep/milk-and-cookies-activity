import io

from PIL import Image, ImageDraw, ImageFont

from backend import bingo_database as db
import io
from PIL import Image, ImageDraw, ImageFont


def render_bingo_card(card, username):

    width = 1100
    height = 1280

    ivory = "#FAF5EF"
    pink = "#E8C5D0"
    border = "#C9A0AD"
    dark = "#62454F"
    white = "#FFFDF9"

    image = Image.new(
        "RGB",
        (width, height),
        ivory
    )

    draw = ImageDraw.Draw(image)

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

    title_font = font(80)
    heading_font = font(32)
    body_font = font(24)
    small_font = font(20)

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

    draw.text(
        (width // 2, 75),
        "Milk and Cookies",
        font=heading_font,
        fill=dark,
        anchor="mm"
    )

    draw.text(
        (width // 2, 150),
        "B I N G O",
        font=title_font,
        fill=dark,
        anchor="mm"
    )

    draw.text(
        (width // 2, 225),
        username[:40],
        font=heading_font,
        fill=dark,
        anchor="mm"
    )

    cell_size = 190
    gap = 10
    start_x = 55
    start_y = 320

    completed = set(
        card["completed"]
    )

    for column, letter in enumerate("BINGO"):

        x = (
            start_x
            + column * (cell_size + gap)
            + cell_size // 2
        )

        draw.text(
            (x, 280),
            letter,
            font=heading_font,
            fill=dark,
            anchor="mm"
        )

    # Fit challenge text inside its square.
    def wrap_text(text, selected_font, max_width):

        lines = []
        current = ""

        for character in text:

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

    for index, challenge in enumerate(
        card["board"]
    ):

        row = index // 5
        column = index % 5

        x = start_x + column * (
            cell_size + gap
        )

        y = start_y + row * (
            165 + gap
        )

        is_completed = index in completed

        draw.rounded_rectangle(
            (
                x,
                y,
                x + cell_size,
                y + 165
            ),
            radius=12,
            fill=pink if is_completed else white,
            outline=border,
            width=2
        )

        text = (
            "FREE"
            if challenge is None
            else challenge
        )

        selected_font = body_font

        wrapped = wrap_text(
            text,
            selected_font,
            cell_size - 24
        )

        for size in range(24, 13, -1):

            selected_font = font(size)

            wrapped = wrap_text(
                text,
                selected_font,
                cell_size - 24
            )

            bounds = draw.multiline_textbbox(
                (0, 0),
                wrapped,
                font=selected_font,
                spacing=4
            )

            if bounds[3] - bounds[1] <= 115:
                break

        draw.multiline_text(
            (
                x + cell_size // 2,
                y + 76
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
                    x + cell_size - 20,
                    y + 145
                ),
                "♥",
                font=small_font,
                fill=dark,
                anchor="mm"
            )

    lines = db.count_bingo_lines(
        card["completed"]
    )

    draw.text(
        (width // 2, 1220),
        (
            f"{lines}/12 Bingo Lines  |  "
            f"{len(completed)}/25 Squares"
        ),
        font=body_font,
        fill=dark,
        anchor="mm"
    )

    buffer = io.BytesIO()

    image.save(
        buffer,
        format="PNG"
    )

    buffer.seek(0)

    return buffer
    
