
import os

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

from backend.discord_members import (
    get_member_profiles,
    get_champion_role_state,
)

from backend import bingo_database_v2 as db

from backend.bingo_publication_v2 import publish_bingo_card


router = APIRouter(prefix="/api/bingo/v2")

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

    user = await verify_discord_session(
        credentials.credentials,
        guild_id
    )

    settings = await run_in_threadpool(
        db.get_settings,
        guild_id
    )

    if not settings.get("hub_channel_id"):

        raise HTTPException(
            status_code=403,
            detail=(
                "Bingo has not been configured "
                "in this server."
            )
        )

    return {
        "guild_id": guild_id,
        "user_id": str(user["id"]),
        "settings": settings
    }


# ============================================================
# COLLECTION ACCESS
# ============================================================

def get_collection_session(

    collection_id: UUID,

    session=Depends(get_bingo_session)

):

    collection = db.get_collection(
        session["guild_id"],
        str(collection_id),
        published_only=True
    )

    if collection is None:

        raise HTTPException(
            status_code=404,
            detail="Bingo collection is not available."
        )

    return {
        **session,
        "collection_id": str(collection_id),
        "collection": collection
    }


# ============================================================
# PUBLIC COLLECTION RESPONSE
# ============================================================

def collection_response(collection):

    config = collection["config"]

    return {

        "collection_id": collection["collection_id"],

        "name": collection["name"],

        "slug": collection["slug"],

        "description": collection["description"],

        "display_order": collection["display_order"],

        "config": {

            "free_space": config.get(
                "free_space",
                True
            ),

            "board_size": config.get(
                "board_size",
                5
            ),

            "theme": config.get(
                "theme",
                "ivory_lace"
            ),

            "completion_symbol": config.get(
                "completion_symbol",
                "♥"
            ),

            "publication_enabled": config.get(
                "publication_enabled",
                True
            ),

            "verification_required": True
        }
    }


# ============================================================
# GET AVAILABLE COLLECTIONS
# ============================================================

@router.get("/collections")
def retrieve_collections(
    session=Depends(get_bingo_session)
):

    collections = db.get_collections(
        session["guild_id"],
        published_only=True
    )

    default = db.get_default_collection(
        session["guild_id"]
    )

    return {

        "collections": [

            collection_response(collection)

            for collection in collections
        ],

        "default_collection_id": (

            default["collection_id"]

            if default
            else None
        )
    }


# ============================================================
# GET INDIVIDUAL COLLECTION
# ============================================================

@router.get("/collections/{collection_id}")
def retrieve_collection(
    session=Depends(get_collection_session)
):

    return {
        "collection": collection_response(
            session["collection"]
        )
    }


# ============================================================
# FORMAT PERSONAL CARD RESPONSE
# ============================================================

def card_response(card, session):

    if card is None:

        return {
            "card": None
        }

    config = session["collection"]["config"]

    publication_channel = (
        config.get("publication_channel_id")

        or session["settings"].get(
            "publication_channel_id"
        )
    )

    verification_channel = (
        config.get("verification_channel_id")

        or session["settings"].get(
            "verification_channel_id"
        )
    )

    publication_enabled = (
        os.environ.get(
            "BINGO_PUBLICATION_ENABLED",
            "false"
        ).strip().lower() == "true"
    )

    verification_enabled = (
        os.environ.get(
            "BINGO_VERIFICATION_ENABLED",
            "false"
        ).strip().lower() == "true"
    )

    detected = set(
        card.get("detected_lines", [])
    )

    verified = set(
        card.get("verified_lines", [])
    )
    
    pending = set(

        db.get_pending_verification_lines(

            session["guild_id"],

            session["collection_id"],

            session["user_id"],

            card["card_id"]
        )
    )

    pending = pending - verified

    eligible = detected - verified - pending


    return {

        "card": {

            **card,

            "collection_name":
                session["collection"]["name"],

            "can_publish": bool(

                publication_enabled

                and config.get(
                    "publication_enabled",
                    True
                )

                and publication_channel
            ),

            
            "can_request_verification": bool(

                verification_enabled

                and verification_channel

                and eligible
            ),

            "unverified_count": len(
                detected - verified
            ),

            "pending_lines": sorted(
                pending
            ),

            "pending_count": len(
                pending
            ),

            "eligible_lines": sorted(
                eligible
            ),

            "eligible_count": len(
                eligible
            ),

            "verification_available": bool(

                verification_enabled

                and verification_channel
            )

        }
    }


# ============================================================
# REQUEST MODELS
# ============================================================

class CardRequest(BaseModel):

    card_id: UUID


class SquareRequest(BaseModel):

    card_id: UUID

    index: int = Field(
        ge=0,
        le=24,
        strict=True
    )

    completed: StrictBool


