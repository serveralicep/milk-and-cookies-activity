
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
