
import os
import hmac

from fastapi import Header, HTTPException


# ============================================================
# INTERNAL BOT AUTHENTICATION
# ============================================================

async def require_internal_auth(

    internal_secret: str | None = Header(

        default=None,

        alias="X-Bingo-Internal-Secret"
    )

):

    expected_secret = os.environ.get(

        "BINGO_INTERNAL_SECRET",

        ""
    )

    # Fail closed if the service is not configured.

    if len(expected_secret) < 64:

        raise HTTPException(

            status_code=503,

            detail="Internal service unavailable."
        )

    # Reject missing or oversized credentials.

    if (

        not internal_secret

        or len(internal_secret) > 256
    ):

        raise HTTPException(

            status_code=401,

            detail="Internal authorization required."
        )

    # Compare credentials securely.

    authenticated = hmac.compare_digest(

        internal_secret.encode("utf-8"),

        expected_secret.encode("utf-8")
    )

    if not authenticated:

        raise HTTPException(

            status_code=401,

            detail="Invalid internal authorization."
        )

    return True