# ============================================================
# GET PERSONAL CARD
# ============================================================

@router.get(
    "/collections/{collection_id}/card"
)
def retrieve_card(
    session=Depends(get_collection_session)
):

    card = db.get_card(
        session["guild_id"],
        session["collection_id"],
        session["user_id"]
    )

    return card_response(
        card,
        session
    )


# ============================================================
# GENERATE PERSONAL CARD
# ============================================================

@router.post(
    "/collections/{collection_id}/card"
)
def generate_card(
    session=Depends(get_collection_session)
):

    try:

        card = db.create_card(
            session["guild_id"],
            session["collection_id"],
            session["user_id"]
        )

    except ValueError as error:

        raise HTTPException(
            status_code=409,
            detail=str(error)
        )

    return card_response(
        card,
        session
    )


# ============================================================
# REGENERATE PERSONAL CARD
# ============================================================

@router.post(
    "/collections/{collection_id}/card/regenerate"
)
def regenerate_personal_card(

    request: CardRequest,

    session=Depends(get_collection_session)

):

    try:

        card = db.regenerate_card(

            session["guild_id"],

            session["collection_id"],

            session["user_id"],

            expected_card_id=str(
                request.card_id
            )
        )

    except ValueError as error:

        raise HTTPException(
            status_code=409,
            detail=str(error)
        )

    return card_response(
        card,
        session
    )


# ============================================================
# UPDATE PERSONAL CARD SQUARE
# ============================================================

@router.post(
    "/collections/{collection_id}/square"
)
def update_square(

    request: SquareRequest,

    session=Depends(get_collection_session)

):

    try:

        card = db.set_square_completion(

            session["guild_id"],

            session["collection_id"],

            session["user_id"],

            request.index,

            request.completed,

            expected_card_id=str(
                request.card_id
            )
        )

    except ValueError as error:

        raise HTTPException(
            status_code=409,
            detail=str(error)
        )

    return card_response(
        card,
        session
    )


# ============================================================
# VERIFIED COLLECTION LEADERBOARD
# ============================================================

@router.get(
    "/collections/{collection_id}/leaderboard"
)
async def retrieve_leaderboard(
    session=Depends(get_collection_session)
):

    guild_id = session["guild_id"]

    collection_id = session["collection_id"]

    try:

        entries = await run_in_threadpool(

            db.get_leaderboard,

            guild_id,

            collection_id
        )

    except ValueError as error:

        raise HTTPException(
            status_code=409,
            detail=str(error)
        )

    champion = None

    try:

        reward_state = await run_in_threadpool(
            db.get_configured_bingo_rewards,
            guild_id
        )

        if (
            reward_state.get("enabled")
            and reward_state.get("reward_mode") == "exclusive"
        ):

            rewards = reward_state.get("rewards", [])

            champion = {
                "status": "unclaimed",
                "user_id": None,
                "role_id": reward_state.get("role_id")
            }

            expected_user_id = (
                str(rewards[0]["user_id"])
                if rewards
                else None
            )

            champion = {
                "status": "updating",
                "user_id": None
            }

            ownership = await get_champion_role_state(
                guild_id,
                reward_state["role_id"],
                expected_user_id
            )

            champion.update(ownership)

            if champion["status"] == "assigned" and rewards:
                champion["approved_at"] = rewards[0]["approved_at"]

    except Exception:

        champion = None

    profiles = {}

    if entries:

        profiles = await get_member_profiles(

            guild_id,

            [
                entry["user_id"]
                for entry in entries
            ]
        )

    leaderboard = []

    for entry in entries:

        user_id = entry["user_id"]

        profile = profiles.get(
            user_id,
            {}
        )

        leaderboard.append({

            **entry,

            "display_name": profile.get(
                "display_name"
            ),

            "avatar_url": profile.get(
                "avatar_url"
            ),

            "is_you": (
                user_id == session["user_id"]
            )
        })

    return {

        "collection_id": collection_id,

        "collection_name":
            session["collection"]["name"],

        "leaderboard": leaderboard,
        "champion": champion
    }


# ============================================================
# PERSONAL COLLECTION STATISTICS
# ============================================================

@router.get(
    "/collections/{collection_id}/statistics"
)
def retrieve_statistics(
    session=Depends(get_collection_session)
):

    try:

        statistics = db.get_personal_statistics(

            session["guild_id"],

            session["collection_id"],

            session["user_id"]
        )

        rank = db.get_personal_rank(

            session["guild_id"],

            session["collection_id"],

            session["user_id"]
        )

    except ValueError as error:

        raise HTTPException(
            status_code=409,
            detail=str(error)
        )

    return {

        "statistics": statistics,

        "ranking": rank
    }


