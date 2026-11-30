
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException
)

from pydantic import (
    BaseModel,
    StrictBool,
    Field
)

from starlette.concurrency import run_in_threadpool

from backend import bingo_database_v2 as db

from backend.bingo_internal_auth import (
    require_internal_auth
)

from backend.bingo_reviewer_auth import (
    require_verification_reviewer,
    validate_discord_id
)

from backend.bingo_verification_v2 import (
    verification_enabled
)


router = APIRouter(
    prefix="/api/internal/bingo",
    dependencies=[
        Depends(require_internal_auth)
    ]
)


# ============================================================
# REVIEW REQUEST MODEL
# ============================================================

class VerificationReviewRequest(BaseModel):

    guild_id: str

    collection_id: UUID

    request_id: UUID

    reviewer_id: str

    channel_id: str

    message_id: str

    approved: StrictBool

    review_note: str = Field(
        default="",
        max_length=1000
    )


# ============================================================
# REVIEW BINGO VERIFICATION REQUEST
# ============================================================

@router.post("/verification/review")
async def review_verification(
    payload: VerificationReviewRequest
):

    if not verification_enabled():

        raise HTTPException(

            status_code=503,

            detail="Bingo verification is disabled."
        )

    guild_id = validate_discord_id(
        payload.guild_id
    )

    reviewer_id = validate_discord_id(
        payload.reviewer_id
    )

    channel_id = validate_discord_id(
        payload.channel_id
    )

    message_id = validate_discord_id(
        payload.message_id
    )

    collection_id = str(
        payload.collection_id
    )

    request_id = str(
        payload.request_id
    )


    # ========================================================
    # VERIFY CURRENT REVIEWER PERMISSIONS
    # ========================================================

    await require_verification_reviewer(

        guild_id,

        reviewer_id
    )


    # ========================================================
    # RETRIEVE SAVED VERIFICATION REQUEST
    # ========================================================

    request = await run_in_threadpool(

        db.get_verification_request,

        guild_id,

        collection_id,

        request_id
    )

    if request is None:

        raise HTTPException(

            status_code=404,

            detail="Verification request not found."
        )


    # ========================================================
    # VALIDATE DISCORD MESSAGE IDENTITY
    # ========================================================

    if (

        str(request.get("channel_id"))
        != channel_id

        or str(request.get("message_id"))
        != message_id
    ):

        raise HTTPException(

            status_code=403,

            detail="Invalid verification message."
        )

    if request.get("delivery_status") != "delivered":

        raise HTTPException(

            status_code=409,

            detail=(
                "This verification request "
                "has not been confirmed as delivered."
            )
        )


    # ========================================================
    # PREVENT SELF-APPROVAL
    # ========================================================

    if (

        payload.approved

        and str(request["user_id"]) == reviewer_id
    ):

        raise HTTPException(

            status_code=403,

            detail=(
                "You cannot approve your own "
                "Bingo verification request."
            )
        )


    # ========================================================
    # PROCESS VERIFICATION DECISION
    # ========================================================

    try:

        result = await run_in_threadpool(

            db.review_verification_request,

            guild_id,

            collection_id,

            request_id,

            reviewer_id,

            payload.approved,

            payload.review_note
        )

    except ValueError as error:

        raise HTTPException(

            status_code=409,

            detail=str(error)
        ) from error

    return result
    
# ============================================================
# VERIFICATION LOOKUP MODEL
# ============================================================

class VerificationLookupRequest(BaseModel):

    guild_id: str

    request_id: UUID

    reviewer_id: str

    channel_id: str

    message_id: str


# ============================================================
# SECURE VERIFICATION REQUEST LOOKUP
# ============================================================

@router.post("/verification/lookup")
async def lookup_verification(
    payload: VerificationLookupRequest
):

    if not verification_enabled():

        raise HTTPException(

            status_code=503,

            detail="Bingo verification is disabled."
        )

    guild_id = validate_discord_id(
        payload.guild_id
    )

    reviewer_id = validate_discord_id(
        payload.reviewer_id
    )

    channel_id = validate_discord_id(
        payload.channel_id
    )

    message_id = validate_discord_id(
        payload.message_id
    )

    request_id = str(
        payload.request_id
    )


    # Verify the reviewer's current permissions.

    await require_verification_reviewer(

        guild_id,

        reviewer_id
    )


    # Locate the exact delivered verification message.

    request = await run_in_threadpool(

        db.find_verification_by_message,

        guild_id,

        request_id,

        channel_id,

        message_id
    )

    if request is None:

        raise HTTPException(

            status_code=404,

            detail="Verification request not found."
        )

    
    return {

        "request_id": request["request_id"],

        "collection_id": request["collection_id"],

        "status": request["status"],

        "reviewer_id": request.get("reviewer_id"),

        "is_own_request": (

            str(request["user_id"])
            == reviewer_id
        )
    }
