
import random

from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException
)

from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials
)

from pydantic import (
    BaseModel,
    Field,
    StrictBool
)

from starlette.concurrency import run_in_threadpool

from backend.auth import verify_discord_session
from backend.discord_members import get_member_profiles

from backend.bingo_database import (
    get_settings,
    get_challenges,
    get_card,
    create_card,
    regenerate_card,
    set_square_completion,
    count_bingo_lines,
    get_leaderboard
)

from backend.bingo_publication import publish_bingo_card

router = APIRouter(prefix="/api/bingo")

security = HTTPBearer(auto_error=False)


# ============================================================
# AUTHENTICATED BINGO SESSION
# ============================================================

async def get_bingo_session(

    credentials: HTTPAuthorizationCredentials = Depends(
        security
    ),

    guild_id: str = Header(
        ...,
        alias="X-Guild-ID"
    )

):

    if credentials is None:

        raise HTTPException(
            status_code=401,
            detail="Discord authorization is required."
        )

    access_token = credentials.credentials

    
    user = await verify_discord_session(
        access_token,
        guild_id
    )

    settings = await run_in_threadpool(
        get_settings,
        guild_id
    )

    if not settings.get("hub_channel_id"):

        raise HTTPException(
            status_code=403,
            detail="Bingo has not been configured in this server."
        )

    return {
        "guild_id": guild_id,
        "user_id": str(user["id"]),
        "settings": settings
    }


# ============================================================
# FORMAT CARD RESPONSE
# ============================================================

def card_response(card):

    if card is None:

        return {
            "card": None
        }

    lines = count_bingo_lines(
        card["completed"]
    )

    return {

        "card": {

            **card,

            "lines": lines,

            "blackout":
                len(card["completed"]) == 25,

            "can_publish":
                lines > 0
                and lines > card["published_lines"]

        }

    }


# ============================================================
# GET EXISTING CARD
# ============================================================

@router.get("/card")
def retrieve_card(
    session=Depends(get_bingo_session)
):

    card = get_card(
        session["guild_id"],
        session["user_id"]
    )

    return card_response(card)


# ============================================================
# GENERATE PERSONAL CARD
# ============================================================

@router.post("/card")
def generate_card(
    session=Depends(get_bingo_session)
):

    guild_id = session["guild_id"]

    user_id = session["user_id"]

    existing = get_card(
        guild_id,
        user_id
    )

    if existing is not None:

        return card_response(existing)

    settings = session["settings"]

    free_space = settings.get(
        "free_space",
        True
    )

    challenges = get_challenges(
        guild_id
    )

    challenge_texts = [
        challenge["text"]
        for challenge in challenges
    ]

    required = 24 if free_space else 25

    if len(challenge_texts) < required:

        raise HTTPException(
            status_code=409,
            detail=(
                f"This server needs at least "
                f"{required} Bingo challenges."
            )
        )

    board = random.sample(
        challenge_texts,
        required
    )

    completed = []

    if free_space:

        board.insert(12, None)

        completed.append(12)

    card = create_card(
        guild_id,
        user_id,
        board,
        completed
    )

    return card_response(card)


# ============================================================
# REGENERATE PERSONAL BINGO CARD
# ============================================================

class RegenerateRequest(BaseModel):

    card_id: UUID


@router.post("/card/regenerate")
def regenerate_personal_card(

    request: RegenerateRequest,

    session=Depends(get_bingo_session)

):

    guild_id = session["guild_id"]

    user_id = session["user_id"]

    settings = session["settings"]

    free_space = settings.get(
        "free_space",
        True
    )

    challenges = get_challenges(
        guild_id
    )

    challenge_texts = [
        challenge["text"]
        for challenge in challenges
    ]

    required = 24 if free_space else 25

    if len(challenge_texts) < required:

        raise HTTPException(
            status_code=409,
            detail=(
                f"This server needs at least "
                f"{required} Bingo challenges."
            )
        )

    board = random.sample(
        challenge_texts,
        required
    )

    completed = []

    if free_space:

        board.insert(12, None)

        completed.append(12)

    try:

        card = regenerate_card(

            guild_id,

            user_id,

            board,

            completed,

            str(request.card_id)

        )

    except ValueError as error:

        raise HTTPException(
            status_code=409,
            detail=str(error)
        )

    return card_response(card)