# ============================================================
# PERSONAL PUBLICATION HISTORY
# ============================================================

@router.get(
    "/collections/{collection_id}/publications"
)
def retrieve_publications(
    session=Depends(get_collection_session)
):

    publications = db.get_publication_history(

        session["guild_id"],

        session["collection_id"],

        session["user_id"]
    )

    return {
        "publications": publications
    }



# ============================================================
# PERSONAL VERIFICATION HISTORY
# ============================================================

def personal_verification_response(request):

    status = request["status"]

    delivery_status = request.get(
        "delivery_status",
        "not_sent"
    )

    buttons_activated = request.get(
        "buttons_activated",
        False
    )

    if status == "approved":

        display_status = "Approved"

    elif status == "rejected":

        display_status = "Rejected"

    elif (

        delivery_status == "delivered"

        and buttons_activated
    ):

        display_status = "Awaiting approval"

    elif delivery_status in (
        "not_sent",
        "sending"
    ):

        display_status = "Preparing request"

    else:

        display_status = "Awaiting administrator recovery"

    return {

        "request_id": request["request_id"],

        "card_id": request["card_id"],

        "collection_id": request["collection_id"],

        "requested_lines":
            request["requested_lines"],

        "requested_count": len(
            request["requested_lines"]
        ),

        "status": status,

        "display_status": display_status,

        "review_note": request.get(
            "review_note"
        ),

        "created_at": request.get(
            "created_at"
        ),

        "reviewed_at": request.get(
            "reviewed_at"
        )
    }


@router.get(
    "/collections/{collection_id}/verifications"
)
def retrieve_verifications(
    session=Depends(get_collection_session)
):

    requests = db.get_personal_verifications(

        session["guild_id"],

        session["collection_id"],

        session["user_id"]
    )

    return {

        "verifications": [

            personal_verification_response(request)

            for request in requests
        ]
    }

    
# ============================================================
# PUBLISH PERSONAL COLLECTION CARD
# ============================================================

@router.post(
    "/collections/{collection_id}/publish"
)
async def publish_card(

    request: CardRequest,

    session=Depends(get_collection_session)

):

    guild_id = session["guild_id"]

    collection_id = session["collection_id"]

    user_id = session["user_id"]

    try:

        result = await publish_bingo_card(

            guild_id,

            collection_id,

            user_id,

            expected_card_id=str(
                request.card_id
            )
        )

    except ValueError as error:

        raise HTTPException(

            status_code=409,

            detail=str(error)
        )

    status = result["status"]


    # ========================================================
    # SUCCESSFUL PUBLICATION
    # ========================================================

    if status == "published":
        try:
            card = await run_in_threadpool(db.get_card, guild_id, collection_id, user_id)
            refreshed = await run_in_threadpool(card_response, card, session)
        except Exception:
            refreshed = {"card_refresh_required": True}

        return {

            **refreshed,

            "published": True,

            "publication_id":
                result["publication_id"],

            "message_url":
                result["message_url"],

            "detected_count":
                result["lines"],

            "verified_count":
                result["verified_count"]
        }


    # ========================================================
    # PUBLICATION ERROR MESSAGES
    # ========================================================

    errors = {

        "publication_disabled": (

            503,

            "Card publication is temporarily "
            "disabled during testing."
        ),

        "disabled": (

            403,

            "Publication is disabled "
            "for this Bingo collection."
        ),

        "not_configured": (

            503,

            "Bingo publication is temporarily "
            "unavailable."
        ),

        "no_channel": (

            409,

            "A publication channel has "
            "not been configured."
        ),

        "invalid_channel": (

            409,

            "The configured publication "
            "channel is invalid."
        ),

        "already_published": (

            409,

            "You have already published "
            "this version of your card."
        ),

        "pending": (

            409,

            "Your previous publication "
            "is still being processed."
        ),

        "uncertain": (

            409,

            "Your previous publication "
            "requires confirmation before "
            "you can publish again."
        ),

        "cooldown": (

            429,

            "Please wait before publishing "
            "another card."
        ),

        "failed": (

            502,

            "Your card could not be published. "
            "Your Bingo progress is still saved."
        )
    }

    status_code, detail = errors.get(

        status,

        (

            500,

            "An unexpected publication "
            "error occurred."
        )
    )

    if status == "cooldown":

        raise HTTPException(

            status_code=status_code,

            detail=detail,

            headers={

                "Retry-After": str(

                    result.get(
                        "retry_after",
                        60
                    )
                )
            }
        )

    raise HTTPException(

        status_code=status_code,

        detail=detail
    )
    
# ============================================================
# VERIFICATION SERVICE
# ============================================================

from backend.bingo_verification_v2 import (
    verification_enabled,
    deliver_verification_request
)


