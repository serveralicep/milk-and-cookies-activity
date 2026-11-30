
import logging

from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Header
)

from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials
)

from starlette.concurrency import run_in_threadpool

from backend import bingo_database_v2 as db

from backend.auth import verify_discord_user

from backend.bingo_studio import studio_admin

from backend.bingo_reviewer_auth import (
    require_verification_reviewer
)

from backend.bingo_verification_v2 import (
    verification_enabled,
    deliver_verification_request,
    recover_verification_delivery
)


router = APIRouter(
    prefix="/api/bingo/v2/studio"
)

security = HTTPBearer(auto_error=False)

logger = logging.getLogger(__name__)


# ============================================================
# FRESH ADMINISTRATOR AUTHORIZATION
# ============================================================

async def studio_v2_admin(

    guild_id: str = Depends(studio_admin),

    credentials: HTTPAuthorizationCredentials = Depends(
        security
    )

):

    if credentials is None:

        raise HTTPException(

            401,

            "Discord authorization is required."
        )

    user = await verify_discord_user(

        credentials.credentials
    )

    user_id = str(user["id"])

    await require_verification_reviewer(

        guild_id,

        user_id
    )

    return {

        "guild_id": guild_id,

        "user_id": user_id
    }


# ============================================================
# STUDIO ACCESS
# ============================================================

@router.get("/access")
async def studio_access(

    session=Depends(studio_v2_admin)

):

    return {

        "is_admin": True,

        "verification_enabled": verification_enabled()
    }
    
# ============================================================
# VERIFICATION RECOVERY QUEUE
# ============================================================

@router.get(
    "/collections/{collection_id}/verification/recovery"
)
async def verification_recovery_queue(

    collection_id: UUID,

    session=Depends(studio_v2_admin)

):

    guild_id = session["guild_id"]

    collection_id = str(collection_id)

    collection = await run_in_threadpool(

        db.get_collection,

        guild_id,

        collection_id,

        False
    )

    if collection is None:

        raise HTTPException(

            404,

            "Bingo collection not found."
        )

    requests = await run_in_threadpool(

        db.get_verification_recovery_queue,

        guild_id,

        collection_id,

        100
    )

    return {

        "collection_id": collection_id,

        "collection_name": collection["name"],

        "verification_enabled": verification_enabled(),

        "requests": requests
    }


# ============================================================
# ADMINISTRATOR RECOVERY ACTION
# ============================================================

@router.post(
    "/collections/{collection_id}/verification/"
    "{request_id}/recover"
)
async def recover_verification(

    collection_id: UUID,

    request_id: UUID,

    session=Depends(studio_v2_admin)

):

    if not verification_enabled():

        raise HTTPException(

            503,

            "Bingo verification is currently disabled."
        )

    guild_id = session["guild_id"]

    collection_id = str(collection_id)

    request_id = str(request_id)

    request = await run_in_threadpool(

        db.get_verification_request,

        guild_id,

        collection_id,

        request_id
    )

    if request is None:

        raise HTTPException(

            404,

            "Verification request not found."
        )

    if request["status"] != "pending":

        raise HTTPException(

            409,

            "This request has already been reviewed."
        )

    delivery_status = request.get(
        "delivery_status"
    )


    # ========================================================
    # PREVENT RECOVERY DURING ACTIVE DELIVERY
    # ========================================================

    if delivery_status == "sending":

        from datetime import datetime, timezone, timedelta

        attempted_at = request.get(
            "delivery_attempted_at"
        )

        if attempted_at is not None:

            if attempted_at.tzinfo is None:

                attempted_at = attempted_at.replace(
                    tzinfo=timezone.utc
                )

            if attempted_at > (

                datetime.now(timezone.utc)

                - timedelta(minutes=5)
            ):

                raise HTTPException(

                    409,

                    "Delivery is still in progress. "
                    "Please try again later."
                )


    # ========================================================
    # SELECT SAFE RECOVERY ACTION
    # ========================================================

    if delivery_status in (

        "not_sent",

        "failed"
    ):

        result = await deliver_verification_request(

            guild_id,

            collection_id,

            request_id
        )

    elif delivery_status in (

        "sending",

        "uncertain",

        "delivered"
    ):

        result = await recover_verification_delivery(

            guild_id,

            collection_id,

            request_id
        )

    else:

        raise HTTPException(

            409,

            "This request cannot currently be recovered."
        )


    # ========================================================
    # RECORD ADMINISTRATOR ACTION
    # ========================================================

    logger.info(

        "[BINGO ADMIN RECOVERY] "
        "guild=%s collection=%s request=%s "
        "administrator=%s result=%s",

        guild_id,

        collection_id,

        request_id,

        session["user_id"],

        result.get("status")
    )

    return result