# ============================================================
# SQUARE COMPLETION REQUEST
# ============================================================


class SquareRequest(BaseModel):

    card_id: UUID

    index: int = Field(
        ge=0,
        le=24,
        strict=True
    )

    completed: StrictBool



# ============================================================
# UPDATE SQUARE
# ============================================================


@router.post("/square")
def update_square(

    request: SquareRequest,

    session=Depends(get_bingo_session)

):

    try:

        card = set_square_completion(

            session["guild_id"],

            session["user_id"],

            request.index,

            request.completed,

            expected_card_id=request.card_id

        )

    except ValueError as error:

        raise HTTPException(
            status_code=409,
            detail=str(error)
        )

    if card is None:

        raise HTTPException(
            status_code=404,
            detail="You do not have a Bingo card yet."
        )

    return card_response(card)

# ============================================================
# SERVER LEADERBOARD
# ============================================================

@router.get("/leaderboard")
async def retrieve_leaderboard(
    session=Depends(get_bingo_session)
):

    guild_id = session["guild_id"]

    entries = await run_in_threadpool(
        get_leaderboard,
        guild_id
    )

    profiles = await get_member_profiles(

        guild_id,

        [
            entry["user_id"]
            for entry in entries
        ]

    )

    leaderboard = []

    for index, entry in enumerate(entries):

        user_id = entry["user_id"]

        profile = profiles.get(
            user_id,
            {}
        )

        leaderboard.append({

            "rank": index + 1,

            "user_id": user_id,

            "display_name": profile.get(
                "display_name"
            ),

            "avatar_url": profile.get(
                "avatar_url"
            ),

            "completed": entry["completed"],

            "lines": entry["lines"],

            "blackout": entry["blackout"],

            "is_you":
                user_id == session["user_id"]

        })

    return {
        "leaderboard": leaderboard
    }
    
# ============================================================
# PUBLISH PERSONAL BINGO CARD
# ============================================================

class PublishRequest(BaseModel):

    card_id: UUID


@router.post("/publish")
async def publish_card(

    request: PublishRequest,

    session=Depends(get_bingo_session)

):

    result = await publish_bingo_card(

        session["guild_id"],

        session["user_id"],

        expected_card_id=request.card_id

    )

    status = result["status"]

    if status == "published":

        card = await run_in_threadpool(
            get_card,
            session["guild_id"],
            session["user_id"]
        )

        return {

            **card_response(card),

            "published": True,

            "message_url": result["message_url"]

        }

    errors = {
                "publication_disabled": (
            503,
            "Activity publication is temporarily "
            "disabled during testing. "
            "Your Bingo progress is still saved."
        ),

        "no_card": (
            404,
            "You do not have a Bingo card yet."
        ),
        "stale_card": (
            409,
            "Your Bingo card has changed. "
            "Please reload your card before publishing."
        ),

        "no_bingo": (
            409,
            "You need to achieve Bingo before publishing."
        ),

        "already_published": (
            409,
            "You have already published this achievement."
        ),

        "already_reserved": (
            409,
            "This achievement has already been reserved."
        ),

        "pending": (
            409,
            "Your previous publication is still pending."
        ),

        "uncertain": (
            409,
            "Your previous publication needs to be "
            "verified before you can publish again."
        ),

        "no_channel": (
            409,
            "The publication channel has not been configured."
        ),

        "invalid_channel": (
            409,
            "The configured publication channel is invalid."
        ),

        "not_configured": (
            503,
            "Bingo publication is temporarily unavailable."
        ),

        "failed": (
            502,
            "Your card could not be published. "
            "Please try again later."
        )

    }

    status_code, detail = errors.get(

        status,

        (
            500,
            "An unexpected publication error occurred."
        )

    )

    raise HTTPException(
        status_code=status_code,
        detail=detail
    )