# ============================================================
# REQUEST PERSONAL BINGO VERIFICATION
# ============================================================

@router.post(
    "/collections/{collection_id}/verification/request"
)
async def request_personal_verification(

    request: CardRequest,

    session=Depends(get_collection_session)

):

    if not verification_enabled():

        raise HTTPException(

            503,

            "Bingo verification is currently disabled."
        )

    guild_id = session["guild_id"]

    collection_id = session["collection_id"]

    user_id = session["user_id"]


    # ========================================================
    # CREATE IMMUTABLE VERIFICATION REQUEST
    # ========================================================

    try:

        result = await run_in_threadpool(

            db.create_verification_request,

            guild_id,

            collection_id,

            user_id,

            str(request.card_id)
        )

    except ValueError as error:

        raise HTTPException(

            409,

            str(error)
        )

    status = result["status"]

    errors = {

        "no_bingo": (
            "Complete a Bingo before requesting "
            "verification."
        ),

        "already_verified": (
            "Your completed Bingos have already "
            "been verified."
        ),

        "already_pending": (
            "Your eligible Bingos are already "
            "awaiting verification. Check your "
            "verification history."
        ),

        "no_channel": (
            "A verification channel has not "
            "been configured."
        )
    }

    if status != "created":

        if status in errors:

            raise HTTPException(

                409,

                errors[status]
            )

        raise HTTPException(

            500,

            "Unable to create verification request."
        )

    saved_request = result["request"]

    request_id = str(
        saved_request["request_id"]
    )


    # ========================================================
    # DELIVER SAVED REQUEST TO PRIVATE CHANNEL
    # ========================================================

    try:

        delivery = await deliver_verification_request(

            guild_id,

            collection_id,

            request_id
        )

    except Exception:

        delivery = {
            "status": "delivery_unconfirmed"
        }


    # ========================================================
    # RETURN SAVED REQUEST RESULT
    # ========================================================

    return {

        "request_created": True,

        "request_id": request_id,

        "card_id": saved_request["card_id"],

        "requested_lines":
            saved_request["requested_lines"],

        "requested_count": len(
            saved_request["requested_lines"]
        ),

        "verification_status": "pending",

        "delivery_status": delivery.get(
            "status",
            "delivery_unconfirmed"
        ),

        "buttons_activated": bool(

            delivery.get(
                "buttons_activated",
                False
            )
        )
    }


# ============================================================
# RETRIEVE INDIVIDUAL PERSONAL VERIFICATION
# ============================================================

@router.get(
    "/collections/{collection_id}/verification/{request_id}"
)
async def retrieve_personal_verification(

    request_id: UUID,

    session=Depends(get_collection_session)

):

    request = await run_in_threadpool(

        db.get_verification_request,

        session["guild_id"],

        session["collection_id"],

        str(request_id)
    )

    if (

        request is None

        or str(request["user_id"])
        != session["user_id"]
    ):

        raise HTTPException(

            404,

            "Verification request not found."
        )

    return {

        "verification": {

            "request_id": request["request_id"],

            "card_id": request["card_id"],

            "collection_id": request["collection_id"],

            "board": request["board"],

            "completed": request["completed"],

            "requested_lines":
                request["requested_lines"],

            "status": request["status"],

            "delivery_status":
                request.get("delivery_status"),

            "buttons_activated":
                request.get("buttons_activated", False),

            "review_note":
                request.get("review_note"),

            "created_at":
                request.get("created_at"),

            "reviewed_at":
                request.get("reviewed_at")
        }
    }
    
# ============================================================
# PERSONAL PUBLICATION STATUS
# ============================================================

@router.get("/publication/status")
def retrieve_publication_status(
    session=Depends(get_bingo_session)
):

    status = db.get_publication_status(

        session["guild_id"],

        session["user_id"]
    )

    enabled = (

        os.environ.get(
            "BINGO_PUBLICATION_ENABLED",
            "false"
        ).strip().lower() == "true"
    )

    return {

        **status,

        "publication_enabled": enabled,

        "publication_ready": (

            enabled

            and status["publication_ready"]
        )
    }

# ============================================================
# PERSONAL CARD GENERATION ALLOWANCE
# ============================================================

@router.get(
    "/collections/{collection_id}/generation/allowance"
)
def retrieve_generation_allowance(
    session=Depends(get_collection_session)
):

    with db.connect() as conn:

        db.require_published_collection(
            conn,
            session["guild_id"],
            session["collection_id"],
            for_update=False
        )

        allowance = db.generation_limits.get_allowance(
            conn,
            session["guild_id"],
            session["collection_id"],
            session["user_id"]
        )

    return {
        "allowance": allowance
    }
